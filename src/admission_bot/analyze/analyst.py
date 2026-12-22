"""Analyst worker: fetched documents -> LLM extraction -> evidence/validation gate -> Extraction + events.

Decides what may be auto-published (`Extraction.publishable`); the Editor acts on that flag.
"""

import logging
from datetime import date
from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from admission_bot.analyze.evidence import check_evidence
from admission_bot.analyze.llm import AllProvidersFailed, LLMRouter, QuotaExhausted
from admission_bot.analyze.schema import ExtractedFact, ExtractionResult
from admission_bot.analyze.validate import validate_extraction
from admission_bot.collect.collector import _get_capped, _is_pdf, extract_html_text, extract_pdf_text
from admission_bot.config import Settings
from admission_bot.db.models import (
    NO_DATE,
    AdmissionCycle,
    Change,
    Document,
    EventDocument,
    Extraction,
    Institution,
    TimelineEvent,
    Unit,
)
from admission_bot.registry.loader import OTHER_SLUG, resolve_institution
from admission_bot.storage import Storage
from admission_bot.text import looks_admission_related, strip_nul

log = logging.getLogger(__name__)

OFFICIAL_SUFFIXES = (".ac.bd", ".gov.bd", ".edu.bd", ".teletalk.com.bd")
OFFICIAL_HOSTS = ("teletalk.com.bd",)


def _host(url: str | None) -> str:
    try:
        return (urlsplit(url or "").hostname or "").lower().rstrip(".")
    except ValueError:
        return ""


def is_official_host(url: str, institution: Institution | None) -> bool:
    """T1 domain: .ac.bd / .gov.bd / .edu.bd / teletalk.com.bd, or the institution's own site."""
    host = _host(url)
    if not host:
        return False
    if host in OFFICIAL_HOSTS or host.endswith(OFFICIAL_SUFFIXES):
        return True
    return bool(institution and host == _host(institution.official_url))


def _official_text(client: httpx.Client, url: str, settings: Settings) -> str | None:
    """Text of the official page, or None on any failure (not confirmed; never an error)."""
    try:
        content, resp = _get_capped(client, url, settings, url, {})
        if _is_pdf(url, resp, content):
            return extract_pdf_text(content)
        return extract_html_text(content.decode(resp.charset_encoding or "utf-8", errors="replace"))
    except Exception as e:  # noqa: BLE001 - SSRF block, HTTP error, oversize, timeout: all "not confirmed"
        log.info("official page fetch failed (%s)", type(e).__name__)
        return None


def _confirmed_by_official(
    result: ExtractionResult, institution: Institution | None, client: httpx.Client, settings: Settings
) -> bool:
    url = result.official_notice_url
    if not url or not result.facts or not is_official_host(url, institution):
        return False
    text = _official_text(client, url, settings)
    if not text:
        return False
    return all(not check_evidence(f, text) for f in result.facts)


def _resolve_institution(session: Session, doc: Document, result: ExtractionResult) -> Institution | None:
    inst = resolve_institution(session, result.institution_name or "") if result.institution_name else None
    if inst is None and doc.institution_id:
        inst = session.get(Institution, doc.institution_id)
    if inst is None:
        inst = resolve_institution(session, doc.title)
    return inst or session.scalar(select(Institution).where(Institution.slug == OTHER_SLUG))


def _find_cycle(
    session: Session, inst: Institution | None, result: ExtractionResult, doc: Document, problems: list[str]
) -> AdmissionCycle | None:
    """The cycle the notice belongs to; a new session on a known institution proposes an inactive one."""
    if inst is None or inst.slug == OTHER_SLUG:
        return None
    cycles = session.scalars(select(AdmissionCycle).where(AdmissionCycle.institution_id == inst.id)).all()
    if result.session:
        for c in cycles:
            if c.session == result.session:
                return c
        cycle = AdmissionCycle(institution_id=inst.id, session=result.session, active=False)
        session.add(cycle)
        session.flush()
        session.add(
            Change(
                entity="cycle", entity_id=cycle.id, cycle_id=cycle.id, field="cycle",
                old_value=None, new_value=result.session, document_id=doc.id, status="pending",
            )
        )  # fmt: skip
        return cycle
    active = [c for c in cycles if c.active]
    if len(active) == 1:
        return active[0]
    problems.append("cycle_unknown")
    return None


def _unit_id(session: Session, cycle: AdmissionCycle, name: str) -> int | None:
    code = strip_nul(name).strip()[:32]
    if not code:
        return None
    unit = session.scalar(select(Unit).where(Unit.cycle_id == cycle.id, Unit.code == code))
    if unit is None:
        unit = Unit(cycle_id=cycle.id, code=code, name_bn=code)
        session.add(unit)
        session.flush()
    return unit.id


def _record_events(
    session: Session, cycle: AdmissionCycle, doc: Document, facts: list[ExtractedFact], official: bool
) -> tuple[int, int]:
    """New events, or corroboration rows for events already known. Returns (created, corroborated)."""
    created = corroborated = 0
    for fact in facts:
        unit_id = _unit_id(session, cycle, fact.unit)
        existing = session.scalar(
            select(TimelineEvent).where(
                TimelineEvent.cycle_id == cycle.id,
                TimelineEvent.unit_key == (unit_id or 0),
                TimelineEvent.event_type == fact.event_type,
                TimelineEvent.key_date == (fact.date or NO_DATE),
            )
        )
        if existing is None:
            session.add(
                TimelineEvent(
                    cycle_id=cycle.id, unit_id=unit_id, event_type=fact.event_type, date=fact.date,
                    end_date=fact.end_date, time_text=fact.time_text, display_bn=fact.display_bn,
                    verification="official" if official else "unverified", document_id=doc.id,
                )
            )  # fmt: skip
            created += 1
        elif existing.document_id != doc.id and not session.get(EventDocument, (existing.id, doc.id)):
            session.add(EventDocument(timeline_event_id=existing.id, document_id=doc.id))
            corroborated += 1
        session.flush()
    return created, corroborated


def _load_input(doc: Document, storage: Storage) -> tuple[str | None, bytes | None, bool]:
    """(text for the LLM, pdf bytes, scanned). A PDF with no text layer goes to the LLM as bytes."""
    text = (doc.text or "").strip()
    if text:
        return f"{doc.title}\n\n{text}", None, False
    if doc.storage_path:
        return None, storage.get(doc.storage_path), True
    raise ValueError("document has no text and no stored file")


def _process(
    session: Session, doc: Document, router: LLMRouter, storage: Storage, client: httpx.Client,
    settings: Settings, today: date, stats: dict[str, Any],
) -> None:  # fmt: skip
    is_pdf_doc = bool(doc.storage_path)
    if not (is_pdf_doc and not (doc.text or "").strip()) and not looks_admission_related(
        f"{doc.title}\n{doc.text or ''}"
    ):
        doc.status = "irrelevant"
        stats["irrelevant"] += 1
        return
    text, pdf, scanned = _load_input(doc, storage)
    result = router.extract(text, pdf)
    provider = router.last_provider
    inst = _resolve_institution(session, doc, result)
    source_inst = session.get(Institution, doc.institution_id) if doc.institution_id else None
    doc.institution_id = inst.id if inst else doc.institution_id

    evidence_doc = (result.transcript or "") if scanned else (text or "")
    per_fact = [(f, check_evidence(f, evidence_doc)) for f in result.facts]
    evidence_problems = list(dict.fromkeys(p for _, ps in per_fact for p in ps))

    active_sessions: list[str] = []
    if inst:
        active_sessions = [
            c.session
            for c in session.scalars(
                select(AdmissionCycle).where(AdmissionCycle.institution_id == inst.id, AdmissionCycle.active)
            )
        ]
    problems = validate_extraction(result, inst, active_sessions, today)
    if source_inst and inst and source_inst.slug != OTHER_SLUG and source_inst.id != inst.id:
        problems.append("institution_mismatch")
    cycle = _find_cycle(session, inst, result, doc, problems) if result.is_admission_notice else None
    if doc.baseline:
        problems.append("baseline")

    confirmed = False
    if doc.tier != 1 and result.is_admission_notice and not evidence_problems and not scanned:
        confirmed = _confirmed_by_official(result, inst, client, settings)
    publishable = (
        result.is_admission_notice
        and (doc.tier == 1 or confirmed)
        and not evidence_problems
        and not problems
        and not scanned
        and result.confidence >= settings.auto_post_min_confidence
    )
    session.add(
        Extraction(
            document_id=doc.id,
            provider=(provider.name if provider else "unknown")[:32],
            model=str(getattr(provider, "model", "") or (provider.name if provider else ""))[:64],
            raw=result.model_dump(mode="json"),
            evidence_problems=evidence_problems,
            validation_problems=problems,
            confidence=Decimal(str(round(result.confidence, 2))),
            publishable=publishable,
            scanned=scanned,
            confirmed_official=confirmed,
        )
    )
    if not result.is_admission_notice:
        doc.status = "irrelevant"
        stats["irrelevant"] += 1
        return
    if cycle is not None:
        ok_facts = [f for f, ps in per_fact if not ps]
        created, corroborated = _record_events(session, cycle, doc, ok_facts, publishable)
        stats["events_created"] += created
        stats["events_corroborated"] += corroborated
    doc.status, doc.error = "analyzed", None
    stats["analyzed"] += 1
    stats["publishable"] += int(publishable)


def analyze(
    session: Session,
    router: LLMRouter,
    storage: Storage,
    client: httpx.Client,
    settings: Settings,
    today: date,
) -> dict[str, Any]:
    stats: dict[str, Any] = {
        "processed": 0, "analyzed": 0, "irrelevant": 0, "needs_review": 0, "publishable": 0,
        "events_created": 0, "events_corroborated": 0, "quota_exhausted": False,
    }  # fmt: skip
    ids = session.scalars(select(Document.id).where(Document.status == "fetched").order_by(Document.id)).all()
    for doc_id in ids:
        doc = session.get(Document, doc_id)
        before = dict(stats)
        try:
            with session.begin_nested():  # one bad document must not roll back the run
                _process(session, doc, router, storage, client, settings, today, stats)
            stats["processed"] += 1
        except QuotaExhausted:
            stats.clear(), stats.update(before)
            stats["quota_exhausted"] = True
            session.rollback()
            break
        except Exception as e:  # noqa: BLE001 - a persistent per-document failure parks it for review
            stats.clear(), stats.update(before)
            if not isinstance(
                e, AllProvidersFailed | ValidationError | ValueError | OSError | httpx.HTTPError
            ):
                log.exception("analyst failed on document %s", doc_id)
            doc = session.get(Document, doc_id)
            doc.status, doc.error = "needs_review", strip_nul(f"{type(e).__name__}: {e}")[:500]
            stats["needs_review"] += 1
            stats["processed"] += 1
        session.commit()
    return stats

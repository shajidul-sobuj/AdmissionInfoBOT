"""Analyst worker: fetched documents -> LLM extraction -> evidence/validation gate -> Extraction + events.

Decides what may be auto-published (`Extraction.publishable`); the Editor acts on that flag.
"""

import logging
import re
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx
from pydantic import ValidationError
from sqlalchemy import case, select, update
from sqlalchemy.orm import Session

from admission_bot.analyze.evidence import check_evidence
from admission_bot.analyze.llm import AllProvidersFailed, Deferred, LLMRouter, QuotaExhausted
from admission_bot.analyze.schema import ExtractedFact, ExtractionResult, is_session
from admission_bot.analyze.validate import validate_extraction
from admission_bot.collect.collector import (
    _get_capped,
    _is_pdf,
    _registrable,
    extract_html_text,
    extract_pdf_text,
)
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
from admission_bot.maintain.health import record_health
from admission_bot.registry.loader import OTHER_SLUG, resolve_institution
from admission_bot.storage import Storage
from admission_bot.text import (
    BN_MONTH_VARIANTS,
    EN_MONTHS,
    is_menu_label,
    is_postgraduate_only,
    latest_session_start,
    looks_admission_related,
    normalize,
    strip_nul,
)

log = logging.getLogger(__name__)

_EN_WEEKDAYS = {
    "sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
    "sun", "mon", "tue", "tues", "wed", "weds", "thu", "thur", "thurs", "fri", "sat",
}  # fmt: skip
_BN_WEEKDAYS = {
    "শনিবার", "রবিবার", "রোববার", "সোমবার", "মঙ্গলবার", "বুধবার", "বৃহস্পতিবার", "শুক্রবার",
    "শনি", "রবি", "সোম", "মঙ্গল", "বুধ", "বৃহস্পতি", "শুক্র", "বার", "রোজ",
}  # fmt: skip
_TIME_WORDS = {
    "am", "pm", "hr", "hrs", "hour", "hours", "min", "mins", "minute", "minutes",
    "sec", "secs", "second", "seconds", "time", "noon", "midnight",
    "morning", "afternoon", "evening", "night", "bst", "gmt", "utc", "clock",
    "st", "nd", "rd", "th",
    "টা", "টায়", "ঘটিকা", "ঘটিকায়", "ঘণ্টা", "ঘন্টা", "মিনিট", "মিনিটে", "সেকেন্ড",
    "সময়", "সময়ে", "তারিখ", "তারিখে", "সাল", "সালে", "খ্রিস্টাব্দ", "খ্রি", "ইং",
    "সকাল", "সকালে", "দুপুর", "দুপুরে", "বিকাল", "বিকালে", "বিকেল", "বিকেলে",
    "সন্ধ্যা", "সন্ধ্যায়", "রাত", "রাতে", "রাত্রি", "রাত্রিতে", "ভোর", "ভোরে",
    "পূর্বাহ্ণ", "পূর্বাহ্ন", "পূর্বাহ্ণে", "পূর্বাহ্নে",
    "অপরাহ্ণ", "অপরাহ্ন", "অপরাহ্ণে", "অপরাহ্নে", "মধ্যাহ্ন", "মধ্যাহ্ণ", "মধ্যাহ্নে",
    "থেকে", "হতে", "হইতে", "পর্যন্ত", "নাগাদ", "লা", "রা", "ঠা", "শে", "ই", "তম",
}  # fmt: skip
_DATE_WORDS = {n for m in EN_MONTHS for n in (m, m[:3])} | {"sept"} | _EN_WEEKDAYS
_DATE_WORDS |= {
    normalize(v + s) for vs in BN_MONTH_VARIANTS.values() for v in vs for s in ("", "তে", "র", "ের")
}
_DATE_WORDS |= {normalize(w + s) for w in _BN_WEEKDAYS for s in ("", "ে")}
_DATE_WORDS |= {normalize(w) for w in _TIME_WORDS}
_FILLER = {"on", "of", "the", "in", "at", "by", "to", "from", "date", "dated"}
_WORD = re.compile(r"[^\W\d_]+(?:[\u0980-\u09ff]*)", re.UNICODE)
_AM_PM_RE = re.compile(r"(?<![a-z])([ap])\.m\.?(?![a-z])")
_OCLOCK_RE = re.compile(r"\bo['’]?clock\b")
_URL_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9+.\-_=/])https?://[^\s<>\"'{}|^`]+", re.IGNORECASE)
_CLOSE_PAIR = {")": "(", "]": "[", "}": "{"}


def _clean_url(url: str | None) -> str | None:
    """Validate an http(s) URL before any host check and return it rebuilt from parsed parts."""
    if not url:
        return None
    if any(c == "\\" or c.isspace() or ord(c) < 0x20 or 0x7F <= ord(c) <= 0x9F for c in url):
        return None
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        return None
    if "@" in parts.netloc or parts.username is not None or parts.password is not None:
        return None
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        return None
    host_part = f"[{host}]" if ":" in host else host
    netloc = f"{host_part}:{port}" if port is not None else host_part
    return urlunsplit((scheme, netloc, parts.path, parts.query, parts.fragment))


def _url_key(clean_url: str) -> tuple[str, str, str, str, str]:
    parts = urlsplit(clean_url)
    return (parts.scheme, parts.netloc, parts.path or "/", parts.query, parts.fragment)


def _extract_url_keys(text: str | None) -> set[tuple[str, str, str, str, str]]:
    if not text:
        return set()
    found: set[tuple[str, str, str, str, str]] = set()
    for m in _URL_TOKEN_RE.finditer(text):
        tok = m.group(0)
        while tok and (
            tok[-1] in ".,;:!?।"
            or (tok[-1] in _CLOSE_PAIR and tok.count(tok[-1]) > tok.count(_CLOSE_PAIR[tok[-1]]))
        ):
            tok = tok[:-1]
        clean = _clean_url(tok)
        if clean:
            found.add(_url_key(clean))
    return found


def _host(url: str | None) -> str:
    clean = _clean_url(url)
    if not clean:
        return ""
    return (urlsplit(clean).hostname or "").lower().rstrip(".")


def _under(host: str, base: str) -> bool:
    return bool(base) and (host == base or host.endswith("." + base))


def is_official_host(url: str, institution: Institution | None) -> bool:
    """http(s) URL on the institution's own registrable domain or one of its `confirm_hosts`.

    An unresolved / `other` institution has no official hosts, so nothing is ever official for it.
    """
    host = _host(url)
    if not host or institution is None or institution.slug == OTHER_SLUG:
        return False
    own = _host(institution.official_url)
    if own and _registrable(host) == _registrable(own):
        return True
    return any(_under(host, h.lower().strip(".")) for h in institution.confirm_hosts or [])


def has_non_date_words(evidence: str) -> bool:
    """False for a bare date: the evidence must say what the date is for."""
    text = _OCLOCK_RE.sub("clock", _AM_PM_RE.sub(r"\1m", normalize(evidence)))
    words = _WORD.findall(text)
    return any(w not in _DATE_WORDS and w not in _FILLER for w in words)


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
    session: Session, result: ExtractionResult, institution: Institution | None, client: httpx.Client,
    settings: Settings,
) -> tuple[bool, str | None]:  # fmt: skip
    """(confirmed, official page text). Strict: right institution's host, page names it, facts say more
    than a bare date and every fact's evidence is found in the official text."""
    url = _clean_url(result.official_notice_url)
    if not url or not url.startswith("https://"):  # over http anyone could have written the page
        return False, None
    if not result.facts or not is_official_host(url, institution):
        return False, None
    if not all(has_non_date_words(f.evidence) for f in result.facts):
        return False, None
    text = _official_text(client, url, settings)
    if not text:
        return False, None
    if resolve_institution(session, text) != institution:
        return False, None
    return all(not check_evidence(f, text) for f in result.facts), text


def _links_unverified(result: ExtractionResult, inst: Institution | None, *sources: str | None) -> bool:
    source_urls: set[tuple[str, str, str, str, str]] = set()
    for src in sources:
        source_urls |= _extract_url_keys(src)
    unverified = False

    def check(url: str | None) -> str | None:
        nonlocal unverified
        if url is None or url == "":
            return url
        clean = _clean_url(url)
        if not clean:
            unverified = True
            return url
        if not is_official_host(clean, inst) and _url_key(clean) not in source_urls:
            unverified = True
        return clean

    result.official_notice_url = check(result.official_notice_url)
    for field in ("apply", "admit", "result", "official"):
        setattr(result.links, field, check(getattr(result.links, field)))
    return unverified


def _resolve_institution(session: Session, doc: Document, result: ExtractionResult) -> Institution | None:
    inst = resolve_institution(session, result.institution_name or "") if result.institution_name else None
    if inst is None and doc.institution_id:
        inst = session.get(Institution, doc.institution_id)
    if inst is None:
        inst = resolve_institution(session, doc.title)
    return inst or session.scalar(select(Institution).where(Institution.slug == OTHER_SLUG))


def _find_cycle(
    session: Session, inst: Institution | None, result: ExtractionResult, doc: Document, problems: list[str],
    may_propose: bool,
) -> AdmissionCycle | None:  # fmt: skip
    """The cycle the notice belongs to. A new session on a known institution proposes an inactive cycle
    (+ pending Change) only if `may_propose` (trusted, non-baseline, evidence ok, sane session label)."""
    if inst is None or inst.slug == OTHER_SLUG:
        return None
    cycles = session.scalars(select(AdmissionCycle).where(AdmissionCycle.institution_id == inst.id)).all()
    if result.session:
        for c in cycles:
            if c.session == result.session:
                return c
        if may_propose and is_session(result.session):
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
        problems.append("cycle_unknown")
        return None
    active = [c for c in cycles if c.active]
    if len(active) == 1:
        return active[0]
    problems.append("cycle_unknown")
    return None


def _corroborate(session: Session, cycle: AdmissionCycle, doc: Document, facts: list[ExtractedFact]) -> int:
    """Link `doc` to timeline events that already exist for a fact's key. Never creates events or units:
    the Editor owns those writes."""
    linked = 0
    for fact in facts:
        unit_key = 0
        if fact.unit.strip():
            unit_id = session.scalar(
                select(Unit.id).where(
                    Unit.cycle_id == cycle.id, Unit.code == strip_nul(fact.unit).strip()[:32]
                )
            )
            if unit_id is None:
                continue
            unit_key = unit_id
        event = session.scalar(
            select(TimelineEvent).where(
                TimelineEvent.cycle_id == cycle.id,
                TimelineEvent.unit_key == unit_key,
                TimelineEvent.event_type == fact.event_type,
                TimelineEvent.key_date == (fact.date or NO_DATE),
            )
        )
        if event and event.document_id != doc.id and not session.get(EventDocument, (event.id, doc.id)):
            session.add(EventDocument(timeline_event_id=event.id, document_id=doc.id))
            session.flush()
            linked += 1
    return linked


_BN_RANGE = ("\u0980", "\u09ff")


def pdf_text_unreadable(text: str | None) -> bool:
    """True when a PDF's text layer is useless: empty, only a scanner watermark (e.g. 'CamScanner'),
    legacy Bijoy/SutonnyMJ ANSI Bangla (no Unicode Bangla, lots of Latin-1/punctuation glyphs), or
    Unicode Bangla in the wrong letter order (many words starting with a vowel sign)."""
    words = re.findall(r"[\u0980-\u09ff]+", text or "")
    if len(words) >= 20 and sum(1 for w in words if "\u09be" <= w[0] <= "\u09cd") / len(words) > 0.05:
        return True
    t = re.sub(r"(?i)scanned\s+with\s+camscanner|camscanner", "", text or "")
    t = "".join(t.split())
    if len(t) < 100:
        return True
    if any(_BN_RANGE[0] <= c <= _BN_RANGE[1] for c in t):
        return False
    odd = sum(1 for c in t if "\u0080" <= c <= "\u02ff" or "\u2000" <= c <= "\u20ff")
    return odd / len(t) > 0.02


def _load_input(doc: Document, storage: Storage) -> tuple[str | None, bytes | None, bool]:
    """(text for the LLM, pdf bytes, scanned). A PDF whose text layer is missing or unreadable goes
    to the LLM as bytes (and is treated as scanned: never auto-published)."""
    text = (doc.text or "").strip()
    if doc.storage_path and pdf_text_unreadable(text):
        return None, storage.get(doc.storage_path), True
    if text:
        return f"{doc.title}\n\n{text}", None, False
    raise ValueError("document has no text and no stored file")


def _not_worth_reading(doc: Document, today: date) -> str | None:
    """Why a notice needs no AI call, judged from its title alone."""
    if is_postgraduate_only(doc.title):
        return "audience: postgraduate"
    if not doc.baseline:
        return None
    if is_menu_label(doc.title):
        return "menu label"
    session_start = latest_session_start(doc.title)
    season = today.year if today.month >= 7 else today.year - 1
    if session_start is not None and session_start < season:
        return "earlier session"
    return None


def _process(
    session: Session, doc: Document, router: LLMRouter, storage: Storage, client: httpx.Client,
    settings: Settings, today: date, stats: dict[str, Any],
) -> None:  # fmt: skip
    unreadable_pdf = bool(doc.storage_path) and pdf_text_unreadable(doc.text)
    asked = doc.requested_at is not None  # by the admin: no filter, and never posted without approval
    if not asked and not unreadable_pdf and not looks_admission_related(f"{doc.title}\n{doc.text or ''}"):
        doc.status = "irrelevant"
        stats["irrelevant"] += 1
        return
    if not asked and (reason := _not_worth_reading(doc, today)):
        doc.status, doc.error = "irrelevant", reason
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
    if doc.baseline:
        problems.append("baseline")

    # Confirmation fetch only for otherwise-clean extractions (a new session alone does not block it).
    blocking = [p for p in problems if p != "session_not_active"]
    confirmed, official_text = False, None
    if (
        doc.tier != 1
        and result.is_admission_notice
        and not blocking
        and not evidence_problems
        and not scanned
        and result.confidence >= settings.auto_post_min_confidence
    ):
        confirmed, official_text = _confirmed_by_official(session, result, inst, client, settings)
    link_sources = (doc.text, doc.title) if doc.tier == 1 else (official_text,)
    if result.is_admission_notice and _links_unverified(result, inst, *link_sources):
        problems.append("link_unverified")

    if (doc.source.parser_config or {}).get("insecure_tls") or not doc.url.startswith("https://"):
        problems.append("unverified_site")  # someone else could have answered: a person looks first
    if result.is_admission_notice and result.audience is None:
        problems.append("audience_unknown")
    if asked:
        problems.append("admin_requested")
    for_channel = result.is_admission_notice and result.audience in ("undergraduate", None)
    cycle = None
    if for_channel:
        trusted = (
            (doc.tier == 1 or confirmed)
            and not doc.baseline
            and not evidence_problems
            and not {"unverified_site", "audience_unknown", "admin_requested"} & set(problems)
        )
        cycle = _find_cycle(session, inst, result, doc, problems, trusted)
    publishable = (
        for_channel
        and (doc.tier == 1 or confirmed)
        and not evidence_problems
        and not problems
        and not scanned
        and result.confidence >= settings.auto_post_min_confidence
    )
    # An earlier reading of this notice must not become a second post.
    session.execute(
        update(Extraction)
        .where(Extraction.document_id == doc.id, Extraction.edited_at.is_(None))
        .values(edited_at=datetime.now(UTC))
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
    if not for_channel and not asked:
        doc.status = "irrelevant"
        reason = f"audience: {result.audience}" if result.is_admission_notice else "not an admission notice"
        doc.error = reason
        stats["irrelevant"] += 1
        return
    if cycle is not None:
        ok_facts = [f for f, ps in per_fact if not ps]
        stats["events_corroborated"] += _corroborate(session, cycle, doc, ok_facts)
    doc.status, doc.error = "analyzed", None
    stats["analyzed"] += 1
    stats["publishable"] += int(publishable)


MAX_ANALYZE_ATTEMPTS = 12  # overloaded free AI models can stay busy for hours; runs are 30 min apart


def _is_transient_analyze_error(exc: Exception) -> bool:
    if isinstance(exc, httpx.HTTPError):
        return True
    return isinstance(exc, AllProvidersFailed) and exc.transient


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
        "events_corroborated": 0, "quota_exhausted": False,
    }  # fmt: skip
    # New (non-baseline) notices first: they are the ones that can become posts.
    # The baseline backlog only fills profiles, so it waits for spare AI calls.
    ids = session.scalars(
        select(Document.id)
        .where(Document.status == "fetched")
        .order_by(
            Document.baseline.asc(),
            Document.attempts.asc(),
            # Newest of the backlog first; notices without a date come after the dated ones.
            case((Document.baseline, Document.published_at)).desc().nulls_last(),
            case((Document.baseline, -Document.id), else_=Document.id),
        )
    ).all()
    baseline_from: int | None = None  # calls used when the baseline backlog began
    for doc_id in ids:
        doc = session.get(Document, doc_id)
        if doc.baseline:
            if baseline_from is None:
                baseline_from = router.calls_used
            if router.calls_used - baseline_from >= settings.llm_baseline_calls_per_run:
                break
        before = dict(stats)
        try:
            with session.begin_nested():  # one bad document must not roll back the run
                _process(session, doc, router, storage, client, settings, today, stats)
            stats["processed"] += 1
        except Deferred:
            stats.clear(), stats.update(before)
            stats["quota_exhausted"] = True
            session.rollback()
            continue
        except QuotaExhausted:
            stats.clear(), stats.update(before)
            if router.calls_used >= router.max_calls and not router.exhausted_providers:
                stats["call_cap_reached"] = True  # normal backlog throttling, not a provider quota: no alert
            else:
                stats["quota_exhausted"] = True
            session.rollback()
            break
        except Exception as e:  # noqa: BLE001 - retry transient failures up to 3 attempts, else needs_review
            stats.clear(), stats.update(before)
            doc = session.get(Document, doc_id)
            err = strip_nul(f"{type(e).__name__}: {e}")[:500]
            if _is_transient_analyze_error(e):
                doc.attempts = (doc.attempts or 0) + 1
                doc.error = err
                if doc.attempts >= MAX_ANALYZE_ATTEMPTS:
                    doc.status = "needs_review"
                    stats["needs_review"] += 1
                else:
                    doc.status = "fetched"
                    stats["retry_later"] = stats.get("retry_later", 0) + 1
                stats["processed"] += 1
            else:
                if not isinstance(e, AllProvidersFailed | ValidationError | ValueError | OSError):
                    log.exception("analyst failed on document %s", doc_id)
                doc.status, doc.error = "needs_review", err
                stats["needs_review"] += 1
                stats["processed"] += 1
        session.commit()
    if router.exhausted_providers:
        for name in sorted(router.exhausted_providers):
            record_health(session, name, "degraded", "কোটা শেষ (বিশ্লেষণের সময়)")
        session.commit()
    return stats

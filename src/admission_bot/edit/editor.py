"""Editor worker: analyzed extractions -> TimelineEvents/Units/Changes -> scheduled/pending Posts."""

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from admission_bot.analyze.schema import ExtractedFact, ExtractionResult
from admission_bot.config import Settings
from admission_bot.db.models import (
    NO_DATE,
    AdmissionCycle,
    AppSetting,
    Change,
    Document,
    EventDocument,
    Extraction,
    Institution,
    Post,
    Source,
    TimelineEvent,
    Unit,
)
from admission_bot.edit.compose import render_post
from admission_bot.edit.priority import Priority, priority_for
from admission_bot.registry.loader import OTHER_SLUG
from admission_bot.text import bn_date, strip_nul

_PRIORITY_RANK: dict[str, int] = {"urgent": 0, "normal": 1, "low": 2}
_PROFILE_FIELDS = (
    ("fee_bn", "application_fee_bn"),
    ("eligibility_bn", "eligibility_bn"),
    ("exam_pattern_bn", "exam_pattern_bn"),
)
_LINK_FIELDS = (
    ("apply", "apply_url"),
    ("admit", "admit_url"),
    ("result", "result_url"),
)


def _is_paused(session: Session) -> bool:
    row = session.get(AppSetting, "paused")
    if row is None or row.value is None:
        return False
    if isinstance(row.value, str):
        return row.value.strip().lower() in ("1", "true", "yes")
    if isinstance(row.value, dict):
        return bool(row.value.get("paused", row.value.get("enabled", False)))
    return bool(row.value)


def _as_utc_naive(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(UTC).replace(tzinfo=None)


def _is_newer_than(doc: Document, old_doc: Document | None) -> bool:
    if old_doc is None:
        return True
    if doc.published_at is not None and old_doc.published_at is not None:
        new_t, old_t = _as_utc_naive(doc.published_at), _as_utc_naive(old_doc.published_at)
        if new_t < old_t:
            return False
        if new_t > old_t:
            return True
    return doc.id >= old_doc.id


def _link_event_doc(session: Session, event_id: int, doc_id: int | None) -> bool:
    if not doc_id or session.get(EventDocument, (event_id, doc_id)):
        return False
    session.add(EventDocument(timeline_event_id=event_id, document_id=doc_id))
    session.flush()
    return True


def _find_cycle(
    session: Session, inst: Institution | None, result: ExtractionResult
) -> AdmissionCycle | None:
    if inst is None or inst.slug == OTHER_SLUG:
        return None
    cycles = session.scalars(select(AdmissionCycle).where(AdmissionCycle.institution_id == inst.id)).all()
    if result.session:
        for c in cycles:
            if c.session == result.session:
                return c
        return None
    active = [c for c in cycles if c.active]
    return active[0] if len(active) == 1 else None


def _resolve_unit(
    session: Session, cycle: AdmissionCycle, raw_unit: str, *, create: bool
) -> tuple[int | None, int | None]:
    """Return (unit_id, unit_key). When create=False and unit is missing, returns (None, None)."""
    code = strip_nul(raw_unit).strip()[:32]
    if not code:
        return None, 0
    unit = session.scalar(select(Unit).where(Unit.cycle_id == cycle.id, Unit.code == code))
    if unit is None:
        if not create:
            return None, None
        unit = Unit(cycle_id=cycle.id, code=code, name_bn=code)
        session.add(unit)
        session.flush()
    return unit.id, unit.id


def _record_change(
    session: Session,
    *,
    entity: str,
    entity_id: int | None,
    cycle_id: int,
    field: str,
    old_value: str | None,
    new_value: str | None,
    document_id: int,
    status: str,
    decided_by: str | None = None,
) -> Change:
    ch = Change(
        entity=entity,
        entity_id=entity_id,
        cycle_id=cycle_id,
        field=field,
        old_value=old_value,
        new_value=new_value,
        document_id=document_id,
        status=status,
        decided_by=decided_by,
    )
    session.add(ch)
    return ch


def _priority_for_facts(facts: list[ExtractedFact], inst: Institution, today: date) -> Priority:
    if not facts:
        return priority_for("other", None, inst.popularity_tier, inst.category, today)
    prios = [priority_for(f.event_type, f.date, inst.popularity_tier, inst.category, today) for f in facts]
    return min(prios, key=lambda p: _PRIORITY_RANK[p])


def _best_link(result: ExtractionResult, doc: Document) -> str | None:
    return (
        result.links.apply
        or result.links.admit
        or result.links.result
        or result.links.official
        or result.official_notice_url
        or (doc.url if doc.tier == 1 else None)
    )


def _common_unit(facts: list[ExtractedFact]) -> str:
    units = {f.unit.strip() for f in facts if f.unit.strip()}
    return next(iter(units)) if len(units) == 1 else ""


def _build_reason(
    ex: Extraction,
    doc: Document,
    settings: Settings,
    conflict_reasons: list[str],
    *,
    paused: bool,
    profile_only: bool,
) -> str:
    reasons: list[str] = []

    def add(r: str) -> None:
        if r and r not in reasons:
            reasons.append(r)

    for p in ex.evidence_problems or []:
        add(p)
    for p in ex.validation_problems or []:
        add(p)
    if ex.scanned:
        add("scanned_pdf")
    if doc.tier != 1 and not ex.confirmed_official:
        add("unconfirmed_t2")
    if ex.confidence is not None and float(ex.confidence) < settings.auto_post_min_confidence:
        add("low_confidence")
    for r in conflict_reasons:
        add(r)
    if profile_only:
        add("profile_change_pending")
    if paused:
        add("paused")
    return ", ".join(reasons) or "needs_review"


def _apply_facts(
    session: Session,
    cycle: AdmissionCycle | None,
    doc: Document,
    result: ExtractionResult,
    *,
    trusted_for_profile: bool,
    stats: dict[str, Any],
) -> tuple[
    list[tuple[TimelineEvent, ExtractedFact]],
    list[tuple[TimelineEvent, ExtractedFact, date | None, date | None]],
    list[str],
    bool,
]:
    new_or_upgraded: list[tuple[TimelineEvent, ExtractedFact]] = []
    date_changes: list[tuple[TimelineEvent, ExtractedFact, date | None, date | None]] = []
    conflict_reasons: list[str] = []
    duplicate_count = 0

    if cycle is None or not result.facts:
        return new_or_upgraded, date_changes, conflict_reasons, False

    for fact in result.facts:
        unit_id, unit_key = _resolve_unit(session, cycle, fact.unit, create=trusted_for_profile)
        if unit_key is None:
            continue
        key_date = fact.date or NO_DATE
        exact = session.scalar(
            select(TimelineEvent).where(
                TimelineEvent.cycle_id == cycle.id,
                TimelineEvent.unit_key == unit_key,
                TimelineEvent.event_type == fact.event_type,
                TimelineEvent.key_date == key_date,
            )
        )
        if exact is not None:
            if exact.verification == "unverified":
                if trusted_for_profile:
                    old_doc_id = exact.document_id
                    exact.end_date = fact.end_date
                    exact.time_text = fact.time_text
                    exact.display_bn = fact.display_bn
                    exact.verification = "official"
                    exact.document_id = doc.id
                    session.flush()
                    if old_doc_id and old_doc_id != doc.id:
                        _link_event_doc(session, exact.id, old_doc_id)
                    _record_change(
                        session,
                        entity="timeline_event",
                        entity_id=exact.id,
                        cycle_id=cycle.id,
                        field="verification",
                        old_value="unverified",
                        new_value="official",
                        document_id=doc.id,
                        status="applied",
                        decided_by="auto",
                    )
                    stats["events_upgraded"] += 1
                    stats["changes_applied"] += 1
                    new_or_upgraded.append((exact, fact))
            elif fact.end_date is not None and fact.end_date != exact.end_date:
                old_doc = session.get(Document, exact.document_id) if exact.document_id else None
                if (
                    trusted_for_profile
                    and doc.tier == 1
                    and exact.verification == "official"
                    and _is_newer_than(doc, old_doc)
                ):
                    old_end, old_doc_id = exact.end_date, exact.document_id
                    exact.end_date = fact.end_date
                    exact.time_text = fact.time_text
                    exact.display_bn = fact.display_bn
                    exact.document_id = doc.id
                    session.flush()
                    if old_doc_id and old_doc_id != doc.id:
                        _link_event_doc(session, exact.id, old_doc_id)
                    _record_change(
                        session,
                        entity="timeline_event",
                        entity_id=exact.id,
                        cycle_id=cycle.id,
                        field="end_date",
                        old_value=old_end.isoformat() if old_end else None,
                        new_value=fact.end_date.isoformat(),
                        document_id=doc.id,
                        status="applied",
                        decided_by="auto",
                    )
                    stats["events_updated"] += 1
                    stats["changes_applied"] += 1
                    date_changes.append((exact, fact, old_end, fact.end_date))
                else:
                    _record_change(
                        session,
                        entity="timeline_event",
                        entity_id=exact.id,
                        cycle_id=cycle.id,
                        field="end_date",
                        old_value=exact.end_date.isoformat() if exact.end_date else None,
                        new_value=fact.end_date.isoformat(),
                        document_id=doc.id,
                        status="pending",
                    )
                    stats["changes_pending"] += 1
                    conflict_reasons.append(
                        "admin_approved_conflict"
                        if exact.verification == "admin_approved"
                        else ("t2_date_conflict" if doc.tier != 1 else "date_conflict")
                    )
            else:
                if exact.document_id != doc.id and _link_event_doc(session, exact.id, doc.id):
                    stats["events_corroborated"] += 1
                duplicate_count += 1
            continue

        prior = session.scalar(
            select(TimelineEvent)
            .where(
                TimelineEvent.cycle_id == cycle.id,
                TimelineEvent.unit_key == unit_key,
                TimelineEvent.event_type == fact.event_type,
                or_(TimelineEvent.document_id.is_(None), TimelineEvent.document_id != doc.id),
            )
            .order_by(TimelineEvent.id.desc())
        )
        if prior is not None and fact.date is not None and prior.date != fact.date:
            old_doc = session.get(Document, prior.document_id) if prior.document_id else None
            if prior.verification == "admin_approved":
                _record_change(
                    session,
                    entity="timeline_event",
                    entity_id=prior.id,
                    cycle_id=cycle.id,
                    field="date",
                    old_value=prior.date.isoformat() if prior.date else None,
                    new_value=fact.date.isoformat(),
                    document_id=doc.id,
                    status="pending",
                )
                stats["changes_pending"] += 1
                conflict_reasons.append("admin_approved_conflict")
            elif not trusted_for_profile or doc.tier != 1:
                if prior.verification == "official":
                    _record_change(
                        session,
                        entity="timeline_event",
                        entity_id=prior.id,
                        cycle_id=cycle.id,
                        field="date",
                        old_value=prior.date.isoformat() if prior.date else None,
                        new_value=fact.date.isoformat(),
                        document_id=doc.id,
                        status="pending",
                    )
                    stats["changes_pending"] += 1
                    conflict_reasons.append("t2_date_conflict" if doc.tier != 1 else "date_conflict")
            elif prior.verification == "official" and not _is_newer_than(doc, old_doc):
                _record_change(
                    session,
                    entity="timeline_event",
                    entity_id=prior.id,
                    cycle_id=cycle.id,
                    field="date",
                    old_value=prior.date.isoformat() if prior.date else None,
                    new_value=fact.date.isoformat(),
                    document_id=doc.id,
                    status="pending",
                )
                stats["changes_pending"] += 1
                conflict_reasons.append("older_notice_conflict")
            else:
                old_date, old_doc_id = prior.date, prior.document_id
                prior.date = fact.date
                prior.end_date = fact.end_date
                prior.time_text = fact.time_text
                prior.display_bn = fact.display_bn
                prior.verification = "official"
                prior.document_id = doc.id
                session.flush()
                if old_doc_id and old_doc_id != doc.id:
                    _link_event_doc(session, prior.id, old_doc_id)
                _record_change(
                    session,
                    entity="timeline_event",
                    entity_id=prior.id,
                    cycle_id=cycle.id,
                    field="date",
                    old_value=old_date.isoformat() if old_date else None,
                    new_value=fact.date.isoformat(),
                    document_id=doc.id,
                    status="applied",
                    decided_by="auto",
                )
                stats["events_updated"] += 1
                stats["changes_applied"] += 1
                date_changes.append((prior, fact, old_date, fact.date))
            continue

        if trusted_for_profile:
            ev = TimelineEvent(
                cycle_id=cycle.id,
                unit_id=unit_id,
                event_type=fact.event_type,
                date=fact.date,
                end_date=fact.end_date,
                time_text=fact.time_text,
                display_bn=fact.display_bn,
                verification="official",
                document_id=doc.id,
            )
            session.add(ev)
            session.flush()
            _record_change(
                session,
                entity="timeline_event",
                entity_id=ev.id,
                cycle_id=cycle.id,
                field="date",
                old_value=None,
                new_value=fact.date.isoformat() if fact.date else None,
                document_id=doc.id,
                status="applied",
                decided_by="auto",
            )
            stats["events_created"] += 1
            stats["changes_applied"] += 1
            new_or_upgraded.append((ev, fact))

    all_duplicates = (
        duplicate_count == len(result.facts)
        and not new_or_upgraded
        and not date_changes
        and not conflict_reasons
    )
    return new_or_upgraded, date_changes, conflict_reasons, all_duplicates


def _apply_cycle_fields(
    session: Session,
    cycle: AdmissionCycle | None,
    doc: Document,
    result: ExtractionResult,
    *,
    trusted_for_profile: bool,
    now: datetime,
    stats: dict[str, Any],
) -> int:
    """Apply cycle link updates (when trusted) and queue fee/eligibility/exam-pattern changes as pending."""
    if cycle is None:
        return 0
    if trusted_for_profile:
        for link_attr, cycle_attr in _LINK_FIELDS:
            val = getattr(result.links, link_attr)
            if val and getattr(cycle, cycle_attr) != val:
                old_val = getattr(cycle, cycle_attr)
                setattr(cycle, cycle_attr, val)
                cycle.verified_at = now
                _record_change(
                    session,
                    entity="admission_cycle",
                    entity_id=cycle.id,
                    cycle_id=cycle.id,
                    field=cycle_attr,
                    old_value=old_val,
                    new_value=val,
                    document_id=doc.id,
                    status="applied",
                    decided_by="auto",
                )
                stats["changes_applied"] += 1

    pending_added = 0
    for res_attr, cycle_attr in _PROFILE_FIELDS:
        raw_val = getattr(result, res_attr)
        new_val = strip_nul(raw_val).strip() if raw_val else None
        if not new_val or getattr(cycle, cycle_attr) == new_val:
            continue
        exists = session.scalar(
            select(Change.id).where(
                Change.cycle_id == cycle.id,
                Change.field == cycle_attr,
                Change.new_value == new_val,
                Change.status == "pending",
            )
        )
        if not exists:
            _record_change(
                session,
                entity="admission_cycle",
                entity_id=cycle.id,
                cycle_id=cycle.id,
                field=cycle_attr,
                old_value=getattr(cycle, cycle_attr),
                new_value=new_val,
                document_id=doc.id,
                status="pending",
            )
            stats["changes_pending"] += 1
        pending_added += 1
    return pending_added


def _edit_one(
    session: Session,
    ex: Extraction,
    doc: Document,
    settings: Settings,
    now: datetime,
    today: date,
    paused: bool,
    stats: dict[str, Any],
) -> Source | None:
    result = ExtractionResult.model_validate(ex.raw)
    source = session.get(Source, doc.source_id) if doc.source_id else None
    if not result.is_admission_notice:
        ex.edited_at = now
        return source

    inst = session.get(Institution, doc.institution_id) if doc.institution_id else None
    if inst is None:
        inst = session.scalar(select(Institution).where(Institution.slug == OTHER_SLUG))
    cycle = _find_cycle(session, inst, result)

    is_baseline = bool(doc.baseline or (source is not None and not source.baseline_done))
    non_baseline_val_problems = [p for p in (ex.validation_problems or []) if p != "baseline"]
    trusted_for_profile = bool(ex.publishable) or (
        is_baseline
        and (doc.tier == 1 or ex.confirmed_official)
        and not (ex.evidence_problems or [])
        and not non_baseline_val_problems
        and not ex.scanned
        and ex.confidence is not None
        and float(ex.confidence) >= settings.auto_post_min_confidence
    )

    if ex.evidence_problems:
        new_or_upgraded, date_changes, conflict_reasons, all_duplicates = [], [], [], False
    else:
        new_or_upgraded, date_changes, conflict_reasons, all_duplicates = _apply_facts(
            session, cycle, doc, result, trusted_for_profile=trusted_for_profile, stats=stats
        )
    pending_profile = _apply_cycle_fields(
        session, cycle, doc, result, trusted_for_profile=trusted_for_profile, now=now, stats=stats
    )

    tier_label = "official" if (doc.tier == 1 or ex.confirmed_official) else "news"
    link = _best_link(result, doc)

    if is_baseline:
        if trusted_for_profile and (new_or_upgraded or date_changes):
            doc.public = True
        stats["baseline_skipped"] += 1
    elif all_duplicates and not pending_profile:
        pass  # duplicate event: already corroborated, no new post
    elif inst is not None:
        if date_changes and not conflict_reasons and ex.publishable:
            for idx, (ev, fact, old_d, new_d) in enumerate(date_changes):
                facts_for_post = result.facts if len(date_changes) == 1 else [fact]
                prio = _priority_for_facts(facts_for_post, inst, today)
                old_str = bn_date(old_d) if old_d else "অনির্ধারিত"
                new_str = bn_date(new_d) if new_d else "অনির্ধারিত"
                body = render_post(
                    "date_change",
                    institution=inst,
                    unit=_common_unit(facts_for_post),
                    title_bn=result.title_bn,
                    facts=facts_for_post,
                    link=link,
                    tier_label=tier_label,
                    priority=prio,
                    old_new=(old_str, new_str),
                    summary_bn=result.summary_bn if idx == 0 else None,
                )
                if paused:
                    session.add(
                        Post(
                            kind="date_change", text=body, status="pending_approval",
                            priority_level=prio, reason="paused", document_id=doc.id,
                            timeline_event_id=ev.id, scheduled_for=None,
                        )
                    )  # fmt: skip
                    stats["posts_pending"] += 1
                else:
                    session.add(
                        Post(
                            kind="date_change", text=body, status="scheduled",
                            priority_level=prio, document_id=doc.id, timeline_event_id=ev.id,
                            scheduled_for=None if prio == "low" else now, decided_by="auto",
                        )
                    )  # fmt: skip
                    doc.public = True
                    stats["posts_scheduled"] += 1
        else:
            profile_only = not result.facts and bool(pending_profile)
            auto_ok = bool(ex.publishable) and not conflict_reasons and not paused and not profile_only
            prio = _priority_for_facts(result.facts, inst, today)
            body = render_post(
                "new_notice",
                institution=inst,
                unit=_common_unit(result.facts),
                title_bn=result.title_bn,
                facts=result.facts,
                link=link,
                tier_label=tier_label,
                priority=prio,
                summary_bn=result.summary_bn,
            )
            primary_ev = new_or_upgraded[0][0] if new_or_upgraded else None
            if auto_ok:
                session.add(
                    Post(
                        kind="new_notice", text=body, status="scheduled", priority_level=prio,
                        document_id=doc.id, timeline_event_id=primary_ev.id if primary_ev else None,
                        scheduled_for=None if prio == "low" else now, decided_by="auto",
                    )
                )  # fmt: skip
                doc.public = True
                stats["posts_scheduled"] += 1
            else:
                reason = _build_reason(
                    ex,
                    doc,
                    settings,
                    conflict_reasons,
                    paused=paused and bool(ex.publishable) and not conflict_reasons and not profile_only,
                    profile_only=profile_only,
                )
                session.add(
                    Post(
                        kind="new_notice", text=body, status="pending_approval", priority_level=prio,
                        reason=reason, document_id=doc.id,
                        timeline_event_id=primary_ev.id if primary_ev else None, scheduled_for=None,
                    )
                )  # fmt: skip
                stats["posts_pending"] += 1

    ex.edited_at = now
    return source


def edit(session: Session, settings: Settings, now: datetime) -> dict[str, Any]:
    """Process all analyzed documents whose extraction has not yet been edited."""
    stats: dict[str, Any] = {
        "processed": 0,
        "events_created": 0,
        "events_updated": 0,
        "events_upgraded": 0,
        "events_corroborated": 0,
        "changes_applied": 0,
        "changes_pending": 0,
        "posts_scheduled": 0,
        "posts_pending": 0,
        "baseline_skipped": 0,
    }
    today = now.astimezone(settings.tz).date() if now.tzinfo else now.date()
    paused = _is_paused(session)
    rows = session.execute(
        select(Extraction.id, Document.id)
        .join(Document, Extraction.document_id == Document.id)
        .where(Document.status == "analyzed", Extraction.edited_at.is_(None))
        .order_by(Extraction.id)
    ).all()

    baseline_sources_to_mark: set[int] = set()
    for ex_id, doc_id in rows:
        ex = session.get(Extraction, ex_id)
        doc = session.get(Document, doc_id)
        if ex is None or doc is None:
            continue
        source = _edit_one(session, ex, doc, settings, now, today, paused, stats)
        if source is not None and not source.baseline_done:
            baseline_sources_to_mark.add(source.id)
        stats["processed"] += 1

    for src_id in baseline_sources_to_mark:
        src = session.get(Source, src_id)
        if src is not None:
            src.baseline_done = True
    session.commit()
    return stats

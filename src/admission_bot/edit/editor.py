"""Editor worker: analyzed extractions -> TimelineEvents/Units/Changes -> scheduled/pending Posts."""

import logging
import re
import unicodedata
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
from admission_bot.text import bn_date, strip_nul, to_ascii_digits

log = logging.getLogger(__name__)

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
SINGLE_INSTANCE_EVENT_TYPES = frozenset(
    {"application_start", "application_deadline", "admit_card", "exam"}
)
_URL_OR_DOMAIN_RE = re.compile(
    r"(?:https?|ftp|tg)://|mailto:|www\."
    r"|(?<![A-Za-z0-9._%+-])[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\.[A-Za-z]{2,}(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_HANDLE_RE = re.compile(r"@[A-Za-z0-9_]+")
_PHONE_TEN_RE = re.compile(r"(?<!\d)\d{10,}(?!\d)")
# Searched inside each digit segment (digits joined across any non-letter separators).
_MOBILE_RE = re.compile(r"(?:880)?0?1[3-9]\d{8}|880\d{6,}")
_HOTLINE_RE = re.compile(r"0\d{9,10}")  # landline / 096xx hotlines
_NUM_DATE_RE = re.compile(  # only plausible day/month/year with one repeated separator
    r"(?<![\d/.\-])(?:0?[1-9]|[12]\d|3[01])([/.\-])(?:0?[1-9]|1[0-2])\1(?:20)?\d{2}(?![/.\-]?\d)"
)
_DOT_LOOKALIKES = str.maketrans({"\u3002": ".", "\uff0e": ".", "\uff61": "."})
_EXTRA_IGNORABLE = (
    ("\u034f", "\u034f"), ("\u115f", "\u1160"), ("\u17b4", "\u17b5"), ("\u180b", "\u180f"),
    ("\u3164", "\u3164"), ("\ufe00", "\ufe0f"), ("\uffa0", "\uffa0"), ("\U000e0000", "\U000e0fff"),
)  # fmt: skip


def _ignorable(c: str) -> bool:
    return unicodedata.category(c) == "Cf" or any(lo <= c <= hi for lo, hi in _EXTRA_IGNORABLE)


def _canon(value: str) -> str:
    """NFKC, map IDNA dot look-alikes to '.', drop default-ignorable (invisible) characters."""
    value = unicodedata.normalize("NFKC", value).translate(_DOT_LOOKALIKES)
    return "".join(c for c in value if not _ignorable(c))


def _phone_segments(value: str) -> list[str]:
    """Digit runs joined across any non-letter separators (spaces, newlines, punctuation, '+', marks
    not attached to letters). Letters (L/M) end a segment, so numbers in normal prose don't merge.
    Numeric dates are removed first so date ranges are not read as phone numbers."""
    text = _NUM_DATE_RE.sub(" x ", to_ascii_digits(value))
    segments, cur = [], []
    prev_letter = False
    for c in text:
        cat = unicodedata.category(c)[0]
        if c.isdigit():
            cur.append(c)
            prev_letter = False
        elif cat == "L" or (
            cat == "M" and prev_letter
        ):  # a mark ends a segment only when it sits on a letter
            if cur:
                segments.append("".join(cur))
            cur = []
            prev_letter = True
        elif cat != "M":
            prev_letter = False
    if cur:
        segments.append("".join(cur))
    return segments


def _text_is_unsafe(value: str | None) -> bool:
    if not value:
        return False
    for form in (value, _canon(value)):  # check raw and canonical: what is published is the raw text
        if _URL_OR_DOMAIN_RE.search(form) or _HANDLE_RE.search(form):
            return True
        if _PHONE_TEN_RE.search(to_ascii_digits(form)):
            return True
    # Phone numbers: separators of any kind or length are ignored.
    return any(_MOBILE_RE.search(seg) or _HOTLINE_RE.search(seg) for seg in _phone_segments(_canon(value)))


def _has_unsafe_text(result: ExtractionResult) -> bool:
    """True when any model-authored text field contains a URL/domain, @handle, or phone number."""
    fields: list[str | None] = [result.title_bn, result.summary_bn]
    for fact in result.facts:
        fields.append(fact.display_bn)
        fields.append(fact.time_text)
        fields.append(fact.unit)
    return any(_text_is_unsafe(v) for v in fields)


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
    """Fail closed: True only when both published_at values exist and `doc` is strictly later."""
    if old_doc is None or doc.published_at is None or old_doc.published_at is None:
        return False
    return _as_utc_naive(doc.published_at) > _as_utc_naive(old_doc.published_at)


def _recency_reason(doc: Document, old_doc: Document | None) -> str:
    if (
        old_doc is not None
        and doc.published_at is not None
        and old_doc.published_at is not None
        and _as_utc_naive(doc.published_at) < _as_utc_naive(old_doc.published_at)
    ):
        return "older_notice_conflict"
    return "recency_unknown"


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
    no_facts: bool,
    summary_unsafe: bool,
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
    if summary_unsafe:
        add("summary_unsafe")
    if profile_only:
        add("profile_change_pending")
    if no_facts:
        add("no_facts")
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
                    if exact.verification == "admin_approved":
                        conflict_reasons.append("admin_approved_conflict")
                    elif not trusted_for_profile or doc.tier != 1:
                        conflict_reasons.append("t2_date_conflict" if doc.tier != 1 else "date_conflict")
                    else:
                        conflict_reasons.append(_recency_reason(doc, old_doc))
            else:
                if exact.document_id != doc.id and _link_event_doc(session, exact.id, doc.id):
                    stats["events_corroborated"] += 1
                duplicate_count += 1
            continue

        if fact.event_type in SINGLE_INSTANCE_EVENT_TYPES:
            # Lock check: any admin_approved event for the same (cycle, unit, event_type) blocks changes
            # or new events (including undated facts) when the date differs.
            admin_ev = session.scalar(
                select(TimelineEvent)
                .where(
                    TimelineEvent.cycle_id == cycle.id,
                    TimelineEvent.unit_key == unit_key,
                    TimelineEvent.event_type == fact.event_type,
                    TimelineEvent.verification == "admin_approved",
                )
                .order_by(TimelineEvent.id.desc())
            )
            if admin_ev is not None and admin_ev.date != fact.date:
                _record_change(
                    session,
                    entity="timeline_event",
                    entity_id=admin_ev.id,
                    cycle_id=cycle.id,
                    field="date",
                    old_value=admin_ev.date.isoformat() if admin_ev.date else None,
                    new_value=fact.date.isoformat() if fact.date else None,
                    document_id=doc.id,
                    status="pending",
                )
                stats["changes_pending"] += 1
                conflict_reasons.append("admin_approved_conflict")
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
                if not trusted_for_profile or doc.tier != 1:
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
                elif old_doc is None or old_doc.tier != 1:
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
                    conflict_reasons.append("date_change_review")
                elif not _is_newer_than(doc, old_doc):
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
                    conflict_reasons.append(_recency_reason(doc, old_doc))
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
    conflict_reasons: list[str],
    now: datetime,
    stats: dict[str, Any],
) -> int:
    """Apply cycle link updates (when trusted & gated) and queue fee/eligibility/exam-pattern as pending."""
    if cycle is None:
        return 0
    if trusted_for_profile:
        for link_attr, cycle_attr in _LINK_FIELDS:
            val = getattr(result.links, link_attr)
            if not val:
                continue
            old_val = getattr(cycle, cycle_attr)
            if old_val == val:
                continue
            if not old_val:
                can_apply = True
            else:
                last_change = session.scalar(
                    select(Change)
                    .where(
                        Change.entity == "admission_cycle",
                        Change.cycle_id == cycle.id,
                        Change.field == cycle_attr,
                        Change.status == "applied",
                    )
                    .order_by(Change.id.desc())
                )
                old_doc = (
                    session.get(Document, last_change.document_id)
                    if (last_change is not None and last_change.document_id)
                    else None
                )
                can_apply = (
                    doc.tier == 1
                    and not conflict_reasons
                    and last_change is not None
                    and last_change.decided_by == "auto"
                    and _is_newer_than(doc, old_doc)
                )
            if can_apply:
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
            else:
                exists = session.scalar(
                    select(Change.id).where(
                        Change.cycle_id == cycle.id,
                        Change.field == cycle_attr,
                        Change.new_value == val,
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
                        old_value=old_val,
                        new_value=val,
                        document_id=doc.id,
                        status="pending",
                    )
                    stats["changes_pending"] += 1
                if "link_conflict" not in conflict_reasons:
                    conflict_reasons.append("link_conflict")  # never auto-post a rejected link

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
        session,
        cycle,
        doc,
        result,
        trusted_for_profile=trusted_for_profile,
        conflict_reasons=conflict_reasons,
        now=now,
        stats=stats,
    )

    tier_label = "official" if (doc.tier == 1 or ex.confirmed_official) else "news"
    link = _best_link(result, doc)
    unsafe_text = _has_unsafe_text(result)
    has_verified_fact = bool(result.facts) and not (ex.evidence_problems or [])
    t2_confirmed = doc.tier != 1 and bool(ex.confirmed_official)

    if is_baseline:
        if trusted_for_profile and (new_or_upgraded or date_changes):
            doc.public = True
        stats["baseline_skipped"] += 1
    elif all_duplicates:
        pass  # duplicate event: already corroborated, never re-post
    elif inst is not None:
        if date_changes and not conflict_reasons and ex.publishable:
            auto_date_change = has_verified_fact and not unsafe_text and not paused
            for idx, (ev, fact, old_d, new_d) in enumerate(date_changes):
                facts_for_post = result.facts if len(date_changes) == 1 else [fact]
                prio = _priority_for_facts(facts_for_post, inst, today)
                old_str = bn_date(old_d) if old_d else "অনির্ধারিত"
                new_str = bn_date(new_d) if new_d else "অনির্ধারিত"
                post_summary = (
                    None if (auto_date_change and t2_confirmed) else (result.summary_bn if idx == 0 else None)
                )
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
                    summary_bn=post_summary,
                )
                if auto_date_change:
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
                    reason = _build_reason(
                        ex,
                        doc,
                        settings,
                        conflict_reasons,
                        paused=paused and not unsafe_text,
                        profile_only=False,
                        no_facts=not result.facts,
                        summary_unsafe=unsafe_text,
                    )
                    session.add(
                        Post(
                            kind="date_change", text=body, status="pending_approval",
                            priority_level=prio, reason=reason, document_id=doc.id,
                            timeline_event_id=ev.id, scheduled_for=None,
                        )
                    )  # fmt: skip
                    stats["posts_pending"] += 1
        else:
            profile_only = not result.facts and bool(pending_profile)
            auto_ok = (
                bool(ex.publishable)
                and has_verified_fact
                and not unsafe_text
                and not conflict_reasons
                and not paused
                and not profile_only
            )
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
                summary_bn=None if (auto_ok and t2_confirmed) else result.summary_bn,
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
                    paused=(
                        paused
                        and bool(ex.publishable)
                        and has_verified_fact
                        and not unsafe_text
                        and not conflict_reasons
                        and not profile_only
                    ),
                    profile_only=profile_only,
                    no_facts=not result.facts,
                    summary_unsafe=unsafe_text,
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
        "errors": 0,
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
        before = dict(stats)
        try:
            with session.begin_nested():  # isolate per-document errors so one bad extraction never stalls
                ex = session.get(Extraction, ex_id)
                doc = session.get(Document, doc_id)
                if ex is None or doc is None:
                    continue
                source = _edit_one(session, ex, doc, settings, now, today, paused, stats)
                if source is not None and not source.baseline_done:
                    baseline_sources_to_mark.add(source.id)
            stats["processed"] += 1
        except Exception as e:  # noqa: BLE001 - park failing document for review and keep going
            stats.clear()
            stats.update(before)
            log.exception("editor failed on extraction %s (document %s)", ex_id, doc_id)
            ex = session.get(Extraction, ex_id)
            doc = session.get(Document, doc_id)
            if ex is not None:
                ex.edited_at = now
            if doc is not None:
                doc.status = "needs_review"
                doc.error = strip_nul(f"{type(e).__name__}: {e}")[:500]
            stats["errors"] += 1
            stats["processed"] += 1
        session.commit()

    if baseline_sources_to_mark:
        for src_id in baseline_sources_to_mark:
            src = session.get(Source, src_id)
            if src is not None:
                src.baseline_done = True
        session.commit()
    return stats

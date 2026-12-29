"""Dates a post gave that the database does not hold, so the website and the reminders miss them."""

from datetime import date

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from admission_bot.analyze.schema import ExtractedFact, ExtractionResult
from admission_bot.db.models import AdmissionCycle, Document, Extraction, Institution, Post, TimelineEvent
from admission_bot.edit.compose import EVENT_LABELS_BN, _date_text, _fit_escaped, plain_name
from admission_bot.edit.editor import _find_cycle, _resolve_unit

APPLICATION = ("application_start", "application_deadline")


def _stored(session: Session, cycle: AdmissionCycle, fact: ExtractedFact) -> list[TimelineEvent]:
    """The dates held for this kind of event, of the fact's unit and of the whole admission."""
    types = APPLICATION if fact.event_type in APPLICATION else (fact.event_type,)
    query = select(TimelineEvent).where(
        TimelineEvent.cycle_id == cycle.id,
        TimelineEvent.event_type.in_(types),
        TimelineEvent.date.is_not(None),
    )
    _, unit_key = _resolve_unit(session, cycle, fact.unit, create=False)
    if unit_key:  # no unit, or one we do not know ("Group A and B"), may be stored under any
        query = query.where(TimelineEvent.unit_key.in_((0, unit_key)))
    return list(session.scalars(query.order_by(TimelineEvent.date)))


def _is_stored(fact: ExtractedFact, stored: list[TimelineEvent]) -> bool:
    if any(
        e.event_type == fact.event_type and e.date == fact.date and fact.end_date in (None, e.end_date)
        for e in stored
    ):
        return True
    if fact.event_type not in APPLICATION or fact.end_date is None:
        return False
    # An application period is often stored as two events: its first day and its last.
    return any(e.event_type == "application_start" and e.date == fact.date for e in stored) and any(
        e.event_type == "application_deadline" and fact.end_date in (e.date, e.end_date) for e in stored
    )


def unsaved_dates(session: Session, post: Post, today: date) -> str | None:
    """A message for the admin about the dates of this post that were not stored; None if all were."""
    if post.kind not in ("new_notice", "date_change") or post.document_id is None:
        return None
    ex = session.scalar(
        select(Extraction).where(Extraction.document_id == post.document_id).order_by(Extraction.id.desc())
    )
    if ex is None:
        return None
    try:
        result = ExtractionResult.model_validate(ex.raw)
    except ValidationError:
        return None
    if not result.is_admission_notice or result.audience not in ("undergraduate", None):
        return None  # the editor keeps these dates out on purpose
    doc = session.get(Document, post.document_id)
    inst = session.get(Institution, doc.institution_id) if doc.institution_id else None
    cycle = _find_cycle(session, inst, result)
    if inst is None or cycle is None:
        return None

    lines: list[str] = []
    for fact in result.facts:
        if fact.date is None or (fact.end_date or fact.date) < today:
            continue
        stored = _stored(session, cycle, fact)
        if _is_stored(fact, stored):
            continue
        stored = [e for e in stored if e.event_type == fact.event_type]
        label = "অন্য তারিখ" if fact.event_type == "other" else EVENT_LABELS_BN[fact.event_type]
        line = f"• {label}"
        if fact.unit.strip():
            line += f" ({_fit_escaped(fact.unit.strip(), 60)})"
        line += f": {_date_text(fact.date, fact.end_date)}"
        if len(stored) == 1:
            line += f" (এখন আছে {_date_text(stored[0].date, stored[0].end_date)})"
        if line not in lines:
            lines.append(line)
    if not lines:
        return None
    if len(lines) > 15:
        lines[15:] = ["• আরও আছে"]
    return "\n".join(
        [
            f"⚠️ <b>পোস্ট #{post.id} গেছে, কিন্তু সব তারিখ সেভ হয়নি</b>",
            _fit_escaped(plain_name(inst), 150),
            "",
            *lines,
            "",
            "ওয়েবসাইট আর রিমাইন্ডারে এগুলো নেই। নোটিশের সাথে মিলিয়ে ড্যাশবোর্ডের "
            "“প্রতিষ্ঠান ও সেশন (Institutions)” পাতায় বসিয়ে দিন।",
        ]
    )

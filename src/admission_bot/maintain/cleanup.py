"""Storage cleanup: delete stored PDFs that are no longer needed, to stay inside Supabase's free storage.

The Document row is kept (its content_hash stops the Collector from fetching the file again, and its
official URL stays usable); only the stored copy goes and `storage_path` becomes NULL.

A file is deleted when nothing can still need it:
  - irrelevant documents, 7 days after they were fetched;
  - needs_review / error documents, 30 days after they were fetched;
  - analyzed documents whose every linked event (date or end_date) ended more than 14 days ago,
    or, with no linked event, 60 days after they were fetched.
Never deleted: unprocessed documents (new/fetched), documents with a post still waiting
(pending_approval/scheduled/sending) or a pending Change.
Also deletes worker_runs logs: successful/skipped/partial runs after 30 days, failed runs after 90
(failures feed the dashboard's activity log, so they stay longer).
Runs at most once per local day.
"""

import logging
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from admission_bot.config import Settings
from admission_bot.db.models import (
    AppSetting,
    Change,
    Document,
    EventDocument,
    Post,
    TimelineEvent,
    WorkerRun,
)
from admission_bot.storage import Storage

log = logging.getLogger(__name__)

IRRELEVANT_AFTER = timedelta(days=7)
FAILED_AFTER = timedelta(days=30)
EVENT_GRACE = timedelta(days=14)
NO_EVENT_AFTER = timedelta(days=60)
MAX_DELETES_PER_RUN = 200
RUN_LOG_AFTER = timedelta(days=30)
FAILED_RUN_LOG_AFTER = timedelta(days=90)


def _as_naive_utc(dt: datetime | None) -> datetime | None:
    if dt is None or dt.tzinfo is None:
        return dt
    return dt.astimezone(UTC).replace(tzinfo=None)


def _last_event_day(session: Session, doc_id: int) -> tuple[bool, date | None]:
    """(has events, latest end of any linked event)."""
    linked = select(EventDocument.timeline_event_id).where(EventDocument.document_id == doc_id)
    rows = session.execute(
        select(TimelineEvent.date, TimelineEvent.end_date).where(
            or_(TimelineEvent.document_id == doc_id, TimelineEvent.id.in_(linked))
        )
    ).all()
    if not rows:
        return False, None
    days = [d for row in rows for d in row if d is not None]
    return True, (max(days) if days else None)


def _still_needed(session: Session, doc_id: int) -> bool:
    waiting = session.scalar(
        select(func.count(Post.id)).where(
            Post.document_id == doc_id, Post.status.in_(("pending_approval", "scheduled", "sending"))
        )
    )
    pending = session.scalar(
        select(func.count(Change.id)).where(Change.document_id == doc_id, Change.status == "pending")
    )
    return bool(waiting or pending)


def _expired(session: Session, doc: Document, now: datetime, today: date) -> bool:
    fetched = _as_naive_utc(doc.fetched_at)
    now_n = _as_naive_utc(now)
    age = (now_n - fetched) if fetched else None
    if doc.status == "irrelevant":
        return age is not None and age >= IRRELEVANT_AFTER
    if doc.status in ("needs_review", "error"):
        return age is not None and age >= FAILED_AFTER
    if doc.status == "analyzed":
        has_events, last_day = _last_event_day(session, doc.id)
        if has_events:
            return last_day is not None and last_day < today - EVENT_GRACE
        return age is not None and age >= NO_EVENT_AFTER
    return False  # new / fetched: not processed yet


def cleanup(
    session: Session, storage: Storage, settings: Settings, now: datetime, dry_run: bool = False
) -> dict[str, Any]:
    today = now.astimezone(settings.tz).date()
    stats: dict[str, Any] = {"checked": 0, "deleted": 0, "would_delete": 0, "kept": 0, "errors": 0}
    gate = f"cleanup:{today.isoformat()}"
    if not dry_run and session.get(AppSetting, gate) is not None:
        stats["skipped_today"] = True
        return stats

    old_runs = or_(
        (WorkerRun.status != "failed") & (WorkerRun.started_at < now - RUN_LOG_AFTER),
        (WorkerRun.status == "failed") & (WorkerRun.started_at < now - FAILED_RUN_LOG_AFTER),
    )
    if dry_run:
        stats["runs_would_prune"] = session.scalar(select(func.count(WorkerRun.id)).where(old_runs)) or 0
    else:
        stats["runs_pruned"] = (
            session.execute(
                delete(WorkerRun).where(old_runs).execution_options(synchronize_session=False)
            ).rowcount
            or 0
        )
        session.commit()

    docs = session.scalars(
        select(Document).where(Document.storage_path.is_not(None)).order_by(Document.id.asc())
    ).all()
    for doc in docs:
        stats["checked"] += 1
        if not _expired(session, doc, now, today) or _still_needed(session, doc.id):
            stats["kept"] += 1
            continue
        if dry_run:
            stats["would_delete"] += 1
            continue
        if stats["deleted"] >= MAX_DELETES_PER_RUN:
            break
        try:
            storage.delete(doc.storage_path)
        except Exception as e:  # noqa: BLE001 - keep the path and retry tomorrow
            log.warning("could not delete stored file for document %s: %s", doc.id, type(e).__name__)
            stats["errors"] += 1
            continue
        # The notice itself did not change: keep updated_at, or the admin would see it as newly left out.
        session.execute(
            update(Document)
            .where(Document.id == doc.id)
            .values(storage_path=None, updated_at=Document.updated_at)
        )
        session.commit()
        stats["deleted"] += 1

    if not dry_run:
        session.add(AppSetting(key=gate, value=True))
        session.commit()
    return stats

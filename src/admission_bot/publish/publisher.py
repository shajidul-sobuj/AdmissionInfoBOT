"""Publisher worker: sends due channel posts (hourly capped), admin alerts, and approval requests."""

import logging
import re
from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from typing import Any

from pypdf import PdfReader
from sqlalchemy import case, func, or_, select, update
from sqlalchemy.orm import Session
from telegram.error import BadRequest, Forbidden, TimedOut

from admission_bot.collect.collector import PDF_PAGES
from admission_bot.config import QUIET_FROM, QUIET_UNTIL, Settings
from admission_bot.db.models import Document, EventDocument, Extraction, ExtraPost, Post, TimelineEvent
from admission_bot.edit.compose import LAST_DAY_PHRASE, MAX_TELEGRAM_LEN, _fit_escaped
from admission_bot.edit.editor import _is_paused
from admission_bot.publish.telegram import ButtonRow, Telegram
from admission_bot.publish.unsaved import unsaved_dates
from admission_bot.storage import Storage
from admission_bot.text import strip_nul

log = logging.getLogger(__name__)

_TAG_STRIP_RE = re.compile(r"<[^>]+>")
_BOT_TOKEN_RE = re.compile(r"bot\d+:[A-Za-z0-9_-]+")


def _safe_error(exc: Exception, settings: Settings) -> str:
    msg = f"{type(exc).__name__}: {exc}"
    for value in (settings.telegram_bot_token, settings.supabase_service_key):
        if value and (secret := value.get_secret_value().strip()):
            msg = msg.replace(secret, "<REDACTED>")
    msg = _BOT_TOKEN_RE.sub("bot<REDACTED>", msg)
    return strip_nul(msg)[:500]


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _priority_order():
    return case({"urgent": 0, "normal": 1, "low": 2}, value=Post.priority_level, else_=3)


def _approval_buttons(post_id: int) -> ButtonRow:
    return [
        ("✅ Approve", f"ap:{post_id}"),
        ("✏️ Edit", f"ed:{post_id}"),
        ("❌ Reject", f"rj:{post_id}"),
    ]


# The same words are in dashboard/lib/format.ts (REASON_LABELS).
REASON_LABELS = {
    "unknown_institution": "প্রতিষ্ঠান চেনা যায়নি",
    "institution_mismatch": "নোটিশ অন্য প্রতিষ্ঠানের",
    "session_not_active": "অন্য শিক্ষাবর্ষের নোটিশ",
    "cycle_unknown": "এই শিক্ষাবর্ষের তথ্য এখনো নেই",
    "mixed_letters": "বাংলার ভেতরে অন্য অক্ষর",
    "stale_date": "তারিখ অনেক পুরোনো",
    "date_too_far": "তারিখ অনেক দূরের",
    "baseline": "পুরোনো নোটিশ",
    "link_unverified": "লিংক অফিসিয়াল সাইটের না",
    "link_conflict": "আগের লিংকের সাথে মেলে না",
    "unverified_site": "সাইটের নিরাপত্তা সনদ যাচাই হয়নি",
    "scanned_pdf": "স্ক্যান করা কাগজ, তারিখ মিলিয়ে দেখুন",
    "unconfirmed_t2": "শুধু পত্রিকার খবর, অফিসিয়াল সাইটে মেলেনি",
    "evidence_not_in_document": "AI যে লাইন দেখিয়েছে সেটা নোটিশে নেই",
    "date_not_in_evidence": "তারিখটা নোটিশের লেখার সাথে মেলেনি",
    "year_not_in_document": "নোটিশে সাল লেখা নেই",
    "low_confidence": "AI নিশ্চিত না",
    "admin_approved_conflict": "আপনার অনুমোদিত তারিখের সাথে মেলে না",
    "date_conflict": "আগের তারিখের সাথে মেলে না",
    "t2_date_conflict": "পত্রিকার তারিখ আগের তারিখের সাথে মেলে না",
    "older_notice_conflict": "পুরোনো নোটিশে অন্য তারিখ",
    "recency_unknown": "কোন নোটিশটা নতুন, বোঝা যায়নি",
    "date_change_review": "তারিখ বদল, দেখে নিন",
    "summary_unsafe": "লেখায় সন্দেহজনক লিংক বা নম্বর",
    "profile_change_pending": "ফি বা যোগ্যতার বদল অপেক্ষায়",
    "no_facts": "কোনো তারিখ পাওয়া যায়নি",
    "paused": "বট থামানো ছিল",
    "needs_review": "দেখে নিন",
    "admin_requested": "আপনি বানাতে বলেছেন",
    "audience_unknown": "কাদের জন্য নোটিশ, AI বলেনি",
}


def _reason_text(reason: str) -> str:
    return ", ".join(REASON_LABELS.get(code, code) for code in reason.split(", "))


def _format_admin_approval(post: Post) -> str:
    header = f"🕵️ <b>অনুমোদন প্রয়োজন</b> (#{post.id})"
    if post.reason:
        header += f"\nকারণ: {_fit_escaped(_reason_text(post.reason), 600)}"
    suffix = f"\n\n{header}"
    if len(post.text) + len(suffix) <= MAX_TELEGRAM_LEN:
        return f"{post.text}{suffix}"
    # Fallback when post.text + suffix exceeds 4096: strip HTML tags from preview so tags are never split.
    plain_preview = _TAG_STRIP_RE.sub("", post.text)
    budget = max(0, MAX_TELEGRAM_LEN - len(suffix))
    return f"{_fit_escaped(plain_preview, budget)}{suffix}"


def _is_chat_unavailable(exc: Exception) -> bool:
    if isinstance(exc, Forbidden):
        return True
    if isinstance(exc, BadRequest) and "chat not found" in str(exc).lower():
        return True
    return isinstance(exc, RuntimeError) and "not configured" in str(exc).lower()


def _is_stale(post: Post, today: date, settings: Settings) -> bool:
    """Posts that say "today" or "tomorrow" are wrong on any later day."""
    if LAST_DAY_PHRASE in post.text:  # an approval resets scheduled_for, so go by when it was written
        return _to_utc(post.created_at).astimezone(settings.tz).date() < today
    if post.kind not in ("reminder", "extra"):
        return False
    return _to_utc(post.scheduled_for).astimezone(settings.tz).date() < today


RESULT_TYPES = ("result", "merit_list", "waiting_list")


def _event(session: Session, post: Post) -> TimelineEvent | None:
    return session.get(TimelineEvent, post.timeline_event_id) if post.timeline_event_id else None


def _is_result(session: Session, post: Post) -> bool:
    ev = _event(session, post)
    return ev is not None and ev.event_type in RESULT_TYPES


# The PDF goes out only when everything in the notice is of these kinds: other files may list people.
FILE_TYPES = {"application_start", "application_deadline", "registration", "admit_card", "exam"}
_PEOPLE_LIST_RE = re.compile(
    r"(?i)তালিকা|মেধা|ফলাফল|ফল প্রকাশ|আসন|উত্তীর্ণ|নির্বাচিত|"
    r"\b(?:lists?|results?|merit|seat|selected|eligible|candidates?|waiting|shortlisted)\b"
)


_LONG_NUMBER_RE = re.compile(r"(?<!\d)\d{4,}(?!\d)")
MAX_LONG_NUMBERS = 20  # a circular has a few years, fees and phone numbers; a list has one per person


def _official_file(session: Session, post: Post) -> Document | None:
    """The official notice's PDF, when it may go under the post: never one that could name people."""
    doc = session.get(Document, post.document_id) if post.document_id else None
    if post.kind not in ("new_notice", "date_change") or doc is None or doc.tier != 1 or not doc.storage_path:
        return None
    linked = select(EventDocument.timeline_event_id).where(EventDocument.document_id == doc.id)
    types = set(
        session.scalars(
            select(TimelineEvent.event_type).where(
                or_(
                    TimelineEvent.id == post.timeline_event_id,
                    TimelineEvent.document_id == doc.id,
                    TimelineEvent.id.in_(linked),
                )
            )
        )
    )
    # What the AI read, too: a fact that was skipped or still waits for approval has no event.
    read = [
        fact.get("event_type")
        for raw in session.scalars(select(Extraction.raw).where(Extraction.document_id == doc.id))
        for fact in (raw or {}).get("facts") or []
    ]
    if not read or not types.union(read) <= FILE_TYPES or _PEOPLE_LIST_RE.search(doc.title):
        return None
    return doc


def _may_list_people(data: bytes, scan_text: str | None) -> bool:
    """True for a PDF with roll or phone numbers in bulk, or with pages nobody has read.

    `scan_text` is what the AI read from a scan (it gets the whole file); None for a PDF with text,
    of which only the first pages are read.
    """
    pages = [(page.extract_text() or "").strip() for page in PdfReader(BytesIO(data)).pages]
    if scan_text is None and (len(pages) > PDF_PAGES or not all(pages)):
        return True
    text = " ".join([scan_text or "", *pages])
    return not text.strip() or len(set(_LONG_NUMBER_RE.findall(text))) > MAX_LONG_NUMBERS


def _send_file(
    session: Session, tg: Telegram, storage: Storage, settings: Settings, post_id: int
) -> str | None:
    """Send the notice's PDF under its post, once. The post is already out, so a failure is only logged."""
    try:
        post = session.get(Post, post_id)
        doc = _official_file(session, post)
        if doc is None:
            return None
        title, path, reply_to = doc.title, doc.storage_path, post.telegram_message_id
        extraction = session.scalar(
            select(Extraction).where(Extraction.document_id == doc.id).order_by(Extraction.id.desc())
        )
        scan_text = (extraction.raw.get("transcript") or "") if extraction.scanned else None
        session.commit()  # no open transaction while the file travels
        data = storage.get(path)
        if not data.startswith(b"%PDF"):
            raise ValueError("the stored file is not a PDF")
        if _may_list_people(data, scan_text):
            log.info("file for post %s kept back: it may list people", post_id)
            return "files_kept_back"
        title = re.sub(r"\s+", " ", re.sub(r'[\\:*?"<>|]', "", title.replace("/", "-"))).strip(" .›")
        name = title[:60].strip() or "notice"
        tg.send_channel_file(data, f"{name}.pdf", "📎 মূল বিজ্ঞপ্তি (PDF)", reply_to)
    except Exception as e:  # noqa: BLE001 - never sent again: it may have been delivered
        session.rollback()
        log.warning("file for post %s not sent: %s", post_id, _safe_error(e, settings))
        return "files_failed"
    return "files_sent"


def _tell_unsaved_dates(session: Session, settings: Settings, post_id: int, now_utc: datetime) -> None:
    """Queue one admin alert per notice whose dates went out but were not stored. Never stops the run."""
    try:
        post = session.get(Post, post_id)
        text = unsaved_dates(session, post, now_utc.astimezone(settings.tz).date())
        # Not `document_id`: the dashboard links a left-out notice to the newest post that has it.
        reason = f"dates_not_saved:{post.document_id}"
        if text is None or session.scalar(select(Post.id).where(Post.reason == reason).limit(1)):
            return
        session.add(
            Post(
                kind="alert", text=text, status="scheduled", priority_level="normal", reason=reason,
                scheduled_for=now_utc, decided_by="auto",
            )
        )  # fmt: skip
        session.commit()
    except Exception as e:  # noqa: BLE001 - only a hint for the admin; the post itself is out
        session.rollback()
        log.warning("could not check the dates of post %s: %s", post_id, _safe_error(e, settings))


def _is_last_day(session: Session, post: Post, today: date) -> bool:
    if LAST_DAY_PHRASE in post.text:
        return True
    ev = _event(session, post)
    return ev is not None and ev.event_type == "application_deadline" and (ev.end_date or ev.date) == today


def _counts_for_the_day(session: Session, post: Post, today: date) -> bool:
    """The day's limit is for routine news: calendar posts and anything urgent always go."""
    if post.kind in ("reminder", "digest", "date_change", "correction") or post.priority_level == "urgent":
        return False
    return not _is_result(session, post) and not _is_last_day(session, post, today)


def day_left(session: Session, settings: Settings, now_utc: datetime) -> int:
    """How many more routine posts fit into the channel today."""
    local = now_utc.astimezone(settings.tz)
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
    posted = session.scalars(
        select(Post).where(
            Post.status == "posted",
            Post.kind != "alert",
            Post.telegram_message_id.is_not(None),
            Post.posted_at >= midnight,
        )
    ).all()
    used = sum(_counts_for_the_day(session, p, local.date()) for p in posted)
    return max(0, settings.posts_per_day - used)


def publish(
    session: Session,
    tg: Telegram,
    settings: Settings,
    now: datetime,
    dry_run: bool = False,
    storage: Storage | None = None,
) -> dict[str, Any]:
    """Send due channel posts (capped by posts_per_hour), admin alerts, and new pending approvals."""
    stats: dict[str, Any] = {
        "channel_sent": 0,
        "alerts_sent": 0,
        "pending_notified": 0,
        "failed": 0,
        "skipped_rate_limit": 0,
    }
    now_utc = _to_utc(now)
    today = now_utc.astimezone(settings.tz).date()
    window_start = now_utc - timedelta(hours=1)

    # 0. Recover posts left in 'sending' by an earlier crash (at-most-once delivery: never resend).
    if not dry_run:
        stuck = session.scalars(select(Post).where(Post.status == "sending").order_by(Post.id.asc())).all()
        for post in stuck:
            post.status = "failed"
            post.error = "interrupted during send (may have been delivered)"
            stats["failed"] += 1
        if stuck:
            session.commit()

    # 1. Due scheduled channel posts (non-null scheduled_for <= now, hourly rate cap).
    posted_last_hour = (
        session.scalar(
            select(func.count(Post.id)).where(
                Post.status == "posted",
                Post.kind != "alert",
                Post.telegram_message_id.is_not(None),
                Post.posted_at.is_not(None),
                Post.posted_at >= window_start,
            )
        )
        or 0
    )
    remaining_cap = max(0, settings.posts_per_hour - posted_last_hour)

    due_channel_ids = session.scalars(
        select(Post.id)
        .where(
            Post.status == "scheduled",
            Post.kind != "alert",
            Post.scheduled_for.is_not(None),
            Post.scheduled_for <= now_utc,
        )
        .order_by(_priority_order(), Post.scheduled_for.asc(), Post.id.asc())
    ).all()

    if _is_paused(session):  # spec: Publisher respects pause; alerts and approval requests still go out
        stats["paused"] = True
        due_channel_ids = []

    # Drop/expire stale reminders before applying the hourly cap so they don't consume slots.
    live_due_ids: list[int] = []
    for post_id in due_channel_ids:
        post = session.get(Post, post_id)
        if post is None:
            continue
        if _is_stale(post, today, settings):
            if not dry_run:
                post.status = "expired"
                post.error = "not sent in time: the text was about an earlier day"
                if post.kind == "extra":  # never sent, so the text can be used again
                    session.execute(
                        update(ExtraPost).where(ExtraPost.used_at == post.scheduled_for).values(used_at=None)
                    )
                session.commit()
                stats["expired"] = stats.get("expired", 0) + 1
            continue
        live_due_ids.append(post_id)

    local = now_utc.astimezone(settings.tz)
    if local.hour >= QUIET_FROM or local.hour < QUIET_UNTIL:
        due = [(i, session.get(Post, i)) for i in live_due_ids]
        awake = [i for i, p in due if _is_result(session, p) or _is_last_day(session, p, today)]
        if len(awake) < len(live_due_ids):
            stats["waiting_for_morning"] = len(live_due_ids) - len(awake)
        live_due_ids = awake

    room = day_left(session, settings, now_utc)
    to_send_ids = []
    for post_id in live_due_ids:
        post = session.get(Post, post_id)
        if len(to_send_ids) >= remaining_cap:
            break
        if _counts_for_the_day(session, post, today):
            if room == 0:
                continue
            room -= 1
        to_send_ids.append(post_id)
    stats["skipped_rate_limit"] = len(live_due_ids) - len(to_send_ids)

    sent_ids: list[int] = []
    for post_id in to_send_ids:
        post = session.get(Post, post_id)
        if post is None:
            continue
        if dry_run:
            print(f"[DRY-RUN channel] post#{post.id} ({post.kind}, {post.priority_level}):\n{post.text}\n")
            continue
        post.status = "sending"
        session.commit()
        try:
            msg_id = tg.send_channel(post.text)
        except Exception as e:  # noqa: BLE001 - classify chat-level, permanent, or transient
            err = _safe_error(e, settings)
            if _is_chat_unavailable(e):
                log.error("channel unavailable for post %s: %s", post.id, err)
                post.status = "scheduled"
                post.error = err
                session.commit()
                stats["channel_unavailable"] = stats.get("channel_unavailable", 0) + 1
                break
            if isinstance(e, TimedOut):  # Telegram may have delivered it: never resend (at-most-once)
                log.error("send timed out for post %s; may have been delivered", post.id)
                post.status = "failed"
                post.error = f"timed out, may have been delivered: {err}"
                session.commit()
                stats["failed"] += 1
                break
            if isinstance(e, BadRequest):  # permanent: Telegram rejected this message
                log.error("channel rejected post %s: %s", post.id, err)
                post.status = "failed"
                post.error = err
                session.commit()
                stats["failed"] += 1
                continue
            log.warning("channel send failed for post %s, will retry: %s", post.id, err)
            post.status = "scheduled"
            post.error = err
            session.commit()
            stats["retry_later"] = stats.get("retry_later", 0) + 1
            break  # the channel is unreachable now; don't hammer it with the rest
        post.status = "posted"
        post.telegram_message_id = msg_id
        post.posted_at = now_utc
        post.error = None
        session.commit()
        stats["channel_sent"] += 1
        sent_ids.append(post_id)

    for post_id in sent_ids:
        _tell_unsaved_dates(session, settings, post_id, now_utc)

    # 2. Due admin alerts (kind="alert").
    alert_ids = session.scalars(
        select(Post.id)
        .where(
            Post.kind == "alert",
            Post.status == "scheduled",
            or_(Post.scheduled_for.is_(None), Post.scheduled_for <= now_utc),
        )
        .order_by(Post.id.asc())
    ).all()

    for post_id in alert_ids:
        post = session.get(Post, post_id)
        if post is None:
            continue
        if dry_run:
            print(f"[DRY-RUN alert] post#{post.id}:\n{post.text}\n")
            continue
        try:
            msg_id = tg.send_admin(post.text)
        except Exception as e:  # noqa: BLE001 - mark failed and continue
            err = _safe_error(e, settings)
            log.error("failed to send alert post %s: %s", post.id, err)
            post.status = "failed"
            post.error = err
            session.commit()
            stats["failed"] += 1
            continue
        post.status = "posted"
        post.admin_message_id = msg_id
        post.posted_at = now_utc
        post.error = None
        session.commit()
        stats["alerts_sent"] += 1

    # 3. New pending_approval posts not yet sent to admin.
    pending_ids = session.scalars(
        select(Post.id)
        .where(
            Post.status == "pending_approval",
            Post.admin_message_id.is_(None),
        )
        .order_by(_priority_order(), Post.id.asc())
    ).all()

    for post_id in pending_ids:
        post = session.get(Post, post_id)
        if post is None:
            continue
        body = _format_admin_approval(post)
        buttons = _approval_buttons(post.id)
        if dry_run:
            print(f"[DRY-RUN admin-approval] post#{post.id} ({post.reason or ''}):\n{body}\n")
            continue
        try:
            msg_id = tg.send_admin(body, buttons=buttons)
        except Exception as e:  # noqa: BLE001 - keep pending_approval so admin still gets notified later
            err = _safe_error(e, settings)
            log.error("failed to notify admin for pending post %s: %s", post.id, err)
            post.error = err
            session.commit()
            stats["failed"] += 1
            continue
        post.admin_message_id = msg_id
        post.error = None
        session.commit()
        stats["pending_notified"] += 1

    # Last, so a slow file never holds up a post, an alert or an approval request.
    for post_id in sent_ids if storage is not None else []:
        if outcome := _send_file(session, tg, storage, settings, post_id):
            stats[outcome] = stats.get(outcome, 0) + 1

    return stats

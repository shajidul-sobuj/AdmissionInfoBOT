"""Publisher worker: sends due channel posts (hourly capped), admin alerts, and approval requests."""

import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session
from telegram.error import BadRequest

from admission_bot.config import Settings
from admission_bot.db.models import Post
from admission_bot.edit.compose import MAX_TELEGRAM_LEN, _fit_escaped
from admission_bot.edit.editor import _is_paused
from admission_bot.publish.telegram import ButtonRow, Telegram
from admission_bot.text import strip_nul

log = logging.getLogger(__name__)

_TAG_STRIP_RE = re.compile(r"<[^>]+>")
_BOT_TOKEN_RE = re.compile(r"bot\d+:[A-Za-z0-9_-]+")


def _safe_error(exc: Exception, settings: Settings) -> str:
    msg = f"{type(exc).__name__}: {exc}"
    if settings.telegram_bot_token:
        secret = settings.telegram_bot_token.get_secret_value()
        if secret:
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


def _format_admin_approval(post: Post) -> str:
    header = f"🕵️ <b>অনুমোদন প্রয়োজন</b> (#{post.id})"
    if post.reason:
        header += f"\nকারণ: <code>{_fit_escaped(post.reason, 400)}</code>"
    suffix = f"\n\n{header}"
    if len(post.text) + len(suffix) <= MAX_TELEGRAM_LEN:
        return f"{post.text}{suffix}"
    # Fallback when post.text + suffix exceeds 4096: strip HTML tags from preview so tags are never split.
    plain_preview = _TAG_STRIP_RE.sub("", post.text)
    budget = max(0, MAX_TELEGRAM_LEN - len(suffix))
    return f"{_fit_escaped(plain_preview, budget)}{suffix}"


def publish(
    session: Session,
    tg: Telegram,
    settings: Settings,
    now: datetime,
    dry_run: bool = False,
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
    window_start = now_utc - timedelta(hours=1)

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
    to_send_ids = due_channel_ids[:remaining_cap]
    stats["skipped_rate_limit"] = max(0, len(due_channel_ids) - len(to_send_ids))

    for post_id in to_send_ids:
        post = session.get(Post, post_id)
        if post is None:
            continue
        if dry_run:
            print(f"[DRY-RUN channel] post#{post.id} ({post.kind}, {post.priority_level}):\n{post.text}\n")
            continue
        try:
            msg_id = tg.send_channel(post.text)
        except BadRequest as e:  # permanent: Telegram rejected this message (bad HTML, too long, ...)
            err = _safe_error(e, settings)
            log.error("channel rejected post %s: %s", post.id, err)
            post.status = "failed"
            post.error = err
            session.commit()
            stats["failed"] += 1
            continue
        except Exception as e:  # noqa: BLE001 - transient (network, rate limit, config): retry next run
            err = _safe_error(e, settings)
            log.warning("channel send failed for post %s, will retry: %s", post.id, err)
            post.error = err  # stays "scheduled", so it is not lost
            session.commit()
            stats["retry_later"] = stats.get("retry_later", 0) + 1
            break  # the channel is unreachable now; don't hammer it with the rest
        post.status = "posted"
        post.telegram_message_id = msg_id
        post.posted_at = now_utc
        post.error = None
        session.commit()
        stats["channel_sent"] += 1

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

    return stats

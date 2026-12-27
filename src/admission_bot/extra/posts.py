"""Motivation, study tips and practice questions between the notices.

The texts are written in advance (posts.yaml) and go out only after the admin approves them. During the
admission season one goes out every third night; with no exam or deadline ahead, one every afternoon.
"""

from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import yaml
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from admission_bot.config import QUIET_FROM, Settings
from admission_bot.db.models import EXTRA_KINDS, AppSetting, ExtraPost, Post, TimelineEvent
from admission_bot.edit.compose import channel_footer
from admission_bot.edit.editor import _is_paused
from admission_bot.publish.publisher import day_left

DEFAULT_EXTRA = Path(__file__).with_name("posts.yaml")

SEASON_WINDOW = timedelta(days=30)
SEASON_GAP_DAYS = 3
SEASON_HOUR = 21
OFF_SEASON_HOUR = 17


def seed_extra(session: Session, path: Path = DEFAULT_EXTRA) -> int:
    """Add texts that are not in the database yet, as drafts. Never changes an existing one."""
    known = set(session.scalars(select(ExtraPost.key)))
    new = [r for r in yaml.safe_load(path.read_text(encoding="utf-8")) if r["key"] not in known]
    session.add_all(ExtraPost(**r) for r in new)
    session.commit()
    return len(new)


def _exam_or_deadline(session: Session, first: date, last: date, types: tuple[str, ...]) -> bool:
    end = func.coalesce(TimelineEvent.end_date, TimelineEvent.date)
    found = select(TimelineEvent.id).where(
        TimelineEvent.event_type.in_(types),
        TimelineEvent.verification.in_(("official", "admin_approved")),
        TimelineEvent.date <= last,
        end >= first,
    )
    return session.scalar(found.limit(1)) is not None


def _pick(session: Session, fits: tuple[str, ...], kinds: tuple[str, ...]) -> ExtraPost | None:
    """The oldest unused text of the kind that was used longest ago."""
    last_used = dict(
        session.execute(select(ExtraPost.kind, func.max(ExtraPost.used_at)).group_by(ExtraPost.kind)).all()
    )
    for kind in sorted(kinds, key=lambda k: last_used.get(k).timestamp() if last_used.get(k) else 0):
        row = session.scalar(
            select(ExtraPost)
            .where(
                ExtraPost.status == "approved",
                ExtraPost.used_at.is_(None),
                ExtraPost.kind == kind,
                ExtraPost.fits.in_(fits),
            )
            .order_by(ExtraPost.id)
            .limit(1)
        )
        if row is not None:
            return row
    return None


def create_extra(session: Session, settings: Settings, now_utc: datetime) -> int:
    """Schedule today's text when one is due. Returns how many were created (0 or 1)."""
    switch = session.get(AppSetting, "extra_posts")
    if _is_paused(session) or (switch is not None and switch.value is False):
        return 0
    now = now_utc.astimezone(settings.tz)
    today = now.date()
    season = _exam_or_deadline(session, today, today + SEASON_WINDOW, ("exam", "application_deadline"))
    if not (SEASON_HOUR if season else OFF_SEASON_HOUR) <= now.hour < QUIET_FROM:  # never sent at night
        return 0

    if day_left(session, settings, now_utc) == 0:
        return 0
    last = session.scalar(
        select(func.max(Post.scheduled_for)).where(Post.kind == "extra", Post.status != "expired")
    )
    if last is not None:
        last = last if last.tzinfo else last.replace(tzinfo=UTC)
        if (today - last.astimezone(settings.tz).date()).days < (SEASON_GAP_DAYS if season else 1):
            return 0

    row = None
    if season:
        midnight = datetime.combine(today, time.min, settings.tz).astimezone(UTC)
        urgent_today = select(Post.id).where(
            Post.kind.in_(("new_notice", "date_change", "correction")),
            Post.priority_level == "urgent",
            or_(Post.posted_at >= midnight, Post.scheduled_for >= midnight),
        )
        if session.scalar(urgent_today.limit(1)) is not None:
            return 0
        tomorrow = today + timedelta(days=1)
        if _exam_or_deadline(session, tomorrow, tomorrow, ("exam",)):
            row = _pick(session, ("exam_eve",), EXTRA_KINDS)
        row = row or _pick(session, ("season", "any"), ("motivation", "tip"))
    else:
        row = _pick(session, ("off_season", "any"), EXTRA_KINDS)
    if row is None:
        return 0

    footer = channel_footer(settings.channel_name, settings.channel_link)
    session.add(
        Post(
            kind="extra",
            text=f"{row.text}\n\n{footer}" if footer else row.text,
            status="scheduled",
            priority_level="low",
            scheduled_for=now_utc,
            decided_by="auto",
        )
    )
    row.used_at = now_utc
    return 1

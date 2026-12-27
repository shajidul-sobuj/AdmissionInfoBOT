"""Reminder worker: 24h event reminders, daily digest, urgent approval re-alerts, and expiry."""

import html
import re
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from admission_bot.config import Settings
from admission_bot.db.models import (
    AdmissionCycle,
    AppSetting,
    Change,
    Document,
    Extraction,
    Institution,
    Post,
    TimelineEvent,
    Unit,
)
from admission_bot.edit.compose import PostLinks, _fit_escaped, channel_footer, render_digest, render_reminder
from admission_bot.edit.editor import _trusted_url
from admission_bot.extra.posts import create_extra
from admission_bot.registry.loader import OTHER_SLUG
from admission_bot.text import to_bn_digits

REMINDER_EVENT_TYPES = ("application_deadline", "exam", "admit_card", "result")
VERIFIED_STATES = ("official", "admin_approved")
_TAG_STRIP_RE = re.compile(r"<[^>]+>")


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _cycle_links(cycle: AdmissionCycle, inst: Institution) -> PostLinks:
    """Cycle URLs can come from auto-applied extractions, so keep only official/portal hosts."""
    return PostLinks(
        apply=_trusted_url(cycle.apply_url, inst),
        admit=_trusted_url(cycle.admit_url, inst),
        result=_trusted_url(cycle.result_url, inst),
    )


def _unit_code(session: Session, ev: TimelineEvent) -> str:
    unit = session.get(Unit, ev.unit_id) if ev.unit_id else None
    return unit.code if unit is not None else ""


def _create_reminders(session: Session, now_utc: datetime, today: date, footer: str = "") -> int:
    tomorrow = today + timedelta(days=1)
    events = session.scalars(
        select(TimelineEvent)
        .where(
            TimelineEvent.verification.in_(VERIFIED_STATES),
            TimelineEvent.event_type.in_(REMINDER_EVENT_TYPES),
            TimelineEvent.date.is_not(None),
            TimelineEvent.date >= today,
            TimelineEvent.date <= tomorrow,
        )
        .order_by(TimelineEvent.date.asc(), TimelineEvent.id.asc())
    ).all()

    created = 0
    for ev in events:
        assert ev.date is not None
        key = f"reminded:{ev.id}:{ev.date.isoformat()}"
        if session.get(AppSetting, key) is not None:
            continue
        has_pending_change = (
            session.scalar(
                select(Change.id).where(
                    Change.entity == "timeline_event",
                    Change.entity_id == ev.id,
                    Change.field.in_(("date", "end_date")),
                    Change.status == "pending",
                )
            )
            is not None
        )
        if has_pending_change:
            continue
        cycle = session.get(AdmissionCycle, ev.cycle_id)
        if cycle is None:
            continue
        inst = session.get(Institution, cycle.institution_id)
        if inst is None:
            continue
        prio = "urgent" if ev.event_type in ("result", "admit_card", "application_deadline") else "normal"
        session.add(
            Post(
                kind="reminder",
                text=render_reminder(
                    ev,
                    inst,
                    today=today,
                    links=_cycle_links(cycle, inst),
                    unit=_unit_code(session, ev),
                    footer=footer,
                ),
                status="scheduled",
                priority_level=prio,
                document_id=ev.document_id,
                timeline_event_id=ev.id,
                scheduled_for=now_utc,
                decided_by="auto",
            )
        )
        session.add(AppSetting(key=key, value=now_utc.isoformat()))
        created += 1
    return created


def _digest_item(session: Session, post: Post) -> tuple[Institution, str]:
    inst: Institution | None = None
    summary: str | None = None

    if post.document_id is not None:
        doc = session.get(Document, post.document_id)
        if doc is not None:
            if doc.institution_id is not None:
                inst = session.get(Institution, doc.institution_id)
            ex = session.scalar(
                select(Extraction).where(Extraction.document_id == doc.id).order_by(Extraction.id.desc())
            )
            if ex is not None and isinstance(ex.raw, dict) and isinstance(ex.raw.get("title_bn"), str):
                summary = ex.raw["title_bn"].strip() or None
            if not summary and doc.title:
                summary = doc.title.strip()

    if inst is None and post.timeline_event_id is not None:
        ev = session.get(TimelineEvent, post.timeline_event_id)
        if ev is not None:
            cycle = session.get(AdmissionCycle, ev.cycle_id)
            if cycle is not None:
                inst = session.get(Institution, cycle.institution_id)

    if inst is None:
        inst = session.scalar(select(Institution).where(Institution.slug == OTHER_SLUG))
    if inst is None:
        inst = Institution(slug=OTHER_SLUG, name_bn="ভর্তি সংবাদ", name_en="Admission News", category="other")

    if not summary:
        summary = html.unescape(_TAG_STRIP_RE.sub("", post.text)).strip()
    return inst, summary


def _create_digest(
    session: Session, settings: Settings, now_utc: datetime, now_local: datetime
) -> tuple[int, int]:
    if now_local.hour < settings.digest_hour:
        return 0, 0
    today = now_local.date()
    digest_key = f"digest:{today.isoformat()}"
    if session.get(AppSetting, digest_key) is not None:
        return 0, 0

    low_posts = session.scalars(
        select(Post)
        .where(
            Post.status == "scheduled",
            Post.priority_level == "low",
            Post.scheduled_for.is_(None),
            Post.kind.notin_(("alert", "digest")),
        )
        .order_by(Post.id.asc())
    ).all()
    if not low_posts:
        return 0, 0

    items = [_digest_item(session, p) for p in low_posts]
    session.add(
        Post(
            kind="digest",
            text=render_digest(
                items, today, footer=channel_footer(settings.channel_name, settings.channel_link)
            ),
            status="scheduled",
            priority_level="low",
            scheduled_for=now_utc,
            decided_by="auto",
        )
    )
    for p in low_posts:
        p.status = "posted"
        p.decided_by = "digest"
        p.posted_at = now_utc
    session.add(AppSetting(key=digest_key, value=now_utc.isoformat()))
    return 1, len(low_posts)


def _parse_iso_date(val: Any) -> date | None:
    if isinstance(val, date) and not isinstance(val, datetime):
        return val
    if isinstance(val, str):
        try:
            return date.fromisoformat(val)
        except ValueError:
            return None
    return None


def _post_event_end_date(session: Session, post: Post) -> date | None:
    if post.timeline_event_id is not None:
        ev = session.get(TimelineEvent, post.timeline_event_id)
        if ev is not None:
            return ev.end_date or ev.date
    if post.document_id is not None:
        ex = session.scalar(
            select(Extraction)
            .where(Extraction.document_id == post.document_id)
            .order_by(Extraction.id.desc())
        )
        if ex is not None and isinstance(ex.raw, dict):
            facts = ex.raw.get("facts")
            if isinstance(facts, list):
                dates: list[date] = []
                for f in facts:
                    if not isinstance(f, dict):
                        continue
                    d = _parse_iso_date(f.get("end_date")) or _parse_iso_date(f.get("date"))
                    if d is not None:
                        dates.append(d)
                if dates:
                    return max(dates)
    return None


def _expire_pending(session: Session, settings: Settings, now_utc: datetime, today: date) -> int:
    max_age = timedelta(days=settings.approval_expire_days)
    pending = session.scalars(
        select(Post).where(Post.status == "pending_approval").order_by(Post.id.asc())
    ).all()

    expired = 0
    for post in pending:
        too_old = post.created_at is not None and (now_utc - _to_utc(post.created_at)) >= max_age
        ev_end = _post_event_end_date(session, post)
        date_passed = ev_end is not None and ev_end < today
        if too_old or date_passed:
            post.status = "expired"
            expired += 1
    return expired


def _realert_urgent_pending(session: Session, settings: Settings, now_utc: datetime) -> int:
    threshold = timedelta(hours=settings.approval_realert_hours)
    pending_urgent = session.scalars(
        select(Post)
        .where(Post.status == "pending_approval", Post.priority_level == "urgent")
        .order_by(Post.id.asc())
    ).all()

    realerts = 0
    for post in pending_urgent:
        if post.created_at is None or (now_utc - _to_utc(post.created_at)) < threshold:
            continue
        key = f"realerted:{post.id}"
        if session.get(AppSetting, key) is not None:
            continue
        reason_part = f"\nকারণ: <code>{_fit_escaped(post.reason, 400)}</code>" if post.reason else ""
        alert_text = (
            f"⏰ <b>জরুরি অনুমোদন অপেক্ষমাণ</b> (#{post.id})\n"
            f"{to_bn_digits(settings.approval_realert_hours)} ঘণ্টার বেশি সময় ধরে অনুমোদনের অপেক্ষায় আছে।"
            f"{reason_part}"
        )
        session.add(
            Post(
                kind="alert",
                text=alert_text,
                status="scheduled",
                priority_level="urgent",
                reason="approval_realert",
                document_id=post.document_id,
                timeline_event_id=post.timeline_event_id,
                scheduled_for=now_utc,
                decided_by="auto",
            )
        )
        session.add(AppSetting(key=key, value=now_utc.isoformat()))
        realerts += 1
    return realerts


def remind(session: Session, settings: Settings, now: datetime, dry_run: bool = False) -> dict[str, Any]:
    """Create reminders, the daily digest and extra posts; expire stale approvals, re-alert urgent ones."""
    now_utc = _to_utc(now)
    now_local = now_utc.astimezone(settings.tz)
    today = now_local.date()

    reminders_created = _create_reminders(
        session, now_utc, today, footer=channel_footer(settings.channel_name, settings.channel_link)
    )
    digest_created, digest_items = _create_digest(session, settings, now_utc, now_local)
    expired = _expire_pending(session, settings, now_utc, today)
    realerts_created = _realert_urgent_pending(session, settings, now_utc)
    session.commit()
    # A test run sends nothing, so it must not use a text up.
    extra_created = 0 if dry_run else create_extra(session, settings, now_utc)
    session.commit()

    return {
        "reminders_created": reminders_created,
        "digest_created": digest_created,
        "digest_items": digest_items,
        "extra_created": extra_created,
        "realerts_created": realerts_created,
        "expired": expired,
    }

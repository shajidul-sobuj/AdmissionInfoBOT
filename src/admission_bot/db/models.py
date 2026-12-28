"""Database schema (spec §9). Portable between PostgreSQL (Supabase) and SQLite (tests, local)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    event,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

_Date = date  # alias: TimelineEvent has a column named "date" that shadows the type in its class body

JsonType = JSON().with_variant(JSONB(), "postgresql")
# BIGINT identity on Postgres, INTEGER on SQLite (needed for autoincrement there).
IdType = BigInteger().with_variant(Integer(), "sqlite")

# Sentinel stored in timeline_events.key_date when the event has no date.
NO_DATE = date(1900, 1, 1)

INSTITUTION_CATEGORIES = (
    "public", "gst", "engineering", "agri", "medical", "nu", "private", "college", "degree", "other",
)  # fmt: skip
SOURCE_KINDS = ("html", "rss", "page_watch")
EVENT_TYPES = (
    "application_start",
    "application_deadline",
    "registration",
    "admit_card",
    "exam",
    "seat_plan",
    "result",
    "merit_list",
    "waiting_list",
    "other",
)
POST_KINDS = ("new_notice", "date_change", "correction", "reminder", "digest", "manual", "alert", "extra")
EXTRA_KINDS = ("motivation", "tip", "question")
EXTRA_FITS = ("season", "off_season", "any", "exam_eve")
EXTRA_STATUSES = ("draft", "approved", "off")
POST_STATUSES = ("pending_approval", "scheduled", "sending", "posted", "rejected", "failed", "expired")
POST_PRIORITIES = ("urgent", "normal", "low")
DOC_STATUSES = ("new", "fetched", "analyzed", "irrelevant", "needs_review", "error")
VERIFICATION = ("unverified", "official", "admin_approved")
CHANGE_STATUSES = ("pending", "applied", "rejected")
RUN_STATUSES = ("running", "success", "partial", "failed", "skipped")
HEALTH_STATUSES = ("ok", "degraded", "down", "unknown")


def _in(col: str, values: tuple[str, ...]) -> str:
    return f"{col} IN ({', '.join(repr(v) for v in values)})"


def _now() -> Any:
    return func.now()


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=_now(), onupdate=_now()
    )


class Institution(TimestampMixin, Base):
    __tablename__ = "institutions"
    __table_args__ = (
        CheckConstraint(_in("category", INSTITUTION_CATEGORIES), name="ck_institution_category"),
    )

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    name_bn: Mapped[str] = mapped_column(Text)
    name_en: Mapped[str] = mapped_column(Text)
    short: Mapped[str | None] = mapped_column(String(32))
    category: Mapped[str] = mapped_column(String(16))
    aliases: Mapped[list[str]] = mapped_column(JsonType, default=list)
    # Extra hosts (e.g. admission portals) whose pages may confirm this institution's facts.
    confirm_hosts: Mapped[list[str]] = mapped_column(JsonType, default=list)
    popularity_tier: Mapped[int] = mapped_column(SmallInteger, default=2)  # 1 = most followed
    official_url: Mapped[str | None] = mapped_column(Text)
    logo_url: Mapped[str | None] = mapped_column(Text)
    accent: Mapped[str | None] = mapped_column(String(16))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class AdmissionCycle(TimestampMixin, Base):
    __tablename__ = "admission_cycles"
    __table_args__ = (UniqueConstraint("institution_id", "session", name="uq_cycle_institution_session"),)

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    institution_id: Mapped[int] = mapped_column(ForeignKey("institutions.id", ondelete="CASCADE"), index=True)
    session: Mapped[str] = mapped_column(String(16))  # e.g. "2026-27"
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    apply_url: Mapped[str | None] = mapped_column(Text)
    admit_url: Mapped[str | None] = mapped_column(Text)
    result_url: Mapped[str | None] = mapped_column(Text)
    application_fee_bn: Mapped[str | None] = mapped_column(Text)
    eligibility_bn: Mapped[str | None] = mapped_column(Text)
    eligibility_rules: Mapped[dict[str, Any] | None] = mapped_column(JsonType)
    exam_pattern_bn: Mapped[str | None] = mapped_column(Text)
    negative_marking_bn: Mapped[str | None] = mapped_column(Text)
    second_time_bn: Mapped[str | None] = mapped_column(Text)
    exam_centers_bn: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str | None] = mapped_column(String(32))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The official notice these facts were checked against; without it they stay out of the channel.
    facts_url: Mapped[str | None] = mapped_column(Text)

    institution: Mapped[Institution] = relationship()


class Unit(TimestampMixin, Base):
    __tablename__ = "units"
    __table_args__ = (UniqueConstraint("cycle_id", "code", name="uq_unit_cycle_code"),)

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    cycle_id: Mapped[int] = mapped_column(ForeignKey("admission_cycles.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(32))
    name_bn: Mapped[str | None] = mapped_column(Text)


class Source(TimestampMixin, Base):
    __tablename__ = "sources"
    __table_args__ = (
        CheckConstraint(_in("kind", SOURCE_KINDS), name="ck_source_kind"),
        CheckConstraint("tier BETWEEN 1 AND 3", name="ck_source_tier"),
    )

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text, unique=True)
    kind: Mapped[str] = mapped_column(String(16))
    tier: Mapped[int] = mapped_column(SmallInteger)
    institution_id: Mapped[int | None] = mapped_column(ForeignKey("institutions.id", ondelete="SET NULL"))
    parser_config: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    baseline_done: Mapped[bool] = mapped_column(Boolean, default=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fail_count: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)

    institution: Mapped[Institution | None] = relationship()


class Document(TimestampMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(_in("status", DOC_STATUSES), name="ck_document_status"),
        Index("ix_documents_status", "status"),
    )

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), index=True)
    institution_id: Mapped[int | None] = mapped_column(ForeignKey("institutions.id", ondelete="SET NULL"))
    url: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    content_hash: Mapped[str] = mapped_column(String(64), unique=True)
    text: Mapped[str | None] = mapped_column(Text)
    storage_path: Mapped[str | None] = mapped_column(Text)
    tier: Mapped[int] = mapped_column(SmallInteger)
    status: Mapped[str] = mapped_column(String(16), default="new")
    baseline: Mapped[bool] = mapped_column(Boolean, default=False)
    # True once the document's information is published/approved; only then is the row publicly readable.
    public: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0)  # body-fetch attempts
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The admin asked for a post about this left-out notice: read it whatever its title says.
    requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    source: Mapped[Source] = relationship()


class Extraction(Base):
    __tablename__ = "extractions"

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(64))
    raw: Mapped[Any] = mapped_column(JsonType, default=dict)
    evidence_problems: Mapped[list[str]] = mapped_column(JsonType, default=list)
    validation_problems: Mapped[list[str]] = mapped_column(JsonType, default=list)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    publishable: Mapped[bool] = mapped_column(Boolean, default=False)
    scanned: Mapped[bool] = mapped_column(Boolean, default=False)
    confirmed_official: Mapped[bool] = mapped_column(Boolean, default=False)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_now())

    document: Mapped[Document] = relationship()


class TimelineEvent(TimestampMixin, Base):
    __tablename__ = "timeline_events"
    __table_args__ = (
        CheckConstraint(_in("event_type", EVENT_TYPES), name="ck_event_type"),
        CheckConstraint(_in("verification", VERIFICATION), name="ck_event_verification"),
        # unit_key (unit id, or 0 for "whole cycle") and key_date (NO_DATE when undated) are NOT NULL
        # mirrors of the nullable columns: NULLs are distinct in unique indexes on both databases.
        UniqueConstraint("cycle_id", "unit_key", "event_type", "key_date", name="uq_timeline_event_key"),
        Index("ix_timeline_events_date", "date"),
    )

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    cycle_id: Mapped[int] = mapped_column(ForeignKey("admission_cycles.id", ondelete="CASCADE"), index=True)
    unit_id: Mapped[int | None] = mapped_column(ForeignKey("units.id", ondelete="SET NULL"))
    unit_key: Mapped[int] = mapped_column(IdType, default=0)
    event_type: Mapped[str] = mapped_column(String(32))
    date: Mapped[_Date | None] = mapped_column(Date)
    end_date: Mapped[_Date | None] = mapped_column(Date)
    time_text: Mapped[str | None] = mapped_column(Text)
    display_bn: Mapped[str | None] = mapped_column(Text)
    key_date: Mapped[_Date] = mapped_column(Date, default=NO_DATE)
    verification: Mapped[str] = mapped_column(String(16), default="unverified")
    status: Mapped[str | None] = mapped_column(String(32))
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))


@event.listens_for(TimelineEvent, "before_insert")
@event.listens_for(TimelineEvent, "before_update")
def _sync_key_columns(_mapper, _connection, target: TimelineEvent) -> None:
    """Keep the NOT NULL dedup mirrors in step with the nullable columns."""
    target.unit_key = target.unit_id or 0
    target.key_date = target.date or NO_DATE


class EventDocument(Base):
    """Corroboration: further documents that mention an already-known timeline event."""

    __tablename__ = "event_documents"

    timeline_event_id: Mapped[int] = mapped_column(
        ForeignKey("timeline_events.id", ondelete="CASCADE"), primary_key=True
    )
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_now())


class Change(Base):
    __tablename__ = "changes"
    __table_args__ = (
        CheckConstraint(_in("status", CHANGE_STATUSES), name="ck_change_status"),
        Index("ix_changes_status", "status"),
    )

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    entity: Mapped[str] = mapped_column(String(32))  # 'timeline_event' | 'admission_cycle' | 'cycle'
    entity_id: Mapped[int | None] = mapped_column(IdType)
    cycle_id: Mapped[int] = mapped_column(ForeignKey("admission_cycles.id", ondelete="CASCADE"), index=True)
    field: Mapped[str] = mapped_column(String(64))
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    decided_by: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_now())


class Post(TimestampMixin, Base):
    __tablename__ = "posts"
    __table_args__ = (
        CheckConstraint(_in("kind", POST_KINDS), name="ck_post_kind"),
        CheckConstraint(_in("status", POST_STATUSES), name="ck_post_status"),
        CheckConstraint(_in("priority_level", POST_PRIORITIES), name="ck_post_priority"),
        Index("ix_posts_status_scheduled", "status", "scheduled_for"),
    )

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(16))
    text: Mapped[str] = mapped_column(Text)
    buttons: Mapped[list[list[str]] | None] = mapped_column(JsonType)  # unused: links are written in the text
    status: Mapped[str] = mapped_column(String(20))
    priority_level: Mapped[str] = mapped_column(String(8), default="normal")
    reason: Mapped[str | None] = mapped_column(Text)
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), index=True
    )
    timeline_event_id: Mapped[int | None] = mapped_column(
        ForeignKey("timeline_events.id", ondelete="SET NULL"), index=True
    )
    telegram_message_id: Mapped[int | None] = mapped_column(BigInteger)
    admin_message_id: Mapped[int | None] = mapped_column(BigInteger)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[str | None] = mapped_column(Text)  # "auto", "telegram", "dashboard:<email>"
    error: Mapped[str | None] = mapped_column(Text)


class WorkerRun(Base):
    __tablename__ = "worker_runs"
    __table_args__ = (CheckConstraint(_in("status", RUN_STATUSES), name="ck_run_status"),)

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    worker: Mapped[str] = mapped_column(String(32), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), default="running")
    stats: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict)
    errors: Mapped[list[str]] = mapped_column(JsonType, default=list)


class ServiceHealth(Base):
    """Latest check result per external service (written by the health agent, read by the dashboard)."""

    __tablename__ = "service_health"
    __table_args__ = (CheckConstraint(_in("status", HEALTH_STATUSES), name="ck_health_status"),)

    service: Mapped[str] = mapped_column(String(32), primary_key=True)
    status: Mapped[str] = mapped_column(String(16))
    detail: Mapped[str | None] = mapped_column(Text)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_now())


class Announcement(Base):
    """Notice or ad for the public web app (written in the dashboard, not used by the bot)."""

    __tablename__ = "announcements"
    __table_args__ = (
        CheckConstraint(_in("kind", ("notice", "ad")), name="ck_announcement_kind"),
        CheckConstraint(_in("place", ("popup", "heading")), name="ck_announcement_place"),
        CheckConstraint(_in("repeat", ("once", "daily")), name="ck_announcement_repeat"),
    )

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(8))
    place: Mapped[str] = mapped_column(String(8))
    title: Mapped[str] = mapped_column(Text)
    body: Mapped[str | None] = mapped_column(Text)
    link_url: Mapped[str | None] = mapped_column(Text)
    link_label: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(Text)
    repeat: Mapped[str] = mapped_column(String(8), server_default="once")
    active: Mapped[bool] = mapped_column(Boolean, server_default="1")
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_now())
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_now())


class ExtraPost(TimestampMixin, Base):
    """A text written in advance: motivation, study tip or practice question. Sent once, after approval."""

    __tablename__ = "extra_posts"
    __table_args__ = (
        CheckConstraint(_in("kind", EXTRA_KINDS), name="ck_extra_kind"),
        CheckConstraint(_in("fits", EXTRA_FITS), name="ck_extra_fits"),
        CheckConstraint(_in("status", EXTRA_STATUSES), name="ck_extra_status"),
    )

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    key: Mapped[str | None] = mapped_column(String(32), unique=True)  # set for texts from posts.yaml
    kind: Mapped[str] = mapped_column(String(16))
    fits: Mapped[str] = mapped_column(String(16), server_default="any")
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), server_default="draft")
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AppSetting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[Any] = mapped_column(JsonType)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=_now(), onupdate=_now()
    )


class Admin(Base):
    """Dashboard admins (Supabase auth user ids). Used only by RLS policies."""

    __tablename__ = "admins"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=_now())

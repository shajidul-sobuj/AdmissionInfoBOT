"""Initial schema (spec §9) + Supabase row level security.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

JSON = sa.JSON().with_variant(JSONB(), "postgresql")
ID = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
TS = sa.DateTime(timezone=True)


def _in(col: str, values: tuple[str, ...]) -> str:
    return f"{col} IN ({', '.join(repr(v) for v in values)})"


def _pk() -> sa.Column:
    return sa.Column("id", ID, primary_key=True, autoincrement=True)


def _created() -> sa.Column:
    return sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False)


def _stamps() -> list[sa.Column]:
    return [
        _created(),
        sa.Column("updated_at", TS, server_default=sa.func.now(), nullable=False),
    ]


CATEGORIES = (
    "public",
    "gst",
    "engineering",
    "agri",
    "medical",
    "nu",
    "private",
    "college",
    "degree",
    "other",
)
EVENT_TYPES = (
    "application_start", "application_deadline", "registration", "admit_card", "exam",
    "seat_plan", "result", "merit_list", "waiting_list", "other",
)  # fmt: skip
POST_KINDS = ("new_notice", "date_change", "correction", "reminder", "digest", "manual", "alert")
POST_STATUSES = ("pending_approval", "scheduled", "posted", "rejected", "failed", "expired")
DOC_STATUSES = ("new", "fetched", "analyzed", "irrelevant", "needs_review", "error")

TABLES = (
    "institutions", "admission_cycles", "units", "sources", "documents", "extractions",
    "timeline_events", "event_documents", "changes", "posts", "worker_runs", "settings", "admins",
)  # fmt: skip

PUBLIC_COLUMNS = {
    "changes": (
        "id", "entity", "entity_id", "cycle_id", "field", "old_value", "new_value",
        "document_id", "status", "created_at",
    ),
    "documents": (
        "id", "institution_id", "url", "title", "published_at", "tier", "storage_path", "created_at",
    ),
}  # fmt: skip


def upgrade() -> None:
    op.create_table(
        "institutions",
        _pk(),
        sa.Column("slug", sa.String(64), nullable=False),
        sa.Column("name_bn", sa.Text, nullable=False),
        sa.Column("name_en", sa.Text, nullable=False),
        sa.Column("short", sa.String(32)),
        sa.Column("category", sa.String(16), nullable=False),
        sa.Column("aliases", JSON, nullable=False),
        sa.Column("confirm_hosts", JSON, nullable=False),
        sa.Column("popularity_tier", sa.SmallInteger, nullable=False),
        sa.Column("official_url", sa.Text),
        sa.Column("logo_url", sa.Text),
        sa.Column("accent", sa.String(16)),
        sa.Column("active", sa.Boolean, nullable=False),
        *_stamps(),
        sa.UniqueConstraint("slug"),
        sa.CheckConstraint(_in("category", CATEGORIES), name="ck_institution_category"),
    )
    op.create_table(
        "admission_cycles",
        _pk(),
        sa.Column("institution_id", ID, sa.ForeignKey("institutions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("session", sa.String(16), nullable=False),
        sa.Column("active", sa.Boolean, nullable=False),
        sa.Column("apply_url", sa.Text),
        sa.Column("admit_url", sa.Text),
        sa.Column("result_url", sa.Text),
        sa.Column("application_fee_bn", sa.Text),
        sa.Column("eligibility_bn", sa.Text),
        sa.Column("eligibility_rules", JSON),
        sa.Column("exam_pattern_bn", sa.Text),
        sa.Column("negative_marking_bn", sa.Text),
        sa.Column("second_time_bn", sa.Text),
        sa.Column("exam_centers_bn", sa.Text),
        sa.Column("status", sa.String(32)),
        sa.Column("verified_at", TS),
        *_stamps(),
        sa.UniqueConstraint("institution_id", "session", name="uq_cycle_institution_session"),
    )
    op.create_index("ix_admission_cycles_institution_id", "admission_cycles", ["institution_id"])
    op.create_table(
        "units",
        _pk(),
        sa.Column("cycle_id", ID, sa.ForeignKey("admission_cycles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("name_bn", sa.Text),
        *_stamps(),
        sa.UniqueConstraint("cycle_id", "code", name="uq_unit_cycle_code"),
    )
    op.create_index("ix_units_cycle_id", "units", ["cycle_id"])
    op.create_table(
        "sources",
        _pk(),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("url", sa.Text, nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("tier", sa.SmallInteger, nullable=False),
        sa.Column("institution_id", ID, sa.ForeignKey("institutions.id", ondelete="SET NULL")),
        sa.Column("parser_config", JSON, nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False),
        sa.Column("baseline_done", sa.Boolean, nullable=False),
        sa.Column("last_checked_at", TS),
        sa.Column("last_success_at", TS),
        sa.Column("fail_count", sa.Integer, nullable=False),
        sa.Column("last_error", sa.Text),
        *_stamps(),
        sa.UniqueConstraint("url"),
        sa.CheckConstraint(_in("kind", ("html", "rss", "page_watch")), name="ck_source_kind"),
        sa.CheckConstraint("tier BETWEEN 1 AND 3", name="ck_source_tier"),
    )
    op.create_table(
        "documents",
        _pk(),
        sa.Column("source_id", ID, sa.ForeignKey("sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("institution_id", ID, sa.ForeignKey("institutions.id", ondelete="SET NULL")),
        sa.Column("url", sa.Text, nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("published_at", TS),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("text", sa.Text),
        sa.Column("storage_path", sa.Text),
        sa.Column("tier", sa.SmallInteger, nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("baseline", sa.Boolean, nullable=False),
        sa.Column("public", sa.Boolean, nullable=False),
        sa.Column("error", sa.Text),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("fetched_at", TS),
        *_stamps(),
        sa.UniqueConstraint("content_hash"),
        sa.CheckConstraint(_in("status", DOC_STATUSES), name="ck_document_status"),
    )
    op.create_index("ix_documents_source_id", "documents", ["source_id"])
    op.create_index("ix_documents_status", "documents", ["status"])
    op.create_table(
        "extractions",
        _pk(),
        sa.Column("document_id", ID, sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model", sa.String(64), nullable=False),
        sa.Column("raw", JSON, nullable=False),
        sa.Column("evidence_problems", JSON, nullable=False),
        sa.Column("validation_problems", JSON, nullable=False),
        sa.Column("confidence", sa.Numeric(3, 2)),
        sa.Column("publishable", sa.Boolean, nullable=False),
        sa.Column("scanned", sa.Boolean, nullable=False),
        sa.Column("confirmed_official", sa.Boolean, nullable=False),
        sa.Column("edited_at", TS),
        _created(),
    )
    op.create_index("ix_extractions_document_id", "extractions", ["document_id"])
    op.create_table(
        "timeline_events",
        _pk(),
        sa.Column("cycle_id", ID, sa.ForeignKey("admission_cycles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("unit_id", ID, sa.ForeignKey("units.id", ondelete="SET NULL")),
        sa.Column("unit_key", ID, nullable=False),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("date", sa.Date),
        sa.Column("end_date", sa.Date),
        sa.Column("time_text", sa.Text),
        sa.Column("display_bn", sa.Text),
        sa.Column("key_date", sa.Date, nullable=False),
        sa.Column("verification", sa.String(16), nullable=False),
        sa.Column("status", sa.String(32)),
        sa.Column("document_id", ID, sa.ForeignKey("documents.id", ondelete="SET NULL")),
        *_stamps(),
        sa.UniqueConstraint("cycle_id", "unit_key", "event_type", "key_date", name="uq_timeline_event_key"),
        sa.CheckConstraint(_in("event_type", EVENT_TYPES), name="ck_event_type"),
        sa.CheckConstraint(
            _in("verification", ("unverified", "official", "admin_approved")), name="ck_event_verification"
        ),
    )
    op.create_index("ix_timeline_events_cycle_id", "timeline_events", ["cycle_id"])
    op.create_index("ix_timeline_events_date", "timeline_events", ["date"])
    op.create_table(
        "event_documents",
        sa.Column(
            "timeline_event_id", ID, sa.ForeignKey("timeline_events.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("document_id", ID, sa.ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True),
        _created(),
    )
    op.create_table(
        "changes",
        _pk(),
        sa.Column("entity", sa.String(32), nullable=False),
        sa.Column("entity_id", ID),
        sa.Column("cycle_id", ID, sa.ForeignKey("admission_cycles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("field", sa.String(64), nullable=False),
        sa.Column("old_value", sa.Text),
        sa.Column("new_value", sa.Text),
        sa.Column("document_id", ID, sa.ForeignKey("documents.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("decided_by", sa.Text),
        _created(),
        sa.CheckConstraint(_in("status", ("pending", "applied", "rejected")), name="ck_change_status"),
    )
    op.create_index("ix_changes_cycle_id", "changes", ["cycle_id"])
    op.create_index("ix_changes_status", "changes", ["status"])
    op.create_table(
        "posts",
        _pk(),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("priority_level", sa.String(8), nullable=False),
        sa.Column("reason", sa.Text),
        sa.Column("document_id", ID, sa.ForeignKey("documents.id", ondelete="SET NULL")),
        sa.Column("timeline_event_id", ID, sa.ForeignKey("timeline_events.id", ondelete="SET NULL")),
        sa.Column("telegram_message_id", sa.BigInteger),
        sa.Column("admin_message_id", sa.BigInteger),
        sa.Column("scheduled_for", TS),
        sa.Column("posted_at", TS),
        sa.Column("decided_by", sa.Text),
        sa.Column("error", sa.Text),
        *_stamps(),
        sa.CheckConstraint(_in("kind", POST_KINDS), name="ck_post_kind"),
        sa.CheckConstraint(_in("status", POST_STATUSES), name="ck_post_status"),
        sa.CheckConstraint(_in("priority_level", ("urgent", "normal", "low")), name="ck_post_priority"),
    )
    op.create_index("ix_posts_document_id", "posts", ["document_id"])
    op.create_index("ix_posts_timeline_event_id", "posts", ["timeline_event_id"])
    op.create_index("ix_posts_status_scheduled", "posts", ["status", "scheduled_for"])
    op.create_table(
        "worker_runs",
        _pk(),
        sa.Column("worker", sa.String(32), nullable=False),
        sa.Column("started_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", TS),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("stats", JSON, nullable=False),
        sa.Column("errors", JSON, nullable=False),
        sa.CheckConstraint(_in("status", ("running", "success", "partial", "failed")), name="ck_run_status"),
    )
    op.create_index("ix_worker_runs_worker", "worker_runs", ["worker"])
    op.create_table(
        "settings",
        sa.Column("key", sa.String(128), primary_key=True),
        sa.Column("value", JSON, nullable=False),
        sa.Column("updated_at", TS, server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "admins",
        sa.Column("user_id", sa.String(64), primary_key=True),
        sa.Column("email", sa.Text),
        _created(),
    )

    if op.get_bind().dialect.name == "postgresql":
        _postgres_rls()


def _postgres_rls() -> None:
    """Row level security for Supabase: admins see everything, the public sees published data only."""
    op.execute(
        """
        create or replace function public.is_admin() returns boolean
        language sql stable security definer set search_path = public as
        $$ select exists (select 1 from public.admins where user_id = auth.uid()::text) $$
        """
    )
    for table in TABLES:
        op.execute(f"alter table public.{table} enable row level security")
        op.execute(
            f"create policy admin_all on public.{table} for all "
            f"using (public.is_admin()) with check (public.is_admin())"
        )

    def active_cycle(table: str) -> str:
        return (
            "exists (select 1 from public.admission_cycles c join public.institutions i "
            f"on i.id = c.institution_id where c.id = {table}.cycle_id and c.active and i.active)"
        )

    public_policies = {
        "institutions": "active",
        "admission_cycles": (
            "active and exists (select 1 from public.institutions i "
            "where i.id = admission_cycles.institution_id and i.active)"
        ),
        "units": active_cycle("units"),
        "timeline_events": (
            f"verification in ('official', 'admin_approved') and {active_cycle('timeline_events')}"
        ),
        "documents": "public",
        "changes": f"status = 'applied' and {active_cycle('changes')}",
    }
    for table, using in public_policies.items():
        op.execute(
            f"create policy public_read on public.{table} for select to anon, authenticated using ({using})"
        )
    # Column-level grants: the public never sees internal columns (decided_by, text, error, ...).
    for table, cols in PUBLIC_COLUMNS.items():
        op.execute(f"revoke select on public.{table} from anon, authenticated")
        op.execute(f"grant select ({', '.join(cols)}) on public.{table} to anon, authenticated")
    # Alembic's own table: RLS on with no policy, and no API-role privileges.
    op.execute("alter table public.alembic_version enable row level security")
    op.execute("revoke all on public.alembic_version from anon, authenticated")


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("drop function if exists public.is_admin() cascade")
    for table in reversed(TABLES):
        op.drop_table(table)

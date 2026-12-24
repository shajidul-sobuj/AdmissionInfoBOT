"""Control panel: service_health table, activity_feed view, 'skipped' run status.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

RUN_OLD = "status in ('running','success','partial','failed')"
RUN_NEW = "status in ('running','success','partial','failed','skipped')"

ACTIVITY_VIEW = """
create view public.activity_feed with (security_invoker = true) as
    select d.created_at as at, 'collector'::text as agent, 'info'::text as level,
           d.title as title, 'document'::text as ref_type, d.id::bigint as ref_id
      from public.documents d where not d.baseline
    union all
    select e.created_at, 'analyst', 'info', d.title, 'document', d.id::bigint
      from public.extractions e join public.documents d on d.id = e.document_id
     where not d.baseline
    union all
    select d.updated_at, 'analyst', case when d.status = 'error' then 'error' else 'warn' end,
           d.title, 'document', d.id::bigint
      from public.documents d where d.status in ('needs_review', 'error')
    union all
    select p.created_at, 'editor', 'info', left(p.text, 140), 'post', p.id::bigint
      from public.posts p where p.kind <> 'alert'
    union all
    select p.posted_at, 'publisher', 'info', left(p.text, 140), 'post', p.id::bigint
      from public.posts p where p.posted_at is not null and p.kind <> 'alert'
    union all
    select p.updated_at, 'publisher', 'error', coalesce(p.error, left(p.text, 140)), 'post', p.id::bigint
      from public.posts p where p.status = 'failed'
    union all
    select p.updated_at, 'admin', 'info', p.status || ': ' || left(p.text, 120), 'post', p.id::bigint
      from public.posts p where p.decided_by = 'telegram' or p.decided_by like 'dashboard:%'
    union all
    select c.created_at, 'editor', 'warn', c.field || ': ' || coalesce(c.new_value, ''),
           'change', c.id::bigint
      from public.changes c
    union all
    select r.started_at, r.worker, 'error', coalesce(r.errors ->> 0, 'failed'), 'run', r.id::bigint
      from public.worker_runs r where r.status = 'failed'
"""


def upgrade() -> None:
    op.create_table(
        "service_health",
        sa.Column("service", sa.String(32), primary_key=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("detail", sa.Text()),
        sa.Column("latency_ms", sa.Integer()),
        sa.Column("checked_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status in ('ok','degraded','down','unknown')", name="ck_health_status"),
    )
    op.create_index("ix_worker_runs_worker_started", "worker_runs", ["worker", sa.text("started_at desc")])
    with op.batch_alter_table("worker_runs") as b:
        b.drop_constraint("ck_run_status", type_="check")
        b.create_check_constraint("ck_run_status", RUN_NEW)
    if op.get_bind().dialect.name == "postgresql":
        op.execute("alter table public.service_health enable row level security")
        op.execute("create policy admin_read on public.service_health for select using (public.is_admin())")
        op.execute(ACTIVITY_VIEW)
        op.execute("revoke all on public.activity_feed from anon")
        op.execute("grant select on public.activity_feed to authenticated")


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("drop view if exists public.activity_feed")
    with op.batch_alter_table("worker_runs") as b:
        b.drop_constraint("ck_run_status", type_="check")
        b.create_check_constraint("ck_run_status", RUN_OLD)
    op.drop_index("ix_worker_runs_worker_started", table_name="worker_runs")
    op.drop_table("service_health")

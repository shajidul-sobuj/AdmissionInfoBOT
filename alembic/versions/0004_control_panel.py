"""Control panel: service_health table, admin activity feed functions, 'skipped' run status.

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

FEED_UNION = """
    select d.created_at as at, 'collector'::text as agent, 'info'::text as level,
           d.title::text as title, 'document'::text as ref_type, d.id::bigint as ref_id
      from public.documents d where not d.baseline
    union all
    select e.created_at, 'analyst', 'info', d.title, 'document', d.id::bigint
      from public.extractions e join public.documents d on d.id = e.document_id
     where not d.baseline
    union all
    select d.updated_at, 'analyst', case when d.status = 'error' then 'error' else 'warn' end,
           d.title, 'document', d.id::bigint
      from public.documents d where d.status in ('needs_review', 'error') and not d.baseline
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
    select r.started_at, r.worker::text, 'error', coalesce(r.errors ->> 0, 'failed'), 'run', r.id::bigint
      from public.worker_runs r where r.status = 'failed'
"""

# documents.status/baseline/updated_at are hidden from `authenticated` by 0001's column grants, so the
# feed is a security definer function gated by is_admin() rather than a security_invoker view.
ADMIN_ACTIVITY_FEED = f"""
create or replace function public.admin_activity_feed(
    p_agent text default null,
    p_level text default null,
    p_offset integer default 0,
    p_limit integer default 50
) returns table (at timestamptz, agent text, level text, title text, ref_type text, ref_id bigint)
language plpgsql
stable
security definer
set search_path = public
as $$
begin
    if not public.is_admin() then
        raise exception 'forbidden';
    end if;
    return query
    select f.at, f.agent, f.level, f.title, f.ref_type, f.ref_id
      from ({FEED_UNION}) f
     where f.at is not null
       and (p_agent is null or f.agent = p_agent)
       and (p_level is null or f.level = p_level)
     order by f.at desc, f.ref_type, f.ref_id desc
     offset greatest(p_offset, 0)
     limit least(greatest(p_limit, 1), 100);
end;
$$;
"""

ADMIN_NEW_NOTICE_COUNT = """
create or replace function public.admin_new_notice_count(p_since timestamptz)
returns bigint
language plpgsql
stable
security definer
set search_path = public
as $$
begin
    if not public.is_admin() then
        raise exception 'forbidden';
    end if;
    return (select count(*) from public.documents d where not d.baseline and d.created_at >= p_since);
end;
$$;
"""

# The Documents pages read columns that 0001 hides from `authenticated`; serve them admin-only.
ADMIN_DOCUMENTS_PAGE = """
create or replace function public.admin_documents_page(
    p_status text default null,
    p_offset integer default 0,
    p_limit integer default 50
) returns jsonb
language plpgsql
stable
security definer
set search_path = public
as $$
begin
    if not public.is_admin() then
        raise exception 'forbidden';
    end if;
    return jsonb_build_object(
        'total', (select count(*) from public.documents d where p_status is null or d.status = p_status),
        'rows', coalesce((
            select jsonb_agg(to_jsonb(x) order by x.created_at desc, x.id desc)
              from (
                select d.id, d.title, d.tier, d.status, d.published_at, d.created_at, d.error,
                       d.public, d.baseline, jsonb_build_object('name', s.name) as sources
                  from public.documents d
                  left join public.sources s on s.id = d.source_id
                 where p_status is null or d.status = p_status
                 order by d.created_at desc, d.id desc
                offset greatest(p_offset, 0)
                 limit least(greatest(p_limit, 1), 100)
              ) x
        ), '[]'::jsonb)
    );
end;
$$;
"""

ADMIN_DOCUMENT = """
create or replace function public.admin_document(p_id bigint)
returns jsonb
language plpgsql
stable
security definer
set search_path = public
as $$
begin
    if not public.is_admin() then
        raise exception 'forbidden';
    end if;
    return (
        select to_jsonb(d)
               || jsonb_build_object('sources', jsonb_build_object('name', s.name, 'url', s.url))
               || jsonb_build_object('institutions', case when i.id is null then null
                      else jsonb_build_object('name_bn', i.name_bn, 'short', i.short) end)
          from public.documents d
          left join public.sources s on s.id = d.source_id
          left join public.institutions i on i.id = d.institution_id
         where d.id = p_id
    );
end;
$$;
"""

FUNCTIONS = (
    ("admin_activity_feed", "text, text, integer, integer"),
    ("admin_new_notice_count", "timestamptz"),
    ("admin_documents_page", "text, integer, integer"),
    ("admin_document", "bigint"),
)


def _create_pg_objects() -> None:
    op.execute("alter table public.service_health enable row level security")
    op.execute("create policy admin_read on public.service_health for select using (public.is_admin())")
    op.execute(ADMIN_ACTIVITY_FEED)
    op.execute(ADMIN_NEW_NOTICE_COUNT)
    op.execute(ADMIN_DOCUMENTS_PAGE)
    op.execute(ADMIN_DOCUMENT)
    for fn, args in FUNCTIONS:
        op.execute(f"revoke all on function public.{fn}({args}) from public, anon")
        op.execute(f"grant execute on function public.{fn}({args}) to authenticated")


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
        _create_pg_objects()


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for fn, args in FUNCTIONS:
            op.execute(f"drop function if exists public.{fn}({args})")
    op.execute("update worker_runs set status = 'success' where status = 'skipped'")
    with op.batch_alter_table("worker_runs") as b:
        b.drop_constraint("ck_run_status", type_="check")
        b.create_check_constraint("ck_run_status", RUN_OLD)
    op.drop_index("ix_worker_runs_worker_started", table_name="worker_runs")
    op.drop_table("service_health")

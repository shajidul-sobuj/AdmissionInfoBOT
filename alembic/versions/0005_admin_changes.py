"""Admin-only Changes page function.

changes.decided_by is hidden from `authenticated` by 0001's public column grants, so the dashboard's
Changes page failed with "permission denied". Serve it through a security definer function gated by
is_admin(), like the Documents pages in 0004.

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

ADMIN_CHANGES_PAGE = """
create or replace function public.admin_changes_page(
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
        'total', (select count(*) from public.changes c where p_status is null or c.status = p_status),
        'rows', coalesce((
            select jsonb_agg(to_jsonb(x) order by x.created_at desc, x.id desc)
              from (
                select c.id, c.entity, c.entity_id, c.cycle_id, c.field, c.old_value, c.new_value,
                       c.document_id, c.status, c.decided_by, c.created_at,
                       case when ac.id is null then null else jsonb_build_object(
                           'session', ac.session,
                           'institutions', case when i.id is null then null
                               else jsonb_build_object('name_bn', i.name_bn, 'short', i.short) end
                       ) end as admission_cycles
                  from public.changes c
                  left join public.admission_cycles ac on ac.id = c.cycle_id
                  left join public.institutions i on i.id = ac.institution_id
                 where p_status is null or c.status = p_status
                 order by c.created_at desc, c.id desc
                offset greatest(p_offset, 0)
                 limit least(greatest(p_limit, 1), 100)
              ) x
        ), '[]'::jsonb)
    );
end;
$$;
"""

SIGNATURE = "public.admin_changes_page(text, integer, integer)"


def _create_pg_objects() -> None:
    op.execute(ADMIN_CHANGES_PAGE)
    op.execute(f"revoke all on function {SIGNATURE} from public, anon")
    op.execute(f"grant execute on function {SIGNATURE} to authenticated")


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        _create_pg_objects()


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"drop function if exists {SIGNATURE}")

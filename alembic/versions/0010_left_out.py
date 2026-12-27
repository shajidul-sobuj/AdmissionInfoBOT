"""Notices the bot left out: the admin can see them and ask for a post.

`documents.requested_at` is set when the admin asks; the next run reads that notice whatever its title
says and writes a post that waits for approval. The dashboard and the Telegram buttons share one function.

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

# A notice whose text was never read ("title only") goes back to 'error', which the collector retries.
BOT_REQUEST_POST = """
create or replace function public.bot_request_post(p_id bigint)
returns text
language plpgsql
security definer
set search_path = public
as $$
declare
    v public.documents%rowtype;
begin
    select * into v from public.documents where id = p_id for update;
    if not found then
        return 'missing';
    end if;
    if not (v.status in ('irrelevant', 'needs_review') or (v.status = 'error' and v.attempts >= 3)) then
        return case when v.requested_at is null then v.status else 'already' end;
    end if;
    update public.documents
       set requested_at = now(), updated_at = now(), baseline = false, attempts = 0, error = null,
           status = case when coalesce(text, '') = '' and storage_path is null then 'error' else 'fetched' end
     where id = p_id;
    return 'requested';
end;
$$;
"""

ADMIN_REQUEST_POST = """
create or replace function public.admin_request_post(p_id bigint)
returns text
language plpgsql
security definer
set search_path = public
as $$
begin
    if not public.is_admin() then
        raise exception 'forbidden';
    end if;
    return public.bot_request_post(p_id);
end;
$$;
"""

# The old backlog (baseline) is left out of the list, except headings recorded by their title alone.
ADMIN_LEFT_OUT_PAGE = """
create or replace function public.admin_left_out_page(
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
    return (
        with left_out as (
            select d.id, d.title, d.url, d.error, d.status, d.attempts, d.requested_at, d.published_at,
                   d.created_at, jsonb_build_object('name', s.name) as sources,
                   (select jsonb_build_object('id', p.id, 'status', p.status) from public.posts p
                     where p.document_id = d.id order by p.id desc limit 1) as post
              from public.documents d
              left join public.sources s on s.id = d.source_id
             where d.requested_at is not null
                or (d.status = 'irrelevant' and (not d.baseline or d.error = 'title only'))
        )
        select jsonb_build_object(
            'total', (select count(*) from left_out),
            'rows', coalesce((
                select jsonb_agg(to_jsonb(x) order by x.created_at desc, x.id desc)
                  from (select * from left_out order by created_at desc, id desc
                        offset greatest(p_offset, 0) limit least(greatest(p_limit, 1), 100)) x
            ), '[]'::jsonb))
    );
end;
$$;
"""

ADMIN_FUNCTIONS = ("admin_request_post(bigint)", "admin_left_out_page(integer, integer)")
BOT_FUNCTION = "bot_request_post(bigint)"


def _create_functions() -> None:
    for sql in (BOT_REQUEST_POST, ADMIN_REQUEST_POST, ADMIN_LEFT_OUT_PAGE):
        op.execute(sql)
    op.execute(f"revoke all on function public.{BOT_FUNCTION} from public, anon, authenticated")
    op.execute(f"grant execute on function public.{BOT_FUNCTION} to service_role")
    for fn in ADMIN_FUNCTIONS:
        op.execute(f"revoke all on function public.{fn} from public, anon")
        op.execute(f"grant execute on function public.{fn} to authenticated")


def upgrade() -> None:
    op.add_column("documents", sa.Column("requested_at", sa.DateTime(timezone=True)))
    if op.get_bind().dialect.name == "postgresql":
        _create_functions()


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for fn in (*ADMIN_FUNCTIONS, BOT_FUNCTION):
            op.execute(f"drop function if exists public.{fn}")
    with op.batch_alter_table("documents") as batch_op:
        batch_op.drop_column("requested_at")

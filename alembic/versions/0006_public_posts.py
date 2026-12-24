"""Public recent posts function for the student web app.

`posts` is not readable by `anon`. The public site needs only the published update text and time, so
serve exactly that through a security definer function: no ids, no admin or Telegram fields.

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

PUBLIC_RECENT_POSTS = """
create or replace function public.public_recent_posts()
returns table(text text, posted_at timestamptz)
language sql
stable
security definer
set search_path = public
as $$
    select p.text, p.posted_at
      from public.posts p
     where p.status = 'posted'
       and p.kind in ('new_notice', 'correction')
     order by p.posted_at desc
     limit 50
$$;
"""

SIGNATURE = "public.public_recent_posts()"


def _create_pg_objects() -> None:
    op.execute(PUBLIC_RECENT_POSTS)
    op.execute(f"revoke execute on function {SIGNATURE} from public")
    op.execute(f"grant execute on function {SIGNATURE} to anon, authenticated")


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        _create_pg_objects()


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"drop function if exists {SIGNATURE}")

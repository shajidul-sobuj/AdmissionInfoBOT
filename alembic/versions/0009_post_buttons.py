"""Link buttons under a post, kept apart from its text.

`posts.buttons` is a list of [label, url] pairs, or null. The public site's recent-posts function
returns them too, because the links are no longer written inside the text.

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

SIGNATURE = "public.public_recent_posts()"
PUBLIC_RECENT_POSTS = """
create function public.public_recent_posts()
returns table(text text, posted_at timestamptz, buttons jsonb)
language sql
stable
security definer
set search_path = public
as $$
    select p.text, p.posted_at, p.buttons
      from public.posts p
     where p.status = 'posted'
       and p.kind in ('new_notice', 'correction')
     order by p.posted_at desc
     limit 50
$$;
"""

OLD_RECENT_POSTS = PUBLIC_RECENT_POSTS.replace(", buttons jsonb", "").replace(", p.buttons", "")


def _replace_function(sql: str) -> None:
    # The returned columns change, so "create or replace" is not allowed.
    op.execute(f"drop function if exists {SIGNATURE}")
    op.execute(sql)
    op.execute(f"revoke execute on function {SIGNATURE} from public")
    op.execute(f"grant execute on function {SIGNATURE} to anon, authenticated")


def upgrade() -> None:
    op.add_column("posts", sa.Column("buttons", sa.JSON().with_variant(postgresql.JSONB(), "postgresql")))
    if op.get_bind().dialect.name == "postgresql":
        _replace_function(PUBLIC_RECENT_POSTS)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        _replace_function(OLD_RECENT_POSTS)
    with op.batch_alter_table("posts") as batch_op:
        batch_op.drop_column("buttons")

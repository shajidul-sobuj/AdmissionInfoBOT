"""Motivation, study tips and practice questions for the channel, approved by the admin in the dashboard.

Adds the `extra_posts` pool (admins only) and the post kind 'extra'.

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

ID = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
TS = sa.DateTime(timezone=True)

OLD_KINDS = ("new_notice", "date_change", "correction", "reminder", "digest", "manual", "alert")
NEW_KINDS = (*OLD_KINDS, "extra")


def _replace_post_kinds(kinds: tuple[str, ...]) -> None:
    expr = f"kind IN ({', '.join(repr(k) for k in kinds)})"
    if op.get_bind().dialect.name == "postgresql":
        op.drop_constraint("ck_post_kind", "posts", type_="check")
        op.create_check_constraint("ck_post_kind", "posts", expr)
    else:
        with op.batch_alter_table("posts", recreate="always") as batch_op:
            batch_op.drop_constraint("ck_post_kind", type_="check")
            batch_op.create_check_constraint("ck_post_kind", expr)


def _create_pg_objects() -> None:
    op.execute("alter table public.extra_posts enable row level security")
    op.execute(
        "create policy admin_all on public.extra_posts for all to authenticated "
        "using (public.is_admin()) with check (public.is_admin())"
    )
    op.execute("revoke all on public.extra_posts from anon, authenticated")
    op.execute("grant select, insert, update, delete on public.extra_posts to authenticated")
    op.execute("grant usage on sequence public.extra_posts_id_seq to authenticated")


def upgrade() -> None:
    op.create_table(
        "extra_posts",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("key", sa.String(32), unique=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("fits", sa.String(16), server_default="any", nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("status", sa.String(16), server_default="draft", nullable=False),
        sa.Column("used_at", TS),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", TS, server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("kind IN ('motivation', 'tip', 'question')", name="ck_extra_kind"),
        sa.CheckConstraint("fits IN ('season', 'off_season', 'any', 'exam_eve')", name="ck_extra_fits"),
        sa.CheckConstraint("status IN ('draft', 'approved', 'off')", name="ck_extra_status"),
        sa.CheckConstraint("length(text) BETWEEN 1 AND 3500", name="ck_extra_text"),
    )
    _replace_post_kinds(NEW_KINDS)
    if op.get_bind().dialect.name == "postgresql":
        _create_pg_objects()


def downgrade() -> None:
    op.execute("update posts set kind = 'manual' where kind = 'extra'")
    _replace_post_kinds(OLD_KINDS)
    op.drop_table("extra_posts")

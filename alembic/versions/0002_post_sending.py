"""Add 'sending' status to posts.ck_post_status for at-most-once delivery.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

OLD_STATUSES = ("pending_approval", "scheduled", "posted", "rejected", "failed", "expired")
NEW_STATUSES = ("pending_approval", "scheduled", "sending", "posted", "rejected", "failed", "expired")


def _in(col: str, values: tuple[str, ...]) -> str:
    return f"{col} IN ({', '.join(repr(v) for v in values)})"


def _replace_check(statuses: tuple[str, ...]) -> None:
    expr = _in("status", statuses)
    if op.get_bind().dialect.name == "postgresql":
        op.drop_constraint("ck_post_status", "posts", type_="check")
        op.create_check_constraint("ck_post_status", "posts", expr)
    else:
        with op.batch_alter_table("posts", recreate="always") as batch_op:
            batch_op.drop_constraint("ck_post_status", type_="check")
            batch_op.create_check_constraint("ck_post_status", expr)


def upgrade() -> None:
    _replace_check(NEW_STATUSES)


def downgrade() -> None:
    _replace_check(OLD_STATUSES)

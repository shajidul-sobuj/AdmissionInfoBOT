"""The official notice a cycle's stored facts were checked against.

Dates, marks, fees and minimums typed in from other sites proved wrong. The channel uses them only when
this is set (or, for a date, when it came from a notice the bot read itself).

Revision ID: 0011
Revises: 0010
"""

import sqlalchemy as sa

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("admission_cycles", sa.Column("facts_url", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("admission_cycles", "facts_url")

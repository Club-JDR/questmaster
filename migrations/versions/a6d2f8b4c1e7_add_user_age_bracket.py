"""Add a member's age bracket to user

Revision ID: a6d2f8b4c1e7
Revises: f3b7d1a9c5e2
Create Date: 2026-12-20 10:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "a6d2f8b4c1e7"
down_revision = "f3b7d1a9c5e2"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("user", sa.Column("age_bracket", sa.String(length=8), nullable=True))
    op.add_column(
        "user", sa.Column("age_bracket_set_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "user",
        sa.Column("age_bracket_shown", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column("user", sa.Column("helpline_channel_id", sa.String(), nullable=True))


def downgrade():
    op.drop_column("user", "helpline_channel_id")
    op.drop_column("user", "age_bracket_shown")
    op.drop_column("user", "age_bracket_set_at")
    op.drop_column("user", "age_bracket")

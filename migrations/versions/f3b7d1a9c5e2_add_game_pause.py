"""Add a campaign's pause to game

Revision ID: f3b7d1a9c5e2
Revises: e5a7c9d1f3b6
Create Date: 2026-12-19 12:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "f3b7d1a9c5e2"
down_revision = "e5a7c9d1f3b6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("game", sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("game", sa.Column("paused_until", sa.Date(), nullable=True))
    op.add_column("game", sa.Column("pause_msg_id", sa.String(), nullable=True))


def downgrade():
    op.drop_column("game", "pause_msg_id")
    op.drop_column("game", "paused_until")
    op.drop_column("game", "paused_at")

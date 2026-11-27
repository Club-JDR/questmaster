"""Keep each member's player preferences (ambiences, VTTs, availability)

Revision ID: d9e0f1a2b3c4
Revises: c8d9e0f1a2b3
Create Date: 2026-11-27 20:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "d9e0f1a2b3c4"
down_revision = "c8d9e0f1a2b3"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("user", sa.Column("player_preferences", postgresql.JSONB(), nullable=True))


def downgrade():
    op.drop_column("user", "player_preferences")

"""Remember which guided-tour hints each user has seen

Revision ID: b3c4d5e6f7a8
Revises: e7f8a9b0c1d2
Create Date: 2026-11-22 18:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "b3c4d5e6f7a8"
down_revision = "e7f8a9b0c1d2"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("user", sa.Column("seen_hints", postgresql.JSONB(), nullable=True))


def downgrade():
    op.drop_column("user", "seen_hints")

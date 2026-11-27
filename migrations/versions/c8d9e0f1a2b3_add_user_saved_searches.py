"""Keep each member's saved searches of the games list

Revision ID: c8d9e0f1a2b3
Revises: a7c4e2f9d1b3
Create Date: 2026-11-27 18:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "c8d9e0f1a2b3"
down_revision = "a7c4e2f9d1b3"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("user", sa.Column("saved_searches", postgresql.JSONB(), nullable=True))


def downgrade():
    op.drop_column("user", "saved_searches")

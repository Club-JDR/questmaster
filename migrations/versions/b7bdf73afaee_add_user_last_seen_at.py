"""When a member was last active (inactivity purge)

Revision ID: b7bdf73afaee
Revises: a9f1e2d3c4b5
Create Date: 2026-11-24 09:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "b7bdf73afaee"
down_revision = "a9f1e2d3c4b5"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("user", sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("user", "last_seen_at")

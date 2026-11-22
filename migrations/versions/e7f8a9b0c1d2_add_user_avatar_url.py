"""Store each user's last known Discord avatar URL

Written with the name by the profile refreshes (scheduler, login), so a page
whose user profile is missing from Redis shows the last known avatar instead
of the default one. Empty until each user's next refresh.

Revision ID: e7f8a9b0c1d2
Revises: d6e7f8a9b0c1
Create Date: 2026-11-22 12:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "e7f8a9b0c1d2"
down_revision = "d6e7f8a9b0c1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("user", sa.Column("avatar_url", sa.String(), nullable=True))


def downgrade():
    op.drop_column("user", "avatar_url")

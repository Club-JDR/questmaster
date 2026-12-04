"""Membership tiers: the public site's home page « Adhérez » text

Revision ID: a9c3e7f1b5d2
Revises: e1a4c8b2d6f0
Create Date: 2026-12-04 10:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "a9c3e7f1b5d2"
down_revision = "e1a4c8b2d6f0"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("membership_tier", sa.Column("site_text", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("membership_tier", "site_text")

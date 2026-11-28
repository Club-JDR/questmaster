"""Date the SEO score of the site's pages and posts

Revision ID: 7a3c9e1f5b20
Revises: 5d0c4b7e9a21
Create Date: 2026-11-28 16:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "7a3c9e1f5b20"
down_revision = "5d0c4b7e9a21"
branch_labels = None
depends_on = None

TABLES = ("page", "post")


def upgrade():
    for table in TABLES:
        op.add_column(
            table, sa.Column("seo_checked_at", sa.DateTime(timezone=True), nullable=True)
        )
        # A score already stored was computed at the content's last save at best.
        op.execute(f"UPDATE {table} SET seo_checked_at = updated_at WHERE seo_score IS NOT NULL")


def downgrade():
    for table in TABLES:
        op.drop_column(table, "seo_checked_at")

"""An infraction names the article breached in a published version of the rules

The typed text (``rule_article``) stays, read-only, for the infractions recorded before.

Revision ID: c9e5a2b7d3f8
Revises: b8d4f1a6c2e7
Create Date: 2026-12-21 16:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "c9e5a2b7d3f8"
down_revision = "b8d4f1a6c2e7"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("infraction", sa.Column("rule_version_id", sa.Integer(), nullable=True))
    op.add_column("infraction", sa.Column("rule_article_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_infraction_rule_version_id",
        "infraction",
        "rule_version",
        ["rule_version_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade():
    op.drop_constraint("fk_infraction_rule_version_id", "infraction", type_="foreignkey")
    op.drop_column("infraction", "rule_article_id")
    op.drop_column("infraction", "rule_version_id")

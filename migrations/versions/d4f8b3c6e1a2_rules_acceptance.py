"""Members accept the rules: their acceptances, and whether a version asks for it again

The members already there are deemed to accept the first version of the general rules, and
those who have run a game the first version of the GMs' (none is published yet).

Revision ID: d4f8b3c6e1a2
Revises: c9e5a2b7d3f8
Create Date: 2026-12-21 18:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "d4f8b3c6e1a2"
down_revision = "c9e5a2b7d3f8"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "rule_version",
        sa.Column("asks_acceptance", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.create_table(
        "rule_acceptance",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("document", sa.String(length=10), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "document", "version_number", name="uq_rule_acceptance_version"
        ),
    )
    op.create_index("ix_rule_acceptance_user_id", "rule_acceptance", ["user_id"])
    op.execute(
        "INSERT INTO rule_acceptance (user_id, document, version_number, accepted_at) "
        "SELECT id, 'general', 1, now() FROM \"user\""
    )
    op.execute(
        "INSERT INTO rule_acceptance (user_id, document, version_number, accepted_at) "
        "SELECT DISTINCT gm_id, 'gm', 1, now() FROM game WHERE gm_id IS NOT NULL"
    )


def downgrade():
    op.drop_index("ix_rule_acceptance_user_id", table_name="rule_acceptance")
    op.drop_table("rule_acceptance")
    op.drop_column("rule_version", "asks_acceptance")

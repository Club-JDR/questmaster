"""Keep the gratitude campaigns, their letters living in the kudos table

Revision ID: c7d1e5a9f3b2
Revises: b4e8f2a6c913
Create Date: 2026-11-30 12:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "c7d1e5a9f3b2"
down_revision = "b4e8f2a6c913"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "gratitude_campaign",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False, unique=True),
        sa.Column("emoji", sa.String(), nullable=True),
        sa.Column("color", sa.Integer(), nullable=True),
        sa.Column("intro", sa.Text(), nullable=True),
        sa.Column("opens_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("delivers_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("moderated", sa.Boolean(), nullable=False),
        sa.Column("allow_anonymous", sa.Boolean(), nullable=False),
        sa.Column("max_letters", sa.Integer(), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.add_column(
        "kudos",
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("gratitude_campaign.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.add_column(
        "kudos",
        sa.Column("anonymous", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("kudos", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("kudos", sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_kudos_campaign_id", "kudos", ["campaign_id"])
    op.create_unique_constraint(
        "uq_kudos_giver_campaign", "kudos", ["giver_id", "receiver_id", "campaign_id"]
    )


def downgrade():
    op.drop_constraint("uq_kudos_giver_campaign", "kudos", type_="unique")
    op.drop_index("ix_kudos_campaign_id", table_name="kudos")
    op.drop_column("kudos", "rejected_at")
    op.drop_column("kudos", "approved_at")
    op.drop_column("kudos", "anonymous")
    op.drop_column("kudos", "campaign_id")
    op.drop_table("gratitude_campaign")

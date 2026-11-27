"""Keep the kudos members leave each other

Revision ID: 5d0c4b7e9a21
Revises: d9e0f1a2b3c4
Create Date: 2026-11-28 10:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "5d0c4b7e9a21"
down_revision = "d9e0f1a2b3c4"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "kudos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("giver_id", sa.String(), sa.ForeignKey("user.id"), nullable=False),
        sa.Column("receiver_id", sa.String(), sa.ForeignKey("user.id"), nullable=False),
        sa.Column(
            "game_id", sa.BigInteger(), sa.ForeignKey("game.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reported_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("giver_id", "receiver_id", "game_id", name="uq_kudos_giver_game"),
    )
    op.create_index("ix_kudos_giver_id", "kudos", ["giver_id"])
    op.create_index("ix_kudos_receiver_id", "kudos", ["receiver_id"])


def downgrade():
    op.drop_index("ix_kudos_receiver_id", table_name="kudos")
    op.drop_index("ix_kudos_giver_id", table_name="kudos")
    op.drop_table("kudos")

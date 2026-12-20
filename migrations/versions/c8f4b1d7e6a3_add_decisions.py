"""Add the admins' decisions and their votes

Revision ID: c8f4b1d7e6a3
Revises: b7e3a9c5d2f8
Create Date: 2026-12-20 20:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "c8f4b1d7e6a3"
down_revision = "b7e3a9c5d2f8"
branch_labels = None
depends_on = None


def _user(name):
    """A nullable reference to a user, emptied when the account is deleted."""
    return sa.Column(
        name, sa.String(), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )


def upgrade():
    op.create_table(
        "decision",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("link", sa.String(), nullable=True),
        _user("created_by_id"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("majority", sa.String(16), nullable=False),
        sa.Column("closes_early", sa.Boolean(), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outcome", sa.String(16), nullable=True),
        sa.Column("channel_id", sa.String(), nullable=True),
        sa.Column("message_id", sa.String(), nullable=True),
    )
    op.create_table(
        "decision_vote",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "decision_id",
            sa.Integer(),
            sa.ForeignKey("decision.id", ondelete="CASCADE"),
            nullable=False,
        ),
        _user("user_id"),
        sa.Column("choice", sa.String(8), nullable=False),
        sa.UniqueConstraint("decision_id", "user_id", name="uq_decision_vote_decision_user"),
    )


def downgrade():
    op.drop_table("decision_vote")
    op.drop_table("decision")

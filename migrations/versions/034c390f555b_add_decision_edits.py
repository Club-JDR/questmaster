"""The admins' edits of their decisions: who, when, why, what changed, the votes corrected

Revision ID: 034c390f555b
Revises: f8b2d4a6c1e3
Create Date: 2026-12-28 18:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "034c390f555b"
down_revision = "f8b2d4a6c1e3"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "decision_edit",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "decision_id",
            sa.Integer(),
            sa.ForeignKey("decision.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id", sa.String(), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("reset_votes", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "changes", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")
        ),
    )
    op.create_index("ix_decision_edit_decision_id", "decision_edit", ["decision_id"])
    op.create_table(
        "decision_edit_vote",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "edit_id",
            sa.Integer(),
            sa.ForeignKey("decision_edit.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id", sa.String(), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("before", sa.String(8), nullable=True),
        sa.Column("after", sa.String(8), nullable=True),
    )


def downgrade():
    op.drop_table("decision_edit_vote")
    op.drop_index("ix_decision_edit_decision_id", table_name="decision_edit")
    op.drop_table("decision_edit")

"""The milestones of the admins' projects, and what the morning's check keeps of their posts:
when someone last wrote there, when the bot last asked whether a project goes on

Revision ID: b4d6f8a1c3e5
Revises: a3c5e7b9d1f2
Create Date: 2026-12-22 14:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "b4d6f8a1c3e5"
down_revision = "a3c5e7b9d1f2"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("project", sa.Column("last_message_at", sa.DateTime(timezone=True)))
    op.add_column("project", sa.Column("idle_reminded_at", sa.DateTime(timezone=True)))
    op.create_table(
        "project_milestone",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "project_id",
            sa.Integer(),
            sa.ForeignKey("project.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column(
            "lead_id", sa.String(), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "done_by_id",
            sa.String(),
            sa.ForeignKey("user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("soon_reminded", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("late_reminded", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_project_milestone_project_id", "project_milestone", ["project_id"])


def downgrade():
    op.drop_index("ix_project_milestone_project_id", table_name="project_milestone")
    op.drop_table("project_milestone")
    op.drop_column("project", "idle_reminded_at")
    op.drop_column("project", "last_message_at")

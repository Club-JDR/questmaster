"""The requests for the admins' opinion on their projects (pour info, consultation, validation),
and their answers

Revision ID: c5e7a9b2d4f6
Revises: b4d6f8a1c3e5
Create Date: 2026-12-22 18:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "c5e7a9b2d4f6"
down_revision = "b4d6f8a1c3e5"
branch_labels = None
depends_on = None


def _user(name: str) -> sa.Column:
    return sa.Column(name, sa.String(), sa.ForeignKey("user.id", ondelete="SET NULL"))


def upgrade():
    op.create_table(
        "project_validation",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "project_id",
            sa.Integer(),
            sa.ForeignKey("project.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(16), nullable=False, server_default="validation"),
        sa.Column("recap", sa.Text(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=True),
        _user("asked_by_id"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        _user("closed_by_id"),
        sa.Column("conclusion", sa.Text(), nullable=True),
        sa.Column("message_id", sa.String(), nullable=True),
        sa.Column("reminded", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("majority", sa.String(16), nullable=True),
        sa.Column("closes_early", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("outcome", sa.String(16), nullable=True),
    )
    op.create_index("ix_project_validation_project_id", "project_validation", ["project_id"])
    op.create_table(
        "project_validation_answer",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "validation_id",
            sa.Integer(),
            sa.ForeignKey("project_validation.id", ondelete="CASCADE"),
            nullable=False,
        ),
        _user("user_id"),
        sa.Column("choice", sa.String(16), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "validation_id", "user_id", name="uq_project_validation_answer_validation_user"
        ),
    )


def downgrade():
    op.drop_table("project_validation_answer")
    op.drop_index("ix_project_validation_project_id", table_name="project_validation")
    op.drop_table("project_validation")

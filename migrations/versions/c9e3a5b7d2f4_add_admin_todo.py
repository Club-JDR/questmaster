"""Keep the admins' todo: tasks, subtasks and their log

Revision ID: c9e3a5b7d2f4
Revises: b8d2f4a6c1e3
Create Date: 2026-12-19 12:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "c9e3a5b7d2f4"
down_revision = "b8d2f4a6c1e3"
branch_labels = None
depends_on = None


def _user(name):
    """A nullable reference to a user, emptied when the account is deleted."""
    return sa.Column(
        name, sa.String(), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )


def _todo():
    """A child row's reference to its task, deleted with it."""
    return sa.Column(
        "todo_id", sa.Integer(), sa.ForeignKey("todo.id", ondelete="CASCADE"), nullable=False
    )


def upgrade():
    op.create_table(
        "todo",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("source", sa.String(16), server_default="manual", nullable=False),
        sa.Column("due_on", sa.Date(), nullable=True),
        _user("created_by_id"),
        _user("assignee_id"),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        _user("done_by_id"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reminded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("channel_id", sa.String(), nullable=True),
        sa.Column("message_id", sa.String(), nullable=True),
    )
    op.create_index("ix_todo_done_at", "todo", ["done_at"])
    op.create_table(
        "todo_step",
        sa.Column("id", sa.Integer(), primary_key=True),
        _todo(),
        sa.Column("label", sa.String(), nullable=False),
        sa.Column("done", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_index("ix_todo_step_todo_id", "todo_step", ["todo_id"])
    op.create_table(
        "todo_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        _todo(),
        _user("user_id"),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_todo_log_todo_id", "todo_log", ["todo_id"])


def downgrade():
    op.drop_table("todo_log")
    op.drop_table("todo_step")
    op.drop_table("todo")

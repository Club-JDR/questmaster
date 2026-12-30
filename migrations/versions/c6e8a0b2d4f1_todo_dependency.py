"""A project's task may wait on others of its project

« Après… » in a task's form: it is not posted in #admin-todo nor recalled before the tasks it
waits on are all done.

Revision ID: c6e8a0b2d4f1
Revises: b3d5f7a9c2e4
Create Date: 2026-12-30 18:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "c6e8a0b2d4f1"
down_revision = "b3d5f7a9c2e4"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "todo_dependency",
        sa.Column("todo_id", sa.Integer(), nullable=False),
        sa.Column("blocker_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["todo_id"], ["todo.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["blocker_id"], ["todo.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("todo_id", "blocker_id"),
    )
    op.create_index("ix_todo_dependency_blocker_id", "todo_dependency", ["blocker_id"])


def downgrade():
    op.drop_index("ix_todo_dependency_blocker_id", table_name="todo_dependency")
    op.drop_table("todo_dependency")

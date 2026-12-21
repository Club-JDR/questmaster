"""A task of the todo serves one of the admins' projects

Revision ID: d6f8b1c3e5a7
Revises: c5e7a9b2d4f6
Create Date: 2026-12-21 22:30:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "d6f8b1c3e5a7"
down_revision = "c5e7a9b2d4f6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("todo", sa.Column("project_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_todo_project_id", "todo", "project", ["project_id"], ["id"], ondelete="SET NULL"
    )
    op.create_index("ix_todo_project_id", "todo", ["project_id"])


def downgrade():
    op.drop_index("ix_todo_project_id", table_name="todo")
    op.drop_constraint("fk_todo_project_id", "todo", type_="foreignkey")
    op.drop_column("todo", "project_id")

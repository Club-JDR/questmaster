"""An admins' project starts under way: the status « Idée » is gone

Nothing told an idea from a project under way but its tag, which nobody would remember to
change: the ideas become projects under way, and a new project starts so.

Revision ID: 7b2d4f6a8c1e
Revises: 5a7c9e1b3d6f
Create Date: 2026-12-28 23:00:00.000000

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "7b2d4f6a8c1e"
down_revision = "5a7c9e1b3d6f"
branch_labels = None
depends_on = None


def upgrade():
    """Turns the ideas into projects under way, the new projects' default."""
    op.execute("UPDATE project SET status = 'active' WHERE status = 'idea'")
    op.alter_column("project", "status", server_default="active")


def downgrade():
    """Gives back the default « Idée »; the former ideas stay under way."""
    op.alter_column("project", "status", server_default="idea")

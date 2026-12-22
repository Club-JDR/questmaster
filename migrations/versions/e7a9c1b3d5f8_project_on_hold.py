"""An admins' project put on hold says what it waits for; its deadline becomes a milestone

A project « En attente » (the paused status) keeps the reason it was put on hold. Its deadline
is no longer a field of its own: each one becomes a milestone « Échéance » of that day. The
« Pour info » requests become lines of the project's log (``informed``), as the « Informer »
button now writes them.

Revision ID: e7a9c1b3d5f8
Revises: d6f8b1c3e5a7
Create Date: 2026-12-22 20:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "e7a9c1b3d5f8"
down_revision = "d6f8b1c3e5a7"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("project", sa.Column("waiting_for", sa.String(), nullable=True))
    # Not twice the same: a downgrade gives back to each project its last milestone's day.
    op.execute(
        "INSERT INTO project_milestone (project_id, title, due_on, created_at, soon_reminded, "
        "late_reminded) SELECT id, 'Échéance', due_on, now(), false, false FROM project "
        "WHERE due_on IS NOT NULL AND NOT EXISTS (SELECT 1 FROM project_milestone m "
        "WHERE m.project_id = project.id AND m.due_on = project.due_on)"
    )
    op.drop_column("project", "due_on")
    op.execute(
        "INSERT INTO project_log (project_id, user_id, action, detail, created_at) "
        "SELECT project_id, asked_by_id, 'informed', recap, created_at FROM project_validation "
        "WHERE kind = 'info'"
    )
    op.execute("DELETE FROM project_validation WHERE kind = 'info'")


def downgrade():
    op.add_column("project", sa.Column("due_on", sa.Date(), nullable=True))
    op.execute(
        "UPDATE project SET due_on = (SELECT max(due_on) FROM project_milestone "
        "WHERE project_milestone.project_id = project.id)"
    )
    op.drop_column("project", "waiting_for")

"""The steps of an admins' project become tasks of the todo; its deadline is its own again

Each milestone becomes a task linked to its project: its title, day (the task's deadline), person
in charge (who took the task) and, once checked, who checked it and when. The milestone
« Échéance » of a project's last day becomes the project's deadline, which the bot recalls in
its post as it did the milestone; the tasks are recalled in the admins' channel, as any task.
The tasks made so have no message there yet: their first change posts one.

Revision ID: 5a7c9e1b3d6f
Revises: 034c390f555b
Create Date: 2026-12-28 20:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "5a7c9e1b3d6f"
down_revision = "034c390f555b"
branch_labels = None
depends_on = None

_DEADLINE = "Échéance"


def _project_columns(bind) -> None:
    """Adds the project's deadline and its reminders' flags.

    A database built by ``create_all`` from an older model may still hold the ``due_on`` that
    e7a9c1b3d5f8 dropped: kept, but emptied, the « Échéance » milestone being the deadline.
    """
    if "due_on" in {column["name"] for column in sa.inspect(bind).get_columns("project")}:
        op.execute("UPDATE project SET due_on = NULL")
    else:
        op.add_column("project", sa.Column("due_on", sa.Date(), nullable=True))
    for name in ("due_soon_reminded", "due_late_reminded"):
        op.add_column(
            "project",
            sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.false()),
        )


def _milestones_to_tasks(bind) -> None:
    """Each milestone but a project's deadline becomes a task, logged as made and as done."""
    milestones = bind.execute(
        sa.text(
            "SELECT m.project_id, m.title, m.due_on, m.lead_id, m.done_at, m.done_by_id, "
            "m.created_at FROM project_milestone m JOIN project p ON p.id = m.project_id "
            "WHERE NOT (m.title = :deadline AND m.due_on = p.due_on) ORDER BY m.id"
        ),
        {"deadline": _DEADLINE},
    ).all()
    for row in milestones:
        link = f'[{{"kind": "project", "url": "/admin/projets/?projet={row.project_id}"}}]'
        todo_id = bind.execute(
            sa.text(
                "INSERT INTO todo (title, source, links, due_on, assignee_id, done_at, "
                "done_by_id, created_at, changed_at, project_id) VALUES (:title, 'manual', "
                "CAST(:links AS json), :due_on, :lead_id, :done_at, :done_by_id, :created_at, "
                ":changed_at, :project_id) RETURNING id"
            ),
            {
                "title": row.title,
                "links": link,
                "due_on": row.due_on,
                "lead_id": row.lead_id,
                "done_at": row.done_at,
                "done_by_id": row.done_by_id,
                "created_at": row.created_at,
                "changed_at": row.done_at or row.created_at,
                "project_id": row.project_id,
            },
        ).scalar_one()
        logs = [(None, "created", row.created_at)]
        if row.done_at:
            logs.append((row.done_by_id, "finished", row.done_at))
        for user_id, action, at in logs:
            bind.execute(
                sa.text(
                    "INSERT INTO todo_log (todo_id, user_id, action, created_at) "
                    "VALUES (:todo_id, :user_id, :action, :at)"
                ),
                {"todo_id": todo_id, "user_id": user_id, "action": action, "at": at},
            )


def upgrade():
    bind = op.get_bind()
    _project_columns(bind)
    bind.execute(
        sa.text(
            "UPDATE project SET due_on = d.due_on, due_soon_reminded = d.soon_reminded, "
            "due_late_reminded = d.late_reminded FROM (SELECT DISTINCT ON (project_id) "
            "project_id, due_on, soon_reminded, late_reminded FROM project_milestone "
            "WHERE title = :deadline ORDER BY project_id, due_on DESC) d "
            "WHERE d.project_id = project.id"
        ),
        {"deadline": _DEADLINE},
    )
    _milestones_to_tasks(bind)
    op.drop_index("ix_project_milestone_project_id", table_name="project_milestone")
    op.drop_table("project_milestone")


def downgrade():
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
    # A project's dated tasks become its milestones again, its deadline the « Échéance » one;
    # its tasks without a day stay in the todo.
    op.execute(
        "INSERT INTO project_milestone (project_id, title, due_on, lead_id, done_at, done_by_id, "
        "created_at) SELECT project_id, left(title, 100), due_on, assignee_id, done_at, "
        "done_by_id, created_at FROM todo WHERE project_id IS NOT NULL AND due_on IS NOT NULL "
        "ORDER BY id"
    )
    op.execute("DELETE FROM todo WHERE project_id IS NOT NULL AND due_on IS NOT NULL")
    op.execute(
        "INSERT INTO project_milestone (project_id, title, due_on, created_at, soon_reminded, "
        f"late_reminded) SELECT id, '{_DEADLINE}', due_on, now(), due_soon_reminded, "
        "due_late_reminded FROM project WHERE due_on IS NOT NULL"
    )
    for name in ("due_late_reminded", "due_soon_reminded", "due_on"):
        op.drop_column("project", name)

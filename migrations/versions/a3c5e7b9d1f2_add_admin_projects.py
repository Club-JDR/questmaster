"""The admins' projects, one per post of their forum, with their types (the forum's tags), the
admins interested and the log; and who QuestMaster last saw holding the admin role

Revision ID: a3c5e7b9d1f2
Revises: f2b6d8a4c1e9
Create Date: 2026-12-22 10:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "a3c5e7b9d1f2"
down_revision = "f2b6d8a4c1e9"
branch_labels = None
depends_on = None

#: The types the admins start with; they edit them on the projects' page.
_KINDS = ("Événement", "Partenariat", "Communication", "Outil", "Vie du club")


def upgrade():
    op.add_column(
        "user",
        sa.Column("admin_seen", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    kinds = op.create_table(
        "project_kind",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False, unique=True),
        sa.Column("tag_id", sa.String(), nullable=True),
    )
    op.bulk_insert(kinds, [{"name": name} for name in _KINDS])
    op.create_table(
        "project",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column(
            "kind_id",
            sa.Integer(),
            sa.ForeignKey("project_kind.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", sa.String(16), nullable=False, server_default="idea"),
        sa.Column("lead_id", sa.String(), sa.ForeignKey("user.id", ondelete="SET NULL")),
        sa.Column("due_on", sa.Date(), nullable=True),
        sa.Column("idle_days", sa.Integer(), nullable=False, server_default="21"),
        sa.Column("opening", sa.Text(), nullable=True),
        sa.Column("end_note", sa.Text(), nullable=True),
        sa.Column("created_by_id", sa.String(), sa.ForeignKey("user.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("post_id", sa.String(), nullable=True, unique=True),
    )
    op.create_index("ix_project_status", "project", ["status"])
    op.create_table(
        "project_interest",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "project_id",
            sa.Integer(),
            sa.ForeignKey("project.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id", sa.String(), sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.UniqueConstraint("project_id", "user_id", name="uq_project_interest_project_user"),
    )
    op.create_table(
        "project_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "project_id",
            sa.Integer(),
            sa.ForeignKey("project.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", sa.String(), sa.ForeignKey("user.id", ondelete="SET NULL")),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_project_log_project_id", "project_log", ["project_id"])


def downgrade():
    op.drop_index("ix_project_log_project_id", table_name="project_log")
    op.drop_table("project_log")
    op.drop_table("project_interest")
    op.drop_index("ix_project_status", table_name="project")
    op.drop_table("project")
    op.drop_table("project_kind")
    op.drop_column("user", "admin_seen")

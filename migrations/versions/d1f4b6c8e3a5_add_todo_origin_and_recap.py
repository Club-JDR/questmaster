"""Admin todo: where a task comes from, the reply to a member, and the yearly recap

Revision ID: d1f4b6c8e3a5
Revises: c9e3a5b7d2f4
Create Date: 2026-12-19 15:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "d1f4b6c8e3a5"
down_revision = "c9e3a5b7d2f4"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("todo", sa.Column("links", sa.JSON(), server_default="[]", nullable=False))
    op.add_column("todo", sa.Column("origin_channel_id", sa.String(), nullable=True))
    op.add_column("todo", sa.Column("origin_message_id", sa.String(), nullable=True))
    op.add_column("todo", sa.Column("origin_author", sa.String(), nullable=True))
    op.add_column("todo", sa.Column("reply", sa.JSON(), nullable=True))
    op.create_unique_constraint("todo_origin_message_id_key", "todo", ["origin_message_id"])
    op.create_table(
        "todo_reply_setting",
        sa.Column(
            "user_id",
            sa.String(),
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("gif_url", sa.String(), nullable=True),
    )
    op.create_table(
        "todo_recap",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column(
            "user_id", sa.String(), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("count", sa.Integer(), nullable=False),
    )
    op.create_index("ix_todo_recap_month", "todo_recap", ["month"])


def downgrade():
    op.drop_table("todo_recap")
    op.drop_table("todo_reply_setting")
    op.drop_constraint("todo_origin_message_id_key", "todo", type_="unique")
    for name in ("reply", "origin_author", "origin_message_id", "origin_channel_id", "links"):
        op.drop_column("todo", name)

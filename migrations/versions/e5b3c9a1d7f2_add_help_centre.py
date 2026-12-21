"""Add the help centre: its articles, the unanswered searches, the FAQ channel's messages

Revision ID: e5b3c9a1d7f2
Revises: d2a7c5e9f1b4
Create Date: 2026-12-20 23:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "e5b3c9a1d7f2"
down_revision = "d2a7c5e9f1b4"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "help_article",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("source", sa.String(length=10), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("summary", sa.Text(), server_default="", nullable=False),
        sa.Column("body_md", sa.Text(), server_default="", nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("audience", sa.String(length=10), server_default="all", nullable=False),
        sa.Column("link_path", sa.String(), nullable=True),
        sa.Column("related", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("wordings", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("extra_wordings", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("featured", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.Column("published", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("discord", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("search_main", sa.Text(), server_default="", nullable=False),
        sa.Column("search_text", sa.Text(), server_default="", nullable=False),
        sa.Column("helpful", sa.Integer(), server_default="0", nullable=False),
        sa.Column("unhelpful", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_help_article_source", "help_article", ["source"])
    op.create_table(
        "help_unanswered_search",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("query", sa.String(), nullable=False),
        sa.Column("example", sa.String(), nullable=False),
        sa.Column("count", sa.Integer(), server_default="1", nullable=False),
        sa.Column("last_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("query"),
    )
    op.create_index(
        "ix_help_unanswered_search_last_at", "help_unanswered_search", ["last_at"]
    )
    op.create_table(
        "help_discord_message",
        sa.Column("position", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("channel_id", sa.String(), nullable=False),
        sa.Column("message_id", sa.String(), nullable=False),
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("position"),
    )


def downgrade():
    op.drop_table("help_discord_message")
    op.drop_index("ix_help_unanswered_search_last_at", table_name="help_unanswered_search")
    op.drop_table("help_unanswered_search")
    op.drop_index("ix_help_article_source", table_name="help_article")
    op.drop_table("help_article")

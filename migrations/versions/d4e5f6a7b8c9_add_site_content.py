"""Add public site content tables (media, page, post, redirect)

Content of the Club JDR public site (club-jdr.fr), edited from the QuestMaster
admin and rendered by the public site app:

- ``media``: admin-only media library (images, PDF documents);
- ``page``: editable static pages with SEO metadata;
- ``post``: news articles with SEO metadata, cover image and scheduling;
- ``redirect``: 301/302 redirections (WordPress permalinks, slug changes).

Statuses are plain strings guarded by CHECK constraints (no PostgreSQL enum),
so new values only need a constraint swap.

Revision ID: d4e5f6a7b8c9
Revises: f0453966f7c6
Create Date: 2026-11-09 12:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "d4e5f6a7b8c9"
down_revision = "f0453966f7c6"
branch_labels = None
depends_on = None


def _seo_columns():
    """Columns shared by page and post (SeoMixin)."""
    return [
        sa.Column("seo_title", sa.String(), nullable=True),
        sa.Column("meta_description", sa.String(), nullable=True),
        sa.Column("focus_keyphrase", sa.String(), nullable=True),
        sa.Column("noindex", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("seo_score", sa.SmallInteger(), nullable=True),
        sa.Column("og_image_media_id", sa.Integer(), nullable=True),
    ]


def upgrade():
    op.create_table(
        "media",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("uuid", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("original_name", sa.String(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("mime", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False, server_default="image"),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("alt_text", sa.String(), nullable=True),
        sa.Column("is_decorative", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("uploaded_by_id", sa.String(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("kind IN ('image', 'document')", name="ck_media_kind"),
        sa.ForeignKeyConstraint(["uploaded_by_id"], ["user.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("uuid"),
        sa.UniqueConstraint("path"),
    )
    op.create_index("ix_media_created_at", "media", ["created_at"])

    op.create_table(
        "page",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("body_md", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(), nullable=False, server_default="draft"),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("show_in_menu", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("menu_label", sa.String(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("updated_by_id", sa.String(), nullable=True),
        *_seo_columns(),
        sa.CheckConstraint("status IN ('draft', 'published')", name="ck_page_status"),
        sa.ForeignKeyConstraint(["updated_by_id"], ["user.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["og_image_media_id"], ["media.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("slug"),
    )

    op.create_table(
        "post",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("excerpt", sa.Text(), nullable=True),
        sa.Column("body_md", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(), nullable=False, server_default="draft"),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cover_media_id", sa.Integer(), nullable=True),
        sa.Column("author_id", sa.String(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("updated_by_id", sa.String(), nullable=True),
        *_seo_columns(),
        sa.CheckConstraint("status IN ('draft', 'published')", name="ck_post_status"),
        sa.ForeignKeyConstraint(["cover_media_id"], ["media.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["author_id"], ["user.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_id"], ["user.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["og_image_media_id"], ["media.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_post_status_published_at", "post", ["status", "published_at"])

    op.create_table(
        "redirect",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_path", sa.String(), nullable=False),
        sa.Column("target_url", sa.String(), nullable=False),
        sa.Column("status_code", sa.SmallInteger(), nullable=False, server_default="301"),
        sa.Column("hits", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_hit_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("status_code IN (301, 302)", name="ck_redirect_status_code"),
        sa.UniqueConstraint("source_path"),
    )


def downgrade():
    op.drop_table("redirect")
    op.drop_index("ix_post_status_published_at", table_name="post")
    op.drop_table("post")
    op.drop_table("page")
    op.drop_index("ix_media_created_at", table_name="media")
    op.drop_table("media")

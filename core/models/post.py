"""Post model for news articles of the public site."""

from datetime import datetime, timezone

from config.constants import CONTENT_STATUS_DRAFT, CONTENT_STATUSES
from core.extensions import db
from core.models.base import SerializableMixin
from core.models.seo import SeoMixin


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Post(db.Model, SerializableMixin, SeoMixin):
    """A news article ("actualité") of the public site.

    A post is publicly visible once its status is ``published`` and its
    ``published_at`` is in the past, so a future date schedules it.

    Attributes:
        id: Primary key.
        slug: Unique URL segment (``/actualites/<slug>``).
        title: Article title, rendered as its ``<h1>``.
        excerpt: Short summary for listings (and default meta description).
        body_md: Article content in Markdown.
        status: ``draft`` or ``published``.
        published_at: Publication date (future date = scheduled).
        cover_media_id: Optional cover image (FK to ``media``).
        author_id: Discord ID of the author (FK to ``user``).
        created_at: Creation timestamp.
        updated_at: Last modification timestamp.
        updated_by_id: Discord ID of the last editor (FK to ``user``).
        cover: The cover image.
        author: The author.
        updated_by: The last editor.
    """

    __tablename__ = "post"

    _exclude_fields = []
    _relationship_fields = ["cover", "author", "updated_by", "og_image"]

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(), nullable=False, unique=True)
    title = db.Column(db.String(), nullable=False)
    excerpt = db.Column(db.Text, nullable=True)
    body_md = db.Column(db.Text, nullable=False, default="", server_default="")
    status = db.Column(
        db.String(),
        nullable=False,
        default=CONTENT_STATUS_DRAFT,
        server_default=CONTENT_STATUS_DRAFT,
    )
    published_at = db.Column(db.DateTime(timezone=True), nullable=True)
    cover_media_id = db.Column(
        db.Integer, db.ForeignKey("media.id", ondelete="SET NULL"), nullable=True
    )
    author_id = db.Column(
        db.String(), db.ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
    updated_by_id = db.Column(
        db.String(), db.ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )

    cover = db.relationship("Media", foreign_keys=[cover_media_id])
    author = db.relationship("User", foreign_keys=[author_id])
    updated_by = db.relationship("User", foreign_keys=[updated_by_id])

    __table_args__ = (
        db.CheckConstraint(
            "status IN ({})".format(", ".join(f"'{s}'" for s in CONTENT_STATUSES)),
            name="ck_post_status",
        ),
        db.Index("ix_post_status_published_at", "status", "published_at"),
    )

    @classmethod
    def from_dict(cls, data):
        return cls(
            id=data.get("id"),
            slug=data.get("slug"),
            title=data.get("title"),
            excerpt=data.get("excerpt"),
            body_md=data.get("body_md", ""),
            status=data.get("status", CONTENT_STATUS_DRAFT),
            published_at=data.get("published_at"),
            cover_media_id=data.get("cover_media_id"),
            author_id=data.get("author_id"),
            seo_title=data.get("seo_title"),
            meta_description=data.get("meta_description"),
            focus_keyphrase=data.get("focus_keyphrase"),
            noindex=data.get("noindex", False),
            seo_score=data.get("seo_score"),
            og_image_media_id=data.get("og_image_media_id"),
            updated_by_id=data.get("updated_by_id"),
        )

    def __repr__(self):
        return f"<Post id={self.id} slug={self.slug!r} status={self.status}>"

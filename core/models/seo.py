"""SEO metadata mixin shared by public site content (pages, posts)."""

from sqlalchemy.orm import declared_attr

from core.extensions import db


class SeoMixin:
    """Search-engine and social-sharing metadata for a piece of public content.

    Length guidance (title ≤ 60, description ≤ 160 characters) is advisory and
    enforced by the content service, not by the database.

    Attributes:
        seo_title: Title used in ``<title>`` and social cards; falls back to
            the content title when empty.
        meta_description: ``<meta name="description">`` text; falls back to an
            excerpt when empty.
        focus_keyphrase: Main keyphrase the live SEO analysis checks against.
        noindex: Ask search engines not to index this content.
        seo_score: Last live SEO analysis score (0-100), for admin listings.
        seo_checked_at: When that score was computed (the save it came with).
        og_image_media_id: Optional sharing image (FK to ``media``).
        og_image: The sharing image.
    """

    seo_title = db.Column(db.String(), nullable=True)
    meta_description = db.Column(db.String(), nullable=True)
    focus_keyphrase = db.Column(db.String(), nullable=True)
    noindex = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    seo_score = db.Column(db.SmallInteger, nullable=True)
    seo_checked_at = db.Column(db.DateTime(timezone=True), nullable=True)

    @declared_attr
    def og_image_media_id(cls):
        """Foreign key to the optional sharing image."""
        return db.Column(db.Integer, db.ForeignKey("media.id", ondelete="SET NULL"), nullable=True)

    @declared_attr
    def og_image(cls):
        """Relationship to the optional sharing image."""
        return db.relationship("Media", foreign_keys=f"{cls.__name__}.og_image_media_id")

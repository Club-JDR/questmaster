"""Page model for editable static pages of the public site."""

from datetime import datetime, timezone

from config.constants import CONTENT_STATUS_DRAFT, CONTENT_STATUSES
from core.extensions import db
from core.models.base import SerializableMixin
from core.models.seo import SeoMixin


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Page(db.Model, SerializableMixin, SeoMixin):
    """An editable static page of the public site (e.g. "Le club", "FAQ").

    Attributes:
        id: Primary key.
        slug: Unique URL segment (``/le-club``).
        title: Page title, rendered as its ``<h1>``.
        body_md: Page content in Markdown.
        status: ``draft`` or ``published``.
        position: Ordering in the site menu (ascending).
        show_in_menu: Whether the page is listed in the site navigation.
        menu_label: Optional shorter label for the navigation (defaults to title).
        created_at: Creation timestamp.
        updated_at: Last modification timestamp.
        updated_by_id: Discord ID of the last editor (FK to ``user``).
        updated_by: The last editor.
    """

    __tablename__ = "page"

    _exclude_fields = []
    _relationship_fields = ["updated_by", "og_image"]

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(), nullable=False, unique=True)
    title = db.Column(db.String(), nullable=False)
    body_md = db.Column(db.Text, nullable=False, default="", server_default="")
    status = db.Column(
        db.String(),
        nullable=False,
        default=CONTENT_STATUS_DRAFT,
        server_default=CONTENT_STATUS_DRAFT,
    )
    position = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    show_in_menu = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    menu_label = db.Column(db.String(), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
    updated_by_id = db.Column(
        db.String(), db.ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )

    updated_by = db.relationship("User", foreign_keys=[updated_by_id])

    __table_args__ = (
        db.CheckConstraint(
            "status IN ({})".format(", ".join(f"'{s}'" for s in CONTENT_STATUSES)),
            name="ck_page_status",
        ),
    )

    @classmethod
    def from_dict(cls, data):
        return cls(
            id=data.get("id"),
            slug=data.get("slug"),
            title=data.get("title"),
            body_md=data.get("body_md", ""),
            status=data.get("status", CONTENT_STATUS_DRAFT),
            position=data.get("position", 0),
            show_in_menu=data.get("show_in_menu", False),
            menu_label=data.get("menu_label"),
            seo_title=data.get("seo_title"),
            meta_description=data.get("meta_description"),
            focus_keyphrase=data.get("focus_keyphrase"),
            noindex=data.get("noindex", False),
            seo_score=data.get("seo_score"),
            og_image_media_id=data.get("og_image_media_id"),
            updated_by_id=data.get("updated_by_id"),
        )

    def __repr__(self):
        return f"<Page id={self.id} slug={self.slug!r} status={self.status}>"

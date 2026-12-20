"""PostTemplate model: what a news article starts from."""

from core.extensions import db
from core.models.base import SerializableMixin


class PostTemplate(db.Model, SerializableMixin):
    """What an article of a kind starts from: its texts, images and SEO fields, to copy.

    Its texts hold placeholders (``POST_TEMPLATE_WORDS``, ``POST_TEMPLATE_BLOCKS``), replaced
    when an article is made from it: changing a template never changes an article.

    Attributes:
        id: Primary key.
        name: What it is for, for the editors.
        title: The article's title.
        excerpt: Its excerpt.
        body_md: Its content in Markdown.
        cover_media_id: Its cover image (FK to ``media``).
        seo_title: Its SEO title.
        meta_description: Its meta description.
        focus_keyphrase: Its focus keyphrase.
        og_image_media_id: Its sharing image (FK to ``media``).
        announce: Whether the article is to be announced on Discord.
        monthly: Whether the monthly news' draft is made from it (one template at most).
    """

    __tablename__ = "post_template"

    _exclude_fields = []
    _relationship_fields = []

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(), nullable=False, unique=True)
    title = db.Column(db.String(), nullable=False)
    excerpt = db.Column(db.Text, nullable=True)
    body_md = db.Column(db.Text, nullable=False, default="", server_default="")
    cover_media_id = db.Column(
        db.Integer, db.ForeignKey("media.id", ondelete="SET NULL"), nullable=True
    )
    seo_title = db.Column(db.String(), nullable=True)
    meta_description = db.Column(db.String(), nullable=True)
    focus_keyphrase = db.Column(db.String(), nullable=True)
    og_image_media_id = db.Column(
        db.Integer, db.ForeignKey("media.id", ondelete="SET NULL"), nullable=True
    )
    announce = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    monthly = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())

    def __repr__(self):
        return f"<PostTemplate id={self.id} name={self.name!r}>"

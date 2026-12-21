"""Help centre models: an article, the searches left unanswered, the FAQ's Discord messages."""

from datetime import datetime, timezone

from config.constants import HELP_AUDIENCE_ALL
from core.extensions import db
from core.models.base import SerializableMixin


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class HelpArticle(db.Model, SerializableMixin):
    """An answer of the help centre: one of the club's FAQ, or a page of the user guide.

    A guide article is copied from its file at each deploy: its texts are read-only here. The
    admins' search settings (``extra_wordings``, ``featured``) are kept apart, for every source.

    Attributes:
        id: Primary key.
        slug: Its address, ``/aide/<slug>/``.
        source: ``faq`` (written in QuestMaster), ``guide`` (a file of the repository) or
            ``rules`` (an article of the published rules, copied at each publication).
        title: The question it answers.
        summary: The short answer (Markdown), shown in the Discord channel.
        body_md: The detail (Markdown), behind « Réponse » on Discord.
        category: Its group, in the help centre and on Discord.
        audience: Who it is mostly for (one of ``HELP_AUDIENCES``).
        link_path: The QuestMaster page where it is done, if any.
        related: Slugs of related articles.
        wordings: Other wordings of the question (a guide's come from its file).
        extra_wordings: Those the admins add (kept by a deploy).
        featured: Whether it is put forward when nothing is typed.
        position: Its order in its category.
        published: Whether members read it (the guide's always are).
        discord: Whether it goes to the Discord FAQ channel (FAQ only).
        search_main: Title and wordings, without accents, for the search (weighs most).
        search_text: Short answer, detail and category, without accents.
        helpful: « Oui » answers to « Cette réponse vous a-t-elle aidé ? ».
        unhelpful: « Non » answers.
        updated_at: Last change.
    """

    __tablename__ = "help_article"

    _exclude_fields = ["search_main", "search_text"]
    _relationship_fields = []

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(), nullable=False, unique=True)
    source = db.Column(db.String(10), nullable=False, index=True)
    title = db.Column(db.String(), nullable=False)
    summary = db.Column(db.Text, nullable=False, default="", server_default="")
    body_md = db.Column(db.Text, nullable=False, default="", server_default="")
    category = db.Column(db.String(), nullable=False)
    audience = db.Column(
        db.String(10), nullable=False, default=HELP_AUDIENCE_ALL, server_default=HELP_AUDIENCE_ALL
    )
    link_path = db.Column(db.String(), nullable=True)
    related = db.Column(db.JSON, nullable=False, default=list, server_default="[]")
    wordings = db.Column(db.JSON, nullable=False, default=list, server_default="[]")
    extra_wordings = db.Column(db.JSON, nullable=False, default=list, server_default="[]")
    featured = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    position = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    published = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    discord = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    search_main = db.Column(db.Text, nullable=False, default="", server_default="")
    search_text = db.Column(db.Text, nullable=False, default="", server_default="")
    helpful = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    unhelpful = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    def __repr__(self):
        return f"<HelpArticle id={self.id} slug={self.slug!r}>"


class HelpUnansweredSearch(db.Model, SerializableMixin):
    """A question the help centre found nothing for, without who asked it.

    Attributes:
        id: Primary key.
        query: The question, without accents nor case (one row each).
        example: The last wording typed.
        count: Times it was asked.
        last_at: When it was last asked.
    """

    __tablename__ = "help_unanswered_search"

    _exclude_fields = []
    _relationship_fields = []

    id = db.Column(db.Integer, primary_key=True)
    query = db.Column(db.String(), nullable=False, unique=True)
    example = db.Column(db.String(), nullable=False)
    count = db.Column(db.Integer, nullable=False, default=1, server_default="1")
    last_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow, index=True)

    def __repr__(self):
        return f"<HelpUnansweredSearch id={self.id} count={self.count}>"


class HelpDiscordMessage(db.Model, SerializableMixin):
    """One of the bot's messages in the Discord FAQ channel, edited in place.

    Attributes:
        position: Its place in the channel (0: the contents, then the questions).
        channel_id: The channel.
        message_id: The message.
        digest: A hash of what it shows, so that an unchanged message is not edited.
    """

    __tablename__ = "help_discord_message"

    _exclude_fields = []
    _relationship_fields = []

    position = db.Column(db.Integer, primary_key=True, autoincrement=False)
    channel_id = db.Column(db.String(), nullable=False)
    message_id = db.Column(db.String(), nullable=False)
    digest = db.Column(db.String(64), nullable=False)

    def __repr__(self):
        return f"<HelpDiscordMessage position={self.position} message={self.message_id}>"

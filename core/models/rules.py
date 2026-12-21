"""The club's rules: the articles being written, their published versions, their Discord messages."""

from datetime import datetime, timezone

from core.extensions import db
from core.models.base import SerializableMixin


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class RuleArticle(db.Model, SerializableMixin):
    """An article of the rules as the admins write it: the draft, published as a version.

    Attributes:
        id: Stable across versions, so that a sanction or an acceptance can name it.
        document: Which rules (``RULES_DOCUMENTS``: general, GM).
        position: Its place, which gives its number.
        emoji: Shown before its title (optional).
        title: Its title, without its number.
        summary: The short version shown in the channel (optional: else the full text).
        body_md: The full text (Markdown), which prevails.
        breaches: Its sanctions table: each breach of it (``id``, ``label``) and its successive
            sanctions (``steps``: ``level`` of ``SANCTION_LEVELS``, ``detail``).
        updated_at: Last change.
    """

    __tablename__ = "rule_article"

    _exclude_fields = []
    _relationship_fields = []

    id = db.Column(db.Integer, primary_key=True)
    document = db.Column(db.String(10), nullable=False, index=True)
    position = db.Column(db.Integer, nullable=False, server_default="0")
    emoji = db.Column(db.String(), nullable=False, server_default="")
    title = db.Column(db.String(), nullable=False)
    summary = db.Column(db.Text(), nullable=False, server_default="")
    body_md = db.Column(db.Text(), nullable=False)
    breaches = db.Column(db.JSON, nullable=False, default=list, server_default="[]")
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    def snapshot(self) -> dict:
        """What a version keeps of the article.

        Returns:
            Its id, emoji, title, short version, full text and sanctions table.
        """
        return {
            "id": self.id,
            "emoji": self.emoji,
            "title": self.title,
            "summary": self.summary,
            "body_md": self.body_md,
            "breaches": self.breaches,
        }

    def __repr__(self):
        return f"<RuleArticle {self.document} id={self.id} position={self.position}>"


class RuleVersion(db.Model, SerializableMixin):
    """A published version of a document: its articles as they were, in their order.

    Attributes:
        id: Primary key.
        document: Which rules.
        number: 1, 2… per document.
        articles: Each article's ``RuleArticle.snapshot()``, in order (its number is its rank).
        published_at: When.
        published_by_id: Who (kept null once their account is deleted).
        asks_acceptance: Whether members accept it again (the first version always asks).
    """

    __tablename__ = "rule_version"
    __table_args__ = (db.UniqueConstraint("document", "number", name="uq_rule_version_number"),)

    _exclude_fields = []
    _relationship_fields = []

    id = db.Column(db.Integer, primary_key=True)
    document = db.Column(db.String(10), nullable=False)
    number = db.Column(db.Integer, nullable=False)
    articles = db.Column(db.JSON, nullable=False)
    published_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    published_by_id = db.Column(
        db.String(), db.ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    asks_acceptance = db.Column(db.Boolean, nullable=False, server_default=db.true())

    def __repr__(self):
        return f"<RuleVersion {self.document} {self.number}>"


class RuleAcceptance(db.Model, SerializableMixin):
    """A member accepting a version of the rules (on QuestMaster or on Discord).

    The members there when the rules came into QuestMaster were deemed to accept version 1.

    Attributes:
        id: Primary key.
        user_id: Who.
        document: Which rules.
        version_number: The version accepted: it covers the later ones that do not ask again.
        accepted_at: When.
    """

    __tablename__ = "rule_acceptance"
    __table_args__ = (
        db.UniqueConstraint(
            "user_id", "document", "version_number", name="uq_rule_acceptance_version"
        ),
    )

    _exclude_fields = []
    _relationship_fields = []

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.String(), db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document = db.Column(db.String(10), nullable=False)
    version_number = db.Column(db.Integer, nullable=False)
    accepted_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    def __repr__(self):
        return f"<RuleAcceptance {self.user_id} {self.document} {self.version_number}>"


class RulesDiscordMessage(db.Model, SerializableMixin):
    """One of the bot's messages in the rules channel, edited in place.

    Attributes:
        position: Its place in the channel (the general rules, then the GM's).
        channel_id: The channel.
        message_id: The message.
        digest: A hash of what it shows, so that an unchanged message is not edited.
    """

    __tablename__ = "rules_discord_message"

    _exclude_fields = []
    _relationship_fields = []

    position = db.Column(db.Integer, primary_key=True, autoincrement=False)
    channel_id = db.Column(db.String(), nullable=False)
    message_id = db.Column(db.String(), nullable=False)
    digest = db.Column(db.String(64), nullable=False)

    def __repr__(self):
        return f"<RulesDiscordMessage position={self.position} message={self.message_id}>"

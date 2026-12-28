"""Infraction model for the in-app moderation log."""

from datetime import datetime, timezone

from config.constants import INFRACTION_SEVERITY_LABELS, INFRACTION_SEVERITY_REMINDER
from core.extensions import db
from core.models.base import SerializableMixin


class Infraction(db.Model, SerializableMixin):
    """A moderation infraction (warning) issued against a user.

    Preserves the historical Mee6 warning format:
    ``[Article du règlement] - [Raison] [Lien vers le post] - [Détail] -
    [Date] - [Admin]``.

    Attributes:
        id: Primary key.
        user_id: Discord ID of the warned user, kept once their account is deleted.
        rule_article: The article breached, as typed before the rules were in QuestMaster
            (kept read-only for the old infractions).
        rule_version_id: The version of the rules in force when the article was chosen.
        rule_article_id: The article breached, an id of ``rule_version.articles``.
        rule_breach_id: How, a breach of that article's sanctions table (optional).
        severity: Integer severity (0 = note, 1 = reminder, 2 = warning).
        message_link: Optional link to the Discord moderation post (derived from its post
            once it has one; a free link for the old ones).
        moderation_post_id: Its post of the moderation forum, a thread id (None: none).
        post_message_id: The bot's message in that post, reporting the infraction.
        todo_id: The admins' task it came from (None: none, or since purged).
        reason: Free-text detail describing the infraction.
        admin_id: Discord ID of the admin who issued it (FK to ``user``).
        created_at: When the infraction was issued (admin-editable to backfill).
        user: The warned user (None once deleted).
        admin: The admin who issued the infraction.
        rule_version: The version that holds the article breached, as it then read.
        todo: The task it came from.
    """

    __tablename__ = "infraction"

    _exclude_fields = []
    _relationship_fields = ["user", "admin", "rule_version", "todo"]

    id = db.Column(db.Integer, primary_key=True)
    # Not a foreign key: the infraction outlives the account (see core/services/member_purge.py).
    user_id = db.Column(db.String(), nullable=False, index=True)
    rule_article = db.Column(db.String(), nullable=True)
    rule_version_id = db.Column(
        db.Integer, db.ForeignKey("rule_version.id", ondelete="SET NULL"), nullable=True
    )
    # Not a foreign key: the draft's article may be deleted, the version keeps it.
    rule_article_id = db.Column(db.Integer, nullable=True)
    rule_breach_id = db.Column(db.String(16), nullable=True)
    severity = db.Column(
        db.Integer, nullable=False, default=INFRACTION_SEVERITY_REMINDER, server_default="1"
    )
    message_link = db.Column(db.String(), nullable=True)
    moderation_post_id = db.Column(db.String(), nullable=True)
    post_message_id = db.Column(db.String(), nullable=True)
    todo_id = db.Column(
        db.Integer, db.ForeignKey("todo.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reason = db.Column(db.Text, nullable=False)
    admin_id = db.Column(db.String(), db.ForeignKey("user.id"), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user = db.relationship(
        "User",
        primaryjoin="foreign(Infraction.user_id) == User.id",
        viewonly=True,
    )
    admin = db.relationship("User", foreign_keys=[admin_id])
    rule_version = db.relationship("RuleVersion")
    todo = db.relationship("Todo", back_populates="infractions")

    __table_args__ = (db.Index("ix_infraction_created_at", "created_at"),)

    @property
    def severity_label(self) -> str:
        """Return the French label for this infraction's severity."""
        return INFRACTION_SEVERITY_LABELS.get(self.severity, str(self.severity))

    def __repr__(self):
        return f"<Infraction id={self.id} user_id={self.user_id} severity={self.severity}>"

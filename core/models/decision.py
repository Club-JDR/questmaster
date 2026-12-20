"""Decision models: a vote of the admins on Discord, and each one's vote."""

from datetime import datetime, timezone

from core.extensions import db
from core.models.base import SerializableMixin


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Decision(db.Model, SerializableMixin):
    """A question the admins vote on, in one bot message of the decisions' channel.

    Attributes:
        id: Primary key.
        subject: What it is about.
        detail: What is decided if it is adopted.
        link: Address of the message it comes from, if any.
        created_by_id: Who asked (None once their account is deleted).
        created_at: When.
        ends_at: When the vote ends.
        majority: What adopts it, one of ``DECISION_MAJORITIES`` (the setting when asked).
        closes_early: Whether it closes once every admin has voted (the setting when asked).
        closed_at: When it was closed or cancelled (None while open).
        outcome: One of ``DECISION_OUTCOMES`` (None while open).
        channel_id: Discord channel of its message.
        message_id: Discord id of its message (None: not posted yet).
    """

    __tablename__ = "decision"

    _exclude_fields = []
    _relationship_fields = ["votes"]

    id = db.Column(db.Integer, primary_key=True)
    subject = db.Column(db.String(), nullable=False)
    detail = db.Column(db.Text, nullable=False)
    link = db.Column(db.String(), nullable=True)
    created_by_id = db.Column(
        db.String(), db.ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    created_at = db.Column(db.DateTime(timezone=True), default=_utcnow, nullable=False)
    ends_at = db.Column(db.DateTime(timezone=True), nullable=False)
    majority = db.Column(db.String(16), nullable=False)
    closes_early = db.Column(db.Boolean, nullable=False)
    closed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    outcome = db.Column(db.String(16), nullable=True)
    channel_id = db.Column(db.String(), nullable=True)
    message_id = db.Column(db.String(), nullable=True)

    created_by = db.relationship("User", foreign_keys=[created_by_id])
    votes = db.relationship(
        "DecisionVote",
        order_by="DecisionVote.id",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self):
        return f"<Decision id={self.id} subject={self.subject!r}>"


class DecisionVote(db.Model, SerializableMixin):
    """An admin's vote, theirs to change until the end.

    Attributes:
        id: Primary key; also the order.
        decision_id: The decision.
        user_id: Who voted (None once their account is deleted: the vote still counts).
        choice: One of ``DECISION_CHOICES``.
    """

    __tablename__ = "decision_vote"

    _exclude_fields = []
    _relationship_fields = ["user"]

    id = db.Column(db.Integer, primary_key=True)
    decision_id = db.Column(
        db.Integer, db.ForeignKey("decision.id", ondelete="CASCADE"), nullable=False
    )
    user_id = db.Column(db.String(), db.ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    choice = db.Column(db.String(8), nullable=False)

    user = db.relationship("User")

    __table_args__ = (
        db.UniqueConstraint("decision_id", "user_id", name="uq_decision_vote_decision_user"),
    )

    def __repr__(self):
        return f"<DecisionVote decision_id={self.decision_id} choice='{self.choice}'>"

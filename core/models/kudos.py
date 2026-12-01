"""Kudos model: a table-mate's thumbs-up to a member, maybe with a short message.

The same table holds the gratitude letters, written during a campaign.
"""

from datetime import datetime, timezone

from core.extensions import db
from core.models.base import SerializableMixin


class Kudos(db.Model, SerializableMixin):
    """A thumbs-up a member leaves another for a game they played together.

    One per giver, receiver and game. Private: only its receiver (and the
    moderators) and its giver read it. The receiver sees it once as a toast
    (``seen_at``) and may report it to the moderators (``reported_at``), which
    hides its message from them (``hidden_at``).

    A row with a ``campaign_id`` is a gratitude letter instead: no game and no
    thumb, a message always, maybe ``anonymous`` (its giver hidden from its
    receiver, never from the moderators). Its receiver reads it once the
    campaign is delivered, and, in a moderated campaign, once an admin approved
    it (``approved_at``); a rejected one (``rejected_at``) is never delivered.

    Attributes:
        id: Primary key.
        giver_id: Who left it.
        receiver_id: Who it is for.
        game_id: The game it thanks for (null once the game is deleted).
        message: Optional plain text.
        created_at: When it was left.
        seen_at: When the receiver dismissed its toast.
        hidden_at: When a report hid its message from the receiver.
        reported_at: When the receiver reported it.
        campaign_id: The gratitude campaign of a letter (None for a kudos).
        anonymous: Whether a letter hides its giver from its receiver.
        approved_at: When an admin approved a letter (moderated campaigns).
        rejected_at: When an admin rejected a letter (moderated campaigns).
    """

    __tablename__ = "kudos"

    _exclude_fields = []
    _relationship_fields = ["giver", "receiver", "game", "campaign"]

    id = db.Column(db.Integer, primary_key=True)
    giver_id = db.Column(db.String(), db.ForeignKey("user.id"), nullable=False, index=True)
    receiver_id = db.Column(db.String(), db.ForeignKey("user.id"), nullable=False, index=True)
    game_id = db.Column(
        db.BigInteger(), db.ForeignKey("game.id", ondelete="SET NULL"), nullable=True
    )
    message = db.Column(db.Text(), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    seen_at = db.Column(db.DateTime(timezone=True), nullable=True)
    hidden_at = db.Column(db.DateTime(timezone=True), nullable=True)
    reported_at = db.Column(db.DateTime(timezone=True), nullable=True)
    campaign_id = db.Column(
        db.Integer(),
        db.ForeignKey("gratitude_campaign.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    anonymous = db.Column(db.Boolean, default=False, server_default=db.false(), nullable=False)
    approved_at = db.Column(db.DateTime(timezone=True), nullable=True)
    rejected_at = db.Column(db.DateTime(timezone=True), nullable=True)

    giver = db.relationship("User", foreign_keys=[giver_id])
    receiver = db.relationship("User", foreign_keys=[receiver_id])
    game = db.relationship("Game", passive_deletes=True)
    campaign = db.relationship("GratitudeCampaign", back_populates="letters")

    __table_args__ = (
        db.UniqueConstraint("giver_id", "receiver_id", "game_id", name="uq_kudos_giver_game"),
        db.UniqueConstraint(
            "giver_id", "receiver_id", "campaign_id", name="uq_kudos_giver_campaign"
        ),
    )

    @property
    def is_letter(self) -> bool:
        """Whether this is a gratitude letter rather than a kudos."""
        return self.campaign_id is not None

    def __repr__(self):
        return f"<Kudos id={self.id} giver_id={self.giver_id} receiver_id={self.receiver_id}>"

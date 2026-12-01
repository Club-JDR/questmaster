"""Gratitude campaign model: a time when members write each other kind letters."""

from datetime import datetime, timezone

from core.extensions import db
from core.models.base import SerializableMixin


class GratitudeCampaign(db.Model, SerializableMixin):
    """A campaign of gratitude letters (« Lettres de gratitude 2027 », Valentine's Day…).

    Members write letters to each other between ``opens_at`` and ``closes_at``;
    the letters are delivered all at once at ``delivers_at`` (``delivered_at``
    records it). In a moderated campaign, only the letters an admin approved are
    delivered, the gap between closing and delivery leaving them the time. A
    letter is a ``Kudos`` row with this campaign and no game.

    Attributes:
        id: Primary key.
        name: Unique name, the heading the letters are shown under.
        emoji: Optional emoji shown with the name.
        color: Optional RGB integer, the band's colour (as a special event's).
        intro: Optional plain text shown on the campaign's page.
        opens_at: When writing opens.
        closes_at: When writing closes.
        delivers_at: When the letters are delivered (at or after ``closes_at``).
        moderated: Whether an admin approves each letter before it is delivered.
        allow_anonymous: Whether a letter may hide its writer from its receiver.
        max_letters: Most letters a member may write (None: no limit; one per receiver
            either way). 1 for a Valentine's Day.
        delivered_at: When the letters were delivered (None until then).
        created_at: When the campaign was created.
    """

    __tablename__ = "gratitude_campaign"

    _exclude_fields = []
    _relationship_fields = ["letters"]

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(), unique=True, nullable=False)
    emoji = db.Column(db.String(), nullable=True)
    color = db.Column(db.Integer, nullable=True)
    intro = db.Column(db.Text(), nullable=True)
    opens_at = db.Column(db.DateTime(timezone=True), nullable=False)
    closes_at = db.Column(db.DateTime(timezone=True), nullable=False)
    delivers_at = db.Column(db.DateTime(timezone=True), nullable=False)
    moderated = db.Column(db.Boolean, default=True, nullable=False)
    allow_anonymous = db.Column(db.Boolean, default=True, nullable=False)
    max_letters = db.Column(db.Integer, nullable=True)
    delivered_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    letters = db.relationship("Kudos", back_populates="campaign", passive_deletes=True)

    def __repr__(self):
        return f"<GratitudeCampaign id={self.id} name={self.name!r}>"

"""Vtt model for virtual tabletop platforms."""

from core.extensions import db
from core.models.base import SerializableMixin


class Vtt(db.Model, SerializableMixin):
    """A virtual tabletop platform (e.g. Foundry VTT, Roll20).

    Attributes:
        id: Primary key.
        name: Unique VTT name.
        icon: Path or URL to the VTT icon.
        icon_media_id: Optional icon from the media library (FK to ``media``).
    """

    __tablename__ = "vtt"

    _exclude_fields = []
    _relationship_fields = ["games_vtt"]

    id = db.Column(db.BigInteger, primary_key=True)
    name = db.Column(db.String(), nullable=False, unique=True)
    icon = db.Column(db.String(), nullable=True)
    # Icon picked from the admin media library; when set, ``icon`` holds its
    # public URL so every existing consumer (templates, Discord embeds) keeps
    # working unchanged.
    icon_media_id = db.Column(
        db.Integer, db.ForeignKey("media.id", ondelete="SET NULL"), nullable=True
    )

    games_vtt = db.relationship("Game", backref="vtt")

    @staticmethod
    def get_vtts():
        """Return a list of all Vtts, ordered by name."""
        return Vtt.query.order_by("name").all()

    @classmethod
    def from_dict(cls, data):
        """Create a Vtt instance from a Python dict."""
        return cls(
            id=data.get("id"),
            name=data.get("name"),
            icon=data.get("icon"),
        )

    def update_from_dict(self, data):
        """Update the Vtt instance from a dict (in place)."""
        super().update_from_dict(data)
        return self

    def __repr__(self):
        return f"<Vtt id={self.id} name='{self.name}' icon='{self.icon}'>"

    def __eq__(self, other):
        if not isinstance(other, Vtt):
            return NotImplemented
        return (self.id, self.name, self.icon) == (other.id, other.name, other.icon)

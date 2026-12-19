"""Game model representing a tabletop RPG announcement."""

import sqlalchemy.dialects.postgresql as pg
from marshmallow import Schema, fields, validate
from marshmallow import ValidationError as MarshmallowValidationError
from sqlalchemy import Enum, orm
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.mutable import MutableDict

from config.constants import (
    AMBIENCES,
    GAME_CHAR,
    GAME_FREQUENCIES,
    GAME_STATUS,
    GAME_TYPES,
    GAME_XP,
    MAX_SLUG_LENGTH,
    RESTRICTIONS,
)
from core.exceptions import ValidationError
from core.extensions import db


class _ClassificationSchema(Schema):
    """Validates a game's classification ratings (each axis scored 0-2)."""

    action = fields.Integer(required=True, strict=True, validate=validate.Range(min=0, max=2))
    investigation = fields.Integer(
        required=True, strict=True, validate=validate.Range(min=0, max=2)
    )
    interaction = fields.Integer(required=True, strict=True, validate=validate.Range(min=0, max=2))
    horror = fields.Integer(required=True, strict=True, validate=validate.Range(min=0, max=2))


CLASSIFICATION_SCHEMA = _ClassificationSchema()

players_table = db.Table(
    "game_players",
    db.Column("game_id", db.ForeignKey("game.id"), primary_key=True),
    db.Column("player_id", db.ForeignKey("user.id"), primary_key=True, index=True),
)


class Game(db.Model):
    """
    Represents a tabletop RPG game (oneshot or campaign).
    """

    __tablename__ = "game"
    __table_args__ = (
        # Game lists filter on the status and sort by date; a GM's lists filter on gm_id.
        db.Index("ix_game_status_date", "status", "date"),
        db.Index("ix_game_gm_date", "gm_id", "date"),
        db.Index("ix_game_system_id", "system_id"),
        db.Index("ix_game_special_event_id", "special_event_id"),
    )
    COLORS = {"oneshot": 0x198754, "campaign": 0x0D6EFD}

    id = db.Column(db.BigInteger(), primary_key=True)
    slug = db.Column(db.String(), unique=True, index=True)
    name = db.Column(db.String(), nullable=False)
    type = db.Column("type", Enum(*GAME_TYPES, name="game_type_enum"), nullable=False)
    length = db.Column(db.String(), nullable=False)
    gm_id = db.Column(db.String(), db.ForeignKey("user.id"), nullable=False)
    gm = db.relationship("User", back_populates="games_gm", foreign_keys=[gm_id])
    system_id = db.Column(db.Integer(), db.ForeignKey("system.id"), nullable=False)
    vtt_id = db.Column(db.Integer(), db.ForeignKey("vtt.id"), nullable=True)
    description = db.Column(db.Text(), nullable=False)
    restriction = db.Column(
        "restriction", Enum(*RESTRICTIONS, name="restriction_enum"), nullable=False
    )
    restriction_tags = db.Column(db.String())
    party_size = db.Column(db.Integer(), nullable=False, default=4)
    party_selection = db.Column(db.Boolean(), nullable=False, default=False)
    # Applicants after which a party-selection game closes by itself (None: no limit).
    candidate_limit = db.Column(db.Integer(), nullable=True)
    players = db.relationship("User", secondary=players_table, backref="games")
    xp = db.Column("experience", Enum(*GAME_XP, name="game_xp_enum"), default="all")
    date = db.Column(db.DateTime(timezone=True), nullable=False)
    session_length = db.Column(db.DECIMAL(3, 1), nullable=False)
    frequency = db.Column("frequency", Enum(*GAME_FREQUENCIES, name="game_frequency_enum"))
    characters = db.Column("characters", Enum(*GAME_CHAR, name="game_char_enum"))
    classification = db.Column(MutableDict.as_mutable(JSONB))
    ambience = db.Column(pg.ARRAY(Enum(*AMBIENCES, name="game_ambience_enum")))
    complement = db.Column(db.Text())
    img = db.Column(db.String())
    sessions = db.relationship("GameSession", backref="game")
    channel = db.Column(db.String())
    msg_id = db.Column(db.String())
    role = db.Column(db.String())
    status = db.Column(
        "status",
        Enum(*GAME_STATUS, name="game_status_enum"),
        nullable=False,
        server_default="draft",
    )
    special_event_id = db.Column(db.Integer, db.ForeignKey("special_event.id"), nullable=True)
    special_event = db.relationship("SpecialEvent", back_populates="games")
    trophies_awarded = db.Column(
        db.Boolean(), nullable=False, default=False, server_default="false"
    )
    open_to_viewers = db.Column(
        db.Boolean(), nullable=False, default=False, server_default="false"
    )
    # A paused campaign (set: since when): no reminders, whatever its status.
    paused_at = db.Column(db.DateTime(timezone=True), nullable=True)
    # The day it resumes by itself (None: until someone resumes it).
    paused_until = db.Column(db.Date(), nullable=True)
    # The channel's message telling the pause, with its button.
    pause_msg_id = db.Column(db.String(), nullable=True)

    @orm.validates("classification")
    def validate_classification(self, key, value):
        """Validate the classification JSON against the expected schema."""
        try:
            if value:
                CLASSIFICATION_SCHEMA.load(value)
            return value
        except MarshmallowValidationError:
            raise ValidationError(
                "Invalid classification format.",
                field="classification",
                details={"value": value},
            )

    @orm.validates("party_size")
    def validate_party_size(self, key, value):
        """Ensure party size is at least one."""
        if int(value) < 1:
            raise ValidationError(
                "Number of players must be at least one.",
                field="party_size",
                details={"value": value},
            )
        return value

    @orm.validates("slug")
    def validate_slug(self, key, value):
        """Ensure the slug stays short enough for its derived Discord names.

        The channel is named after the slug and the player role after "PJ_<slug>";
        both must fit Discord's 100-char name limit. GameService.generate_slug()
        already bounds generated slugs, but this catches any other write path
        (e.g. a direct admin edit) before it reaches Discord.
        """
        if value and len(value) > MAX_SLUG_LENGTH:
            raise ValidationError(
                f"Slug must be at most {MAX_SLUG_LENGTH} characters "
                "(Discord role/channel name limit).",
                field="slug",
                details={"value": value, "length": len(value)},
            )
        return value

    def _serialize_relation(self, obj):
        """Helper to serialize a single related object."""
        if obj and hasattr(obj, "to_dict"):
            return obj.to_dict()
        return None

    def _serialize_relation_list(self, objects):
        """Helper to serialize a list of related objects."""
        return [obj.to_dict() for obj in objects if hasattr(obj, "to_dict")]

    def _add_relationships_to_dict(self, data):
        """Add relationship data to the dictionary (the GM and players as public users)."""
        gm = getattr(self, "gm", None)
        data["gm"] = gm.to_public_dict() if gm is not None else None
        data["system"] = self._serialize_relation(getattr(self, "system", None))
        data["vtt"] = self._serialize_relation(getattr(self, "vtt", None))
        data["players"] = [player.to_public_dict() for player in getattr(self, "players", [])]
        data["sessions"] = self._serialize_relation_list(getattr(self, "sessions", []))
        data["special_event"] = self._serialize_relation(getattr(self, "special_event", None))
        # No ``events``: a game's activity (reports included) is its GM's and the admins'
        # (``GET /games/<slug>/events/``), not of everyone the game is serialised for.

    def to_dict(self, include_relationships: bool = False):
        """
        Serialize the Game instance into a Python dict.

        Args:
            include_relationships: If True, includes nested objects
                (gm, system, vtt, players, sessions). If False, only
                includes IDs.
        """
        data = {
            "id": self.id,
            "slug": self.slug,
            "name": self.name,
            "type": self.type,
            "length": self.length,
            "gm_id": self.gm_id,
            "system_id": self.system_id,
            "vtt_id": self.vtt_id,
            "description": self.description,
            "restriction": self.restriction,
            "restriction_tags": self.restriction_tags,
            "party_size": self.party_size,
            "party_selection": self.party_selection,
            "candidate_limit": self.candidate_limit,
            "xp": self.xp,
            "date": self.date.isoformat() if self.date else None,
            "session_length": (float(self.session_length) if self.session_length else None),
            "frequency": self.frequency,
            "characters": self.characters,
            "classification": self.classification,
            "ambience": list(self.ambience) if self.ambience else None,
            "complement": self.complement,
            "img": self.img,
            "channel": self.channel,
            "msg_id": self.msg_id,
            "role": self.role,
            "status": self.status,
            "special_event_id": self.special_event_id,
            "trophies_awarded": self.trophies_awarded,
            "open_to_viewers": self.open_to_viewers,
            "paused_at": self.paused_at.isoformat() if self.paused_at else None,
            "paused_until": self.paused_until.isoformat() if self.paused_until else None,
        }

        if include_relationships:
            self._add_relationships_to_dict(data)
        else:
            data["player_ids"] = [p.id for p in self.players]

        return data

    def update_from_dict(self, data):
        """
        Update the Game instance from a dict (in place).
        Protected fields (id, slug) are excluded from updates.
        Relationships must be handled separately.
        """
        from decimal import Decimal

        from core.utils.timezone import parse_wall_clock_datetime

        # Fields that should not be updated via this method
        protected_fields = {"id", "slug"}

        for key, value in data.items():
            if key in protected_fields:
                continue
            if hasattr(self, key) and key not in [
                "gm",
                "players",
                "sessions",
                "system",
                "vtt",
                "special_event",
            ]:
                # Handle special conversions. Naive/offset-less date strings are
                # treated as Europe/Paris wall-clock time, matching form input
                # (this is the admin panel's raw field editor's write path).
                if key == "date" and isinstance(value, str):
                    value = parse_wall_clock_datetime(value)
                elif (
                    key == "session_length"
                    and value is not None
                    and not isinstance(value, Decimal)
                ):
                    value = Decimal(str(value))

                setattr(self, key, value)
        return self

    def __repr__(self):
        return (
            f"<Game id={self.id} slug='{self.slug}' name='{self.name}' "
            f"type='{self.type}' status='{self.status}'>"
        )

    def __eq__(self, other):
        if not isinstance(other, Game):
            return NotImplemented
        return (
            self.id == other.id
            and self.slug == other.slug
            and self.name == other.name
            and self.type == other.type
            and self.status == other.status
        )

    def __ne__(self, other):
        result = self.__eq__(other)
        if result is NotImplemented:
            return NotImplemented
        return not result

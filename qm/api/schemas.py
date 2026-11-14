"""Marshmallow schemas for validating API request bodies."""

from flask import request
from marshmallow import EXCLUDE, Schema, fields, validate
from marshmallow import ValidationError as MarshmallowValidationError

from config.constants import (
    AMBIENCES,
    GAME_CHAR,
    GAME_FREQUENCIES,
    GAME_TYPES,
    GAME_XP,
    RESTRICTIONS,
)
from core.exceptions import ValidationError


class GameSchema(Schema):
    """Validate the editable fields of a game.

    Used for both creation (full body) and updates (``partial=True``).
    The output uses clean field names (``system_id``, ``classification``
    as an object, ``ambience`` as a list); the view layer maps these onto
    the form-shaped dict that :class:`~core.services.game.GameService`
    consumes.
    """

    class Meta:
        """Ignore unknown keys (e.g. client-only fields)."""

        unknown = EXCLUDE

    name = fields.String(required=True, validate=validate.Length(min=1, max=255))
    type = fields.String(required=True, validate=validate.OneOf(GAME_TYPES))
    special_event_id = fields.Integer(allow_none=True)
    system_id = fields.Integer(required=True)
    vtt_id = fields.Integer(allow_none=True)
    description = fields.String(required=True, validate=validate.Length(min=1))
    restriction = fields.String(required=True, validate=validate.OneOf(RESTRICTIONS))
    restriction_tags = fields.String(allow_none=True)
    party_size = fields.Integer(required=True, validate=validate.Range(min=1))
    party_selection = fields.Boolean(load_default=False)
    open_to_viewers = fields.Boolean(load_default=False)
    xp = fields.String(required=True, validate=validate.OneOf(GAME_XP))
    date = fields.DateTime(required=True)
    length = fields.String(required=True, validate=validate.Length(min=1))
    session_length = fields.Decimal(required=True, places=1, validate=validate.Range(min=0))
    frequency = fields.String(allow_none=True, validate=validate.OneOf(GAME_FREQUENCIES))
    characters = fields.String(required=True, validate=validate.OneOf(GAME_CHAR))
    classification = fields.Dict(keys=fields.String(), values=fields.Integer(), load_default=dict)
    ambience = fields.List(fields.String(validate=validate.OneOf(AMBIENCES)), load_default=list)
    complement = fields.String(allow_none=True)
    img = fields.String(allow_none=True)


game_schema = GameSchema()


class SessionSchema(Schema):
    """Validate a game session's times (``POST`` full body, ``PATCH`` partial).

    Offset-less datetimes are Europe/Paris wall-clock time; an explicit offset
    is honoured (``to_utc`` in the view).
    """

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    start = fields.DateTime(required=True)
    end = fields.DateTime(required=True)


class PublishSchema(Schema):
    """Options of ``POST /games/<slug>/publish/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    silent = fields.Boolean(load_default=False)
    allow_past_date = fields.Boolean(load_default=False)


class ArchiveSchema(Schema):
    """Options of ``POST /games/<slug>/archive/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    award_trophies = fields.Boolean(load_default=True)


class GameDefaultsSchema(Schema):
    """A GM's game-form defaults (``PUT /users/me/preferences/``).

    Shape checks only: ``UserService.update_game_defaults`` applies the
    whitelist and per-field validation (an invalid value is cleared).
    """

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    type = fields.String(allow_none=True)
    system_id = fields.Integer(allow_none=True)
    vtt_id = fields.Integer(allow_none=True)
    session_length = fields.Float(allow_none=True)
    party_size = fields.Integer(allow_none=True)
    party_selection = fields.Boolean(allow_none=True)
    xp = fields.String(allow_none=True)
    characters = fields.String(allow_none=True)
    ambience = fields.List(fields.String(), allow_none=True)
    description = fields.String(allow_none=True)
    complement = fields.String(allow_none=True)


class PreferencesSchema(Schema):
    """Body of ``PUT /users/me/preferences/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    game_defaults = fields.Nested(GameDefaultsSchema, required=True)


session_schema = SessionSchema()
publish_schema = PublishSchema()
archive_schema = ArchiveSchema()
preferences_schema = PreferencesSchema()


def load_json_body(schema: Schema, *, partial: bool = False, optional: bool = False) -> dict:
    """Validate the request's JSON body against a schema.

    Args:
        schema: Marshmallow schema instance.
        partial: Allow a subset of the required fields (``PATCH``).
        optional: Accept a missing/empty body as ``{}`` (options-only endpoints).

    Returns:
        The validated data.

    Raises:
        ValidationError: If the body is not JSON or fails validation (per-field
            messages in ``details.fields``).
    """
    payload = request.get_json(silent=True)
    if payload is None:
        if not optional:
            raise ValidationError("Request body must be valid JSON.")
        payload = {}
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.")
    try:
        return schema.load(payload, partial=partial)
    except MarshmallowValidationError as err:
        raise ValidationError("Invalid request body.", details={"fields": err.messages})

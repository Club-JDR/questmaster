"""Marshmallow schemas for validating API request bodies."""

from datetime import timezone

from flask import request
from marshmallow import EXCLUDE, Schema, fields, post_load, validate, validates_schema
from marshmallow import ValidationError as MarshmallowValidationError

from config.constants import (
    ALERT_MESSAGE_MAX_LENGTH,
    ALERT_REASONS,
    AMBIENCES,
    CACHE_TARGET_LABELS,
    CONTENT_STATUS_DRAFT,
    CONTENT_STATUSES,
    GAME_BROADCAST_MAX,
    GAME_CHAR,
    GAME_FREQUENCIES,
    GAME_STATUS,
    GAME_TYPES,
    GAME_XP,
    INFRACTION_SEVERITY_LABELS,
    INFRACTION_SEVERITY_REMINDER,
    MEMBERSHIP_ADMIN_STATUSES,
    PARTY_SIZE_MAX,
    PAYMENT_MANUAL_METHODS,
    PLAYER_PREFERENCE_IDS_MAX,
    REDIRECT_STATUS_CODES,
    RESTRICTIONS,
    SESSION_LENGTH_MAX,
)
from core.exceptions import ValidationError
from core.models.permission_grant import PermissionGrant
from core.permissions import PERMISSION_KEYS
from core.services.home_content import HOME_FIELDS
from core.utils.timezone import to_utc

_PARTY_SIZE = validate.Range(min=1, max=PARTY_SIZE_MAX)
_SESSION_LENGTH = validate.Range(min=0, min_inclusive=False, max=SESSION_LENGTH_MAX)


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
    party_size = fields.Integer(required=True, validate=_PARTY_SIZE)
    party_selection = fields.Boolean(load_default=False)
    candidate_limit = fields.Integer(allow_none=True, validate=_PARTY_SIZE)
    open_to_viewers = fields.Boolean(load_default=False)
    xp = fields.String(required=True, validate=validate.OneOf(GAME_XP))
    date = fields.DateTime(required=True)
    length = fields.String(required=True, validate=validate.Length(min=1))
    session_length = fields.Decimal(required=True, places=1, validate=_SESSION_LENGTH)
    frequency = fields.String(allow_none=True, validate=validate.OneOf(GAME_FREQUENCIES))
    characters = fields.String(required=True, validate=validate.OneOf(GAME_CHAR))
    classification = fields.Dict(keys=fields.String(), values=fields.Integer(), load_default=dict)
    ambience = fields.List(fields.String(validate=validate.OneOf(AMBIENCES)), load_default=list)
    complement = fields.String(allow_none=True)
    img = fields.String(allow_none=True)
    # An option of the update, not a column.
    move_first_session = fields.Boolean()


game_schema = GameSchema()


class SessionSchema(Schema):
    """Validate a game session's times (``POST`` full body, ``PATCH`` partial).

    Offset-less datetimes are Europe/Paris wall-clock time; an explicit offset
    is honoured (``to_utc`` in the view). The end may be given as a typed
    ``duration`` instead (``3h``, ``2h30``: ``core.utils.scheduling``).
    """

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    start = fields.DateTime(required=True)
    end = fields.DateTime()
    duration = fields.String()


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


class PauseSchema(Schema):
    """Options of ``POST /games/<slug>/pause/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    until = fields.Date(load_default=None, allow_none=True)


class GameMessageSchema(Schema):
    """Body of ``POST /games/<slug>/alert/`` and ``/notify/``: a free-text message.

    Emptiness after trimming and a notification's own length limit are the service's.
    """

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    message = fields.String(required=True, validate=validate.Length(max=ALERT_MESSAGE_MAX_LENGTH))


class GameBroadcastSchema(GameMessageSchema):
    """Body of ``POST /admin/games/broadcast/``: a message, and the games to write to."""

    game_ids = fields.List(
        fields.Integer(strict=True),
        required=True,
        validate=validate.Length(min=1, max=GAME_BROADCAST_MAX),
    )
    mention_players = fields.Boolean(load_default=False)


class AlertSchema(GameMessageSchema):
    """Body of ``POST /games/<slug>/alert/``: the message and, optionally, what it is about.

    Whether the person and session belong to the game is the service's.
    """

    reason = fields.String(allow_none=True, validate=validate.OneOf(list(ALERT_REASONS)))
    target_id = fields.String(allow_none=True)
    session_id = fields.Integer(allow_none=True)


class CarryOverSchema(Schema):
    """Body of ``POST /games/<slug>/players/carry-over/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    source_slug = fields.String(required=True, validate=validate.Length(min=1))
    player_ids = fields.List(fields.String(), required=True)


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


class SavedSearchSchema(Schema):
    """Body of ``POST /users/me/saved-searches/`` (lengths checked by the service)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    name = fields.String(required=True)
    query = fields.String(required=True)


class AvailabilityWindowSchema(Schema):
    """A weekday and time window a member can play in (checked by the service)."""

    weekday = fields.Integer(required=True, strict=True)
    start = fields.String(required=True)
    end = fields.String(load_default=None, allow_none=True)


class PlayerPreferencesSchema(Schema):
    """Body of ``PUT /users/me/player-preferences/`` (values checked by the service)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    system_ids = fields.List(
        fields.Integer(strict=True),
        load_default=list,
        validate=validate.Length(max=PLAYER_PREFERENCE_IDS_MAX),
    )
    ambiences = fields.List(fields.String(), load_default=list)
    vtt_ids = fields.List(
        fields.Integer(strict=True),
        load_default=list,
        validate=validate.Length(max=PLAYER_PREFERENCE_IDS_MAX),
    )
    availability = fields.List(fields.Nested(AvailabilityWindowSchema), load_default=list)


class AgeBracketSchema(Schema):
    """Body of ``PUT /users/<id>/age-bracket/`` (the bracket is checked by the service)."""

    bracket = fields.String(required=True)


class OwnAgeBracketSchema(Schema):
    """Body of ``PUT /users/me/age-bracket/`` (the bracket is checked by the service)."""

    bracket = fields.String(required=True, allow_none=True)
    shown = fields.Boolean(required=True)


class ProfileFactsSchema(Schema):
    """Body of ``PUT /users/me/profile-facts/`` (the values are checked by the service)."""

    gender = fields.String(required=True, allow_none=True)
    gender_shown = fields.Boolean(required=True)
    experience = fields.Integer(required=True, allow_none=True, strict=True)
    experience_shown = fields.Boolean(required=True)


class KudosSchema(Schema):
    """Body of ``POST /users/<id>/kudos/`` (the message is checked by the service)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    game_id = fields.Integer(required=True, strict=True)
    message = fields.String(load_default=None, allow_none=True)


class KudosUpdateSchema(Schema):
    """Body of ``PATCH /kudos/<id>/``: the new message (null or empty: a thumb alone)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    message = fields.String(required=True, allow_none=True)


class KudosReportSchema(Schema):
    """Body of ``POST /kudos/<id>/report/``: an optional reason."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    reason = fields.String(load_default=None, allow_none=True)


class SavedSearchUpdateSchema(Schema):
    """Body of ``PATCH /users/me/saved-searches/<id>/``: a key left out is kept."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    name = fields.String()
    query = fields.String()


class SavedSearchOrderSchema(Schema):
    """Body of ``PUT /users/me/saved-searches/order/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    ids = fields.List(fields.String(), required=True)


class TrimmedString(fields.String):
    """A string stripped of surrounding whitespace; blank becomes None when nullable."""

    def _deserialize(self, value, attr, data, **kwargs):
        text = super()._deserialize(value, attr, data, **kwargs).strip()
        return (text or None) if self.allow_none else text

    def _validate(self, value):
        # A blank that cleared a nullable field has nothing left to validate.
        if value is not None:
            super()._validate(value)


def _icon_media_id() -> fields.Integer:
    return fields.Integer(allow_none=True, validate=validate.Range(min=1))


class SystemSchema(Schema):
    """A game system (``POST /systems/`` full body, ``PATCH`` partial).

    ``icon_media_id`` picks an image of the media library and overrides
    ``icon`` (``MediaService.apply_icon_choice``).
    """

    class Meta:
        """Ignore unknown keys (e.g. the read-only ``id``)."""

        unknown = EXCLUDE

    name = TrimmedString(required=True, validate=validate.Length(min=1, max=255))
    icon = TrimmedString(allow_none=True)
    icon_media_id = _icon_media_id()
    description = TrimmedString(allow_none=True)
    reference_url = TrimmedString(allow_none=True)


class VttSchema(Schema):
    """A virtual tabletop (``POST /vtts/`` full body, ``PATCH`` partial)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    name = TrimmedString(required=True, validate=validate.Length(min=1, max=255))
    icon = TrimmedString(allow_none=True)
    icon_media_id = _icon_media_id()


class SpecialEventSchema(Schema):
    """A special event (``POST /special-events/`` full body, ``PATCH`` partial)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    name = TrimmedString(required=True, validate=validate.Length(min=1, max=255))
    emoji = TrimmedString(allow_none=True, validate=validate.Length(max=32))
    color = fields.Integer(allow_none=True, validate=validate.Range(min=0, max=0xFFFFFF))
    active = fields.Boolean(load_default=False)


class GratitudeCampaignSchema(Schema):
    """A gratitude campaign (``POST /gratitude/campaigns/`` full body, ``PATCH`` partial).

    Offset-less dates are Europe/Paris wall clock; their order is the service's check.
    """

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    name = TrimmedString(required=True, validate=validate.Length(min=1, max=255))
    emoji = TrimmedString(allow_none=True, load_default=None, validate=validate.Length(max=32))
    color = fields.Integer(
        allow_none=True, load_default=None, validate=validate.Range(min=0, max=0xFFFFFF)
    )
    intro = fields.String(allow_none=True, load_default=None)
    opens_at = fields.DateTime(required=True)
    closes_at = fields.DateTime(required=True)
    delivers_at = fields.DateTime(required=True)
    moderated = fields.Boolean(load_default=True)
    allow_anonymous = fields.Boolean(load_default=True)
    max_letters = fields.Integer(
        allow_none=True, load_default=None, strict=True, validate=validate.Range(min=1)
    )

    @post_load
    def _utc_dates(self, data, **kwargs):
        for key in ("opens_at", "closes_at", "delivers_at"):
            if data.get(key) is not None:
                data[key] = to_utc(data[key])
        return data


class LetterSchema(Schema):
    """Body of ``POST /gratitude/campaigns/<id>/letters/`` (the text is the service's check)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    receiver_id = fields.String(required=True, validate=validate.Length(min=1, max=32))
    message = fields.String(required=True, allow_none=True)
    anonymous = fields.Boolean(load_default=False)


class LetterUpdateSchema(Schema):
    """Body of ``PATCH /gratitude/letters/<id>/``: the new text, and whether anonymous."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    message = fields.String(required=True, allow_none=True)
    anonymous = fields.Boolean(load_default=False)


class TodoUpdateSchema(Schema):
    """Body of ``PATCH /todos/<id>/`` (the texts' lengths are the service's check)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    title = fields.String(required=True, allow_none=True)
    due_on = fields.Date(allow_none=True, load_default=None)
    # A project's task due after its deadline: move the deadline rather than refuse the day.
    move_deadline = fields.Boolean(load_default=False)
    # A project's task posted in the admins' channel, or kept out of it.
    in_channel = fields.Boolean()
    # The tasks of its project it waits on (« Après… »); absent: unchanged.
    after = fields.List(fields.Integer())


class TodoSchema(TodoUpdateSchema):
    """Body of ``POST /todos/``: with its subtasks, whether the author takes it, its project."""

    steps = fields.List(fields.String(), load_default=list)
    take = fields.Boolean(load_default=False)
    project_id = fields.Integer(allow_none=True, load_default=None)
    in_channel = fields.Boolean(load_default=True)
    after = fields.List(fields.Integer(), load_default=list)


class TodoTemplateSchema(Schema):
    """Body of ``POST``/``PATCH /todo-templates/`` (the values are the service's check)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    name = fields.String(required=True)
    origins = fields.List(fields.String(), required=True)
    keywords = fields.List(fields.String(), load_default=list)
    steps = fields.List(fields.String(), load_default=list)
    button_label = fields.String(allow_none=True, load_default=None)
    button_url = fields.String(allow_none=True, load_default=None)
    enabled = fields.Boolean(load_default=True)


class HelpArticleSchema(Schema):
    """Body of ``POST``/``PATCH /help-articles/`` (the values are the service's check)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    slug = fields.String(allow_none=True)
    title = fields.String()
    summary = fields.String()
    body_md = fields.String(allow_none=True)
    category = fields.String()
    audience = fields.String()
    link_path = fields.String(allow_none=True)
    related = fields.List(fields.String())
    wordings = fields.List(fields.String())
    extra_wordings = fields.List(fields.String())
    featured = fields.Boolean()
    published = fields.Boolean()
    discord = fields.Boolean()


class HelpOrderSchema(Schema):
    """Body of ``PUT /help-articles/order/``: every FAQ article's id, in the new order."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    ids = fields.List(fields.Integer(), required=True)


class HelpBulkSchema(Schema):
    """Body of ``POST /help-articles/bulk/``: FAQ articles, published and/or put forward or not."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    ids = fields.List(fields.Integer(), required=True)
    published = fields.Boolean()
    featured = fields.Boolean()


class RuleSanctionSchema(Schema):
    """A sanction of a breach: its level and an optional detail."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    level = fields.String(required=True)
    detail = fields.String(allow_none=True)


class RuleBreachSchema(Schema):
    """A breach of an article, and its successive sanctions (``id`` for one already there)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    id = fields.String(allow_none=True)
    label = fields.String(required=True)
    steps = fields.List(fields.Nested(RuleSanctionSchema), required=True)


class RuleArticleSchema(Schema):
    """Body of ``POST``/``PATCH`` of a rules article (the values are the service's check)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    emoji = fields.String(allow_none=True)
    title = fields.String()
    summary = fields.String(allow_none=True)
    body_md = fields.String()
    breaches = fields.List(fields.Nested(RuleBreachSchema))


class RulesOrderSchema(Schema):
    """Body of ``PUT /rule-documents/<document>/order/``: every article's id, in order."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    ids = fields.List(fields.Integer(), required=True)


class RulesPublishSchema(Schema):
    """Body of ``POST /rule-documents/<document>/publish/`` (optional)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    ask_acceptance = fields.Boolean(load_default=False)


class HelpSettingsSchema(Schema):
    """Body of ``PUT /help-settings/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    synonyms = fields.String(required=True)


class HelpFeedbackSchema(Schema):
    """Body of ``POST /help/<slug>/feedback/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    helpful = fields.Boolean(required=True)


class TodoTakeSchema(Schema):
    """Body of ``POST /todos/<id>/take/`` (optional)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    take_over = fields.Boolean(load_default=False)


class TodoReplySchema(Schema):
    """The answer to the member's message, in ``POST /todos/<id>/finish/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    text = fields.String(allow_none=True, load_default=None)
    gif = fields.Boolean(load_default=False)


class TodoReplySettingSchema(Schema):
    """Body of ``PUT /todos/reply/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    text = fields.String(allow_none=True, required=True)
    gif_url = fields.String(allow_none=True, required=True)


class TodoFinishSchema(Schema):
    """Body of ``POST /todos/<id>/finish/`` (optional)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    force = fields.Boolean(load_default=False)
    reply = fields.Nested(TodoReplySchema, allow_none=True, load_default=None)


class TodoCommentSchema(Schema):
    """Body of ``POST /todos/<id>/comments/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    message = fields.String(required=True, allow_none=True)


class TodoStepSchema(Schema):
    """Body of ``POST /todos/<id>/steps/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    label = fields.String(required=True, allow_none=True)


class TodoSystemSchema(Schema):
    """Body of ``POST /todos/<id>/system/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    system_id = fields.Integer(required=True)


class TodoStepUpdateSchema(Schema):
    """Body of ``PATCH /todos/<id>/steps/<step_id>/``: ``done`` or ``label``, one of them."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    done = fields.Boolean()
    label = fields.String(allow_none=True)

    @validates_schema
    def _one_change(self, data: dict, **_kwargs) -> None:
        """Either tick or reword, never both nor neither.

        Args:
            data: The loaded body.
            **_kwargs: Marshmallow's options.

        Raises:
            MarshmallowValidationError: Without exactly one of them.
        """
        if len(data.keys() & {"done", "label"}) != 1:
            raise MarshmallowValidationError("Give done or label.", "_schema")


class ProjectUpdateSchema(Schema):
    """Body of ``PATCH /projects/<id>/`` (the values are the service's check)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    title = fields.String(allow_none=True)
    kind_id = fields.Integer(allow_none=True)
    idle_days = fields.Integer(allow_none=True)
    lead_id = fields.String(allow_none=True)
    due_on = fields.Date(allow_none=True)


class ProjectSchema(Schema):
    """Body of ``POST /projects/``: a new project, or a post of the forum brought in."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    title = fields.String(required=True, allow_none=True)
    kind_id = fields.Integer(required=True, allow_none=True)
    due_on = fields.Date(allow_none=True, load_default=None)
    opening = fields.String(allow_none=True, load_default=None)
    idle_days = fields.Integer(allow_none=True, load_default=None)
    lead_id = fields.String(allow_none=True, load_default=None)
    post = fields.String(allow_none=True, load_default=None)


class ProjectValidationSchema(Schema):
    """Body of ``POST /projects/<id>/validations/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    kind = fields.String(allow_none=True, load_default=None)
    recap = fields.String(allow_none=True, load_default=None)
    due_on = fields.Date(allow_none=True, load_default=None)


class ProjectAnswerSchema(Schema):
    """Body of ``PUT /projects/<id>/validations/<id>/answer/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    choice = fields.String(required=True)
    comment = fields.String(allow_none=True, load_default=None)


class ProjectConclusionSchema(Schema):
    """Body of ``POST /projects/<id>/validations/<id>/close/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    conclusion = fields.String(allow_none=True, load_default=None)


class ProjectEndSchema(Schema):
    """Body of ``POST /projects/<id>/finish/``, ``/drop/``, ``/hold/``, ``/resume/`` and
    ``/inform/``: a summary, why, what it waits for, a message, or the news."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    note = fields.String(allow_none=True, load_default=None)


class ProjectFinishSchema(ProjectEndSchema):
    """Body of ``POST /projects/<id>/finish/``: a summary, and whether its open tasks end too."""

    finish_tasks = fields.Boolean(load_default=False)


class DecisionSchema(Schema):
    """Body of ``POST /decisions/`` (the values are the service's check).

    An offset-less end is Europe/Paris wall clock.
    """

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    subject = fields.String(required=True, allow_none=True)
    detail = fields.String(required=True, allow_none=True)
    link = fields.String(allow_none=True, load_default=None)
    ends_at = fields.DateTime(required=True)

    @post_load
    def _utc_end(self, data, **kwargs):
        data["ends_at"] = to_utc(data["ends_at"])
        return data


class DecisionVoteFixSchema(Schema):
    """A voter's choice in ``PUT /decisions/<id>/``."""

    user_id = fields.String(required=True, validate=validate.Length(min=1, max=32))
    choice = fields.String(required=True)


class DecisionChangeSchema(Schema):
    """Body of ``PUT /decisions/<id>/``: what changes (absent or null: as it is).

    Open: the text, the end, ``reset_votes``. Closed: ``votes`` (every known voter, made a
    ``{user_id: choice}`` map) and ``reason`` alone; the service checks which. An offset-less
    end is Europe/Paris wall clock.
    """

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    reason = fields.String(allow_none=True, load_default=None)
    subject = fields.String(allow_none=True, load_default=None)
    detail = fields.String(allow_none=True, load_default=None)
    link = fields.String(allow_none=True, load_default=None)
    ends_at = fields.DateTime(allow_none=True, load_default=None)
    votes = fields.List(fields.Nested(DecisionVoteFixSchema), allow_none=True, load_default=None)
    reset_votes = fields.Boolean(load_default=False)

    @post_load
    def _shape(self, data, **kwargs):
        if data["ends_at"] is not None:
            data["ends_at"] = to_utc(data["ends_at"])
        if data["votes"] is not None:
            data["votes"] = {vote["user_id"]: vote["choice"] for vote in data["votes"]}
        return data


class ProjectInterestSchema(Schema):
    """Body of ``PUT /projects/<id>/interest/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    interested = fields.Boolean(required=True)


class ProjectKindSchema(Schema):
    """Body of ``POST /project-kinds/`` and ``PATCH /project-kinds/<id>/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    name = fields.String(required=True, allow_none=True)


class TrophySchema(Schema):
    """A badge definition (``POST /trophies/`` full body, ``PATCH`` partial)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    name = TrimmedString(required=True, validate=validate.Length(min=1, max=64))
    unique = fields.Boolean(load_default=False)
    icon = TrimmedString(allow_none=True)


class UserTrophySchema(Schema):
    """Body of ``PUT /users/<id>/trophies/<trophy_id>/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    quantity = fields.Integer(required=True, validate=validate.Range(min=1, max=10000))


_DISCORD_ID = validate.Regexp(r"^\d{1,32}$", error="Must be a Discord id (digits).")


class InfractionSchema(Schema):
    """An infraction (``POST /users/<id>/infractions/`` full body, ``PATCH`` partial).

    ``created_at`` backfills the issue date (offset-less = Europe/Paris wall
    clock); omitted, it is now.
    """

    class Meta:
        """Ignore unknown keys (the warned user and moderator are not editable)."""

        unknown = EXCLUDE

    reason = TrimmedString(required=True, validate=validate.Length(min=1))
    severity = fields.Integer(
        load_default=INFRACTION_SEVERITY_REMINDER,
        validate=validate.OneOf(list(INFRACTION_SEVERITY_LABELS)),
    )
    rule_article_id = fields.Integer(allow_none=True)
    rule_breach_id = fields.String(allow_none=True)
    message_link = TrimmedString(allow_none=True, validate=validate.URL(schemes={"https"}))
    moderation_post_id = fields.String(allow_none=True, validate=_DISCORD_ID)
    todo_id = fields.Integer(allow_none=True)
    created_at = fields.DateTime(allow_none=True)


class EmbedSchema(Schema):
    """One embed of an admin Discord message (an embed needs more than a colour)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    title = TrimmedString(allow_none=True, validate=validate.Length(max=256))
    description = TrimmedString(allow_none=True, validate=validate.Length(max=4096))
    color = fields.Integer(allow_none=True, validate=validate.Range(min=0, max=0xFFFFFF))
    footer = TrimmedString(allow_none=True, validate=validate.Length(max=2048))
    image_url = TrimmedString(allow_none=True, validate=validate.URL(schemes={"http", "https"}))


class LinkButtonSchema(Schema):
    """A link button under an admin Discord message."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    label = fields.String(required=True)
    url = fields.String(required=True)


class DiscordMessageSchema(Schema):
    """An admin Discord message (``POST`` and ``PUT /discord/messages/``).

    Content, embeds and buttons are independent; the service requires content
    or at least one embed, and checks the buttons and the channel.
    """

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    channel_id = fields.String(required=True, validate=_DISCORD_ID)
    content = TrimmedString(allow_none=True, validate=validate.Length(max=2000))
    embeds = fields.List(fields.Nested(EmbedSchema), load_default=list)
    buttons = fields.List(fields.Nested(LinkButtonSchema), load_default=list)


class DelegateChannelsSchema(Schema):
    """Body of ``PUT /discord/channels/delegates/``: the delegates' channels, all of them."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    channel_ids = fields.List(
        fields.String(validate=_DISCORD_ID), required=True, validate=validate.Length(max=100)
    )


class OperationalSettingsSchema(Schema):
    """Operational settings (bounds are checked by ``SettingsService``)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    direct_permissions = fields.Boolean()
    role_auto_threshold = fields.Integer()
    dashboard_agenda_limit = fields.Integer()
    dashboard_open_limit = fields.Integer()
    games_per_page = fields.Integer()
    profile_refresh_batch_size = fields.Integer()
    membership_blocking_severity = fields.Integer()
    membership_infraction_window_months = fields.Integer()
    gm_role_mode = fields.String()
    decision_majority = fields.String()
    decision_min_votes = fields.Integer()
    decision_closes_early = fields.Boolean()
    project_reminder_hour = fields.Integer()


class SettingsSchema(Schema):
    """Body of ``PATCH /settings/`` (both parts optional)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    overrides = fields.Dict(keys=fields.String(), values=fields.String(allow_none=True))
    operational = fields.Nested(OperationalSettingsSchema)


class CacheClearSchema(Schema):
    """Body of ``POST /settings/cache/clear/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    target = fields.String(
        load_default="all", validate=validate.OneOf(["all", *CACHE_TARGET_LABELS])
    )


class PermissionGrantSchema(Schema):
    """Body of ``POST /permissions/grants/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    permission_key = fields.String(required=True, validate=validate.OneOf(sorted(PERMISSION_KEYS)))
    subject_type = fields.String(
        required=True, validate=validate.OneOf(PermissionGrant.SUBJECT_TYPES)
    )
    subject_id = fields.String(required=True, validate=_DISCORD_ID)


class CategoryCreateSchema(Schema):
    """Body of ``POST /discord/categories/``."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    type = fields.String(required=True, validate=validate.OneOf(GAME_TYPES))


class CategoryUpdateSchema(Schema):
    """Body of ``PATCH /discord/categories/<id>/`` (a manual correction)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    type = fields.String(validate=validate.OneOf(GAME_TYPES))
    size = fields.Integer(validate=validate.Range(min=0))


class CategorySettingsSchema(Schema):
    """Body of ``PATCH /discord/category-settings/`` (both optional)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    auto_threshold = fields.Integer()
    name_templates = fields.Dict(keys=fields.String(), values=fields.String())


class AdminUserSchema(Schema):
    """Body of ``PATCH /users/<id>/`` (``users.manage``)."""

    class Meta:
        """Ignore unknown keys (roles, username and avatar come from Discord)."""

        unknown = EXCLUDE

    name = TrimmedString(validate=validate.Length(min=1, max=255))
    can_post_games = fields.Boolean()
    not_player_as_of = fields.DateTime(allow_none=True)

    @post_load
    def _naive_utc(self, data, **kwargs):
        # ``not_player_as_of`` is a naive UTC column.
        value = data.get("not_player_as_of")
        if value is not None and value.tzinfo is not None:
            data["not_player_as_of"] = value.astimezone(timezone.utc).replace(tzinfo=None)
        return data


class AdminGameSchema(Schema):
    """Body of ``PATCH /admin/games/<id>/``: raw columns, written as is.

    Unlike ``GameSchema``, no form translation: ``classification`` and
    ``ambience`` are the stored shapes, and the slug, status and Discord ids
    are editable. An offset-less ``date`` is Europe/Paris wall clock.
    """

    class Meta:
        """Ignore unknown keys (relationships, ``id``, ``trophies_awarded``)."""

        unknown = EXCLUDE

    name = TrimmedString(validate=validate.Length(min=1, max=255))
    slug = fields.String(validate=validate.Regexp(r"^[a-z0-9]+(?:-[a-z0-9]+)*$"))
    type = fields.String(validate=validate.OneOf(GAME_TYPES))
    length = TrimmedString(validate=validate.Length(min=1))
    gm_id = fields.String(validate=_DISCORD_ID)
    system_id = fields.Integer()
    vtt_id = fields.Integer(allow_none=True)
    special_event_id = fields.Integer(allow_none=True)
    description = fields.String(validate=validate.Length(min=1))
    restriction = fields.String(validate=validate.OneOf(RESTRICTIONS))
    restriction_tags = TrimmedString(allow_none=True)
    party_size = fields.Integer(validate=_PARTY_SIZE)
    party_selection = fields.Boolean()
    candidate_limit = fields.Integer(allow_none=True, validate=_PARTY_SIZE)
    open_to_viewers = fields.Boolean()
    xp = fields.String(allow_none=True, validate=validate.OneOf(GAME_XP))
    date = fields.DateTime()
    session_length = fields.Decimal(places=1, validate=_SESSION_LENGTH)
    frequency = fields.String(allow_none=True, validate=validate.OneOf(GAME_FREQUENCIES))
    characters = fields.String(allow_none=True, validate=validate.OneOf(GAME_CHAR))
    classification = fields.Dict(keys=fields.String(), values=fields.Integer(), allow_none=True)
    ambience = fields.List(fields.String(validate=validate.OneOf(AMBIENCES)))
    complement = TrimmedString(allow_none=True)
    img = TrimmedString(allow_none=True)
    channel = TrimmedString(allow_none=True)
    msg_id = TrimmedString(allow_none=True)
    role = TrimmedString(allow_none=True)
    status = fields.String(validate=validate.OneOf(GAME_STATUS))

    @post_load
    def _utc_date(self, data, **kwargs):
        if "date" in data:
            data["date"] = to_utc(data["date"])
        return data


class _ContentSchema(Schema):
    """Fields shared by pages and news articles (content + SEO), written as a whole.

    ``ContentService`` validates them together (slug from the title when
    blank, SEO score clamped, images from the media library).
    """

    class Meta:
        """Ignore unknown keys (``id``, ``path``, timestamps…)."""

        unknown = EXCLUDE

    title = TrimmedString(required=True, validate=validate.Length(min=1, max=255))
    slug = TrimmedString(allow_none=True, load_default=None)
    body_md = fields.String(load_default="")
    status = fields.String(
        load_default=CONTENT_STATUS_DRAFT, validate=validate.OneOf(CONTENT_STATUSES)
    )
    seo_title = TrimmedString(allow_none=True, load_default=None)
    meta_description = TrimmedString(allow_none=True, load_default=None)
    focus_keyphrase = TrimmedString(allow_none=True, load_default=None)
    noindex = fields.Boolean(load_default=False)
    seo_score = fields.Integer(allow_none=True, load_default=None)
    og_image_media_id = fields.Integer(allow_none=True, load_default=None)


class PageSchema(_ContentSchema):
    """Body of ``POST /site/pages/`` and ``PUT /site/pages/<id>/``."""

    position = fields.Integer(load_default=0)
    show_in_menu = fields.Boolean(load_default=False)
    menu_label = TrimmedString(allow_none=True, load_default=None)
    parent_id = fields.Integer(allow_none=True, load_default=None)


class PostTemplateSchema(Schema):
    """Body of ``POST /site/post-templates/`` and ``PUT`` (the values are the service's check)."""

    class Meta:
        """Ignore unknown keys (``id``)."""

        unknown = EXCLUDE

    name = fields.String(required=True)
    title = fields.String(required=True, validate=validate.Length(max=255))
    excerpt = fields.String(allow_none=True, load_default=None)
    body_md = fields.String(load_default="")
    cover_media_id = fields.Integer(allow_none=True, load_default=None)
    seo_title = fields.String(allow_none=True, load_default=None)
    meta_description = fields.String(allow_none=True, load_default=None)
    focus_keyphrase = fields.String(allow_none=True, load_default=None)
    og_image_media_id = fields.Integer(allow_none=True, load_default=None)
    announce = fields.Boolean(load_default=False)
    monthly = fields.Boolean(load_default=False)


class PostSchema(_ContentSchema):
    """Body of ``POST /site/posts/`` and ``PUT /site/posts/<id>/``.

    An offset-less ``published_at`` is Europe/Paris wall clock; a future one
    schedules the article.
    """

    excerpt = TrimmedString(allow_none=True, load_default=None)
    published_at = fields.DateTime(allow_none=True, load_default=None)
    cover_media_id = fields.Integer(allow_none=True, load_default=None)
    announce = fields.Boolean(load_default=False)
    announce_channel_id = TrimmedString(allow_none=True, load_default=None)

    @post_load
    def _utc_published_at(self, data, **kwargs):
        if data.get("published_at") is not None:
            data["published_at"] = to_utc(data["published_at"])
        return data


class _SiteHomeBase(Schema):
    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE


#: Body of ``PATCH /site/home/``: any field (limits are checked by ``HomeContentService``).
SiteHomeSchema = _SiteHomeBase.from_dict(
    {name: fields.String(allow_none=True) for name in HOME_FIELDS}, name="SiteHomeSchema"
)


class RedirectSchema(Schema):
    """Body of ``POST /site/redirects/`` (paths are checked by ``ContentService``)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    source_path = fields.String(required=True)
    target_url = fields.String(required=True)
    status_code = fields.Integer(
        load_default=301, validate=validate.OneOf(list(REDIRECT_STATUS_CODES))
    )


class MediaDescriptionSchema(Schema):
    """Body of ``PATCH /media/<id>/`` (the text alternative, as a whole)."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    alt_text = fields.String(load_default="", allow_none=True)
    is_decorative = fields.Boolean(load_default=False)


class MembershipCheckoutSchema(Schema):
    """Body of ``POST /memberships/me/checkout/``: the payer's identity and choices."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    first_name = TrimmedString(required=True, validate=validate.Length(min=1, max=128))
    last_name = TrimmedString(required=True, validate=validate.Length(min=1, max=128))
    email = TrimmedString(required=True, validate=[validate.Email(), validate.Length(max=254)])
    accepts_rules = fields.Boolean(load_default=False)
    donation_cents = fields.Integer(load_default=0)


class ManualMembershipSchema(Schema):
    """Body of ``POST /memberships/``: a membership paid outside HelloAsso."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    season = fields.Integer(required=True, validate=validate.Range(min=2000, max=2100))
    user_id = fields.String(load_default=None, allow_none=True)
    first_name = TrimmedString(required=True, validate=validate.Length(min=1, max=128))
    last_name = TrimmedString(required=True, validate=validate.Length(min=1, max=128))
    email = TrimmedString(required=True, validate=[validate.Email(), validate.Length(max=254)])
    amount_cents = fields.Integer(required=True, validate=validate.Range(min=0))
    donation_cents = fields.Integer(load_default=0, validate=validate.Range(min=0))
    method = fields.String(required=True, validate=validate.OneOf(PAYMENT_MANUAL_METHODS))


class MembershipUpdateSchema(Schema):
    """Body of ``PATCH /memberships/<id>/``: identity corrections, a new status."""

    class Meta:
        """Ignore unknown keys."""

        unknown = EXCLUDE

    first_name = TrimmedString(validate=validate.Length(min=1, max=128))
    last_name = TrimmedString(validate=validate.Length(min=1, max=128))
    email = TrimmedString(validate=[validate.Email(), validate.Length(max=254)])
    status = fields.String(validate=validate.OneOf(MEMBERSHIP_ADMIN_STATUSES))


class MembershipTierSchema(Schema):
    """A season's tier (``POST /membership-tiers/`` full body, ``PATCH`` partial)."""

    class Meta:
        """Ignore unknown keys (the Discord role is the bot's)."""

        unknown = EXCLUDE

    season = fields.Integer(required=True, validate=validate.Range(min=2000, max=2100))
    price_cents = fields.Integer(required=True, validate=validate.Range(min=1))
    label = TrimmedString(validate=validate.Length(min=1, max=128))
    description = fields.String(allow_none=True)
    site_text = fields.String(allow_none=True)
    rules_url = fields.String(allow_none=True)
    is_active = fields.Boolean()


system_schema = SystemSchema()
vtt_schema = VttSchema()
special_event_schema = SpecialEventSchema()
trophy_schema = TrophySchema()
user_trophy_schema = UserTrophySchema()
infraction_schema = InfractionSchema()
discord_message_schema = DiscordMessageSchema()
delegate_channels_schema = DelegateChannelsSchema()
settings_schema = SettingsSchema()
cache_clear_schema = CacheClearSchema()
permission_grant_schema = PermissionGrantSchema()
category_create_schema = CategoryCreateSchema()
category_update_schema = CategoryUpdateSchema()
category_settings_schema = CategorySettingsSchema()
admin_user_schema = AdminUserSchema()
admin_game_schema = AdminGameSchema()
page_schema = PageSchema()
post_schema = PostSchema()
post_template_schema = PostTemplateSchema()
redirect_schema = RedirectSchema()
site_home_schema = SiteHomeSchema()
media_description_schema = MediaDescriptionSchema()
session_schema = SessionSchema()
publish_schema = PublishSchema()
archive_schema = ArchiveSchema()
pause_schema = PauseSchema()
game_message_schema = GameMessageSchema()
game_broadcast_schema = GameBroadcastSchema()
alert_schema = AlertSchema()
carry_over_schema = CarryOverSchema()
preferences_schema = PreferencesSchema()
saved_search_schema = SavedSearchSchema()
saved_search_update_schema = SavedSearchUpdateSchema()
saved_search_order_schema = SavedSearchOrderSchema()
player_preferences_schema = PlayerPreferencesSchema()
age_bracket_schema = AgeBracketSchema()
own_age_bracket_schema = OwnAgeBracketSchema()
profile_facts_schema = ProfileFactsSchema()
kudos_schema = KudosSchema()
kudos_update_schema = KudosUpdateSchema()
kudos_report_schema = KudosReportSchema()
gratitude_campaign_schema = GratitudeCampaignSchema()
letter_schema = LetterSchema()
letter_update_schema = LetterUpdateSchema()
todo_schema = TodoSchema()
project_schema = ProjectSchema()
decision_schema = DecisionSchema()
decision_change_schema = DecisionChangeSchema()
project_update_schema = ProjectUpdateSchema()
project_end_schema = ProjectEndSchema()
project_finish_schema = ProjectFinishSchema()
project_validation_schema = ProjectValidationSchema()
project_answer_schema = ProjectAnswerSchema()
project_conclusion_schema = ProjectConclusionSchema()
project_interest_schema = ProjectInterestSchema()
project_kind_schema = ProjectKindSchema()
todo_update_schema = TodoUpdateSchema()
todo_template_schema = TodoTemplateSchema()
help_article_schema = HelpArticleSchema()
help_order_schema = HelpOrderSchema()
help_bulk_schema = HelpBulkSchema()
rule_article_schema = RuleArticleSchema()
rules_publish_schema = RulesPublishSchema()
rules_order_schema = RulesOrderSchema()
help_settings_schema = HelpSettingsSchema()
help_feedback_schema = HelpFeedbackSchema()
todo_take_schema = TodoTakeSchema()
todo_finish_schema = TodoFinishSchema()
todo_reply_setting_schema = TodoReplySettingSchema()
todo_comment_schema = TodoCommentSchema()
todo_step_schema = TodoStepSchema()
todo_system_schema = TodoSystemSchema()
todo_step_update_schema = TodoStepUpdateSchema()
membership_checkout_schema = MembershipCheckoutSchema()
membership_tier_schema = MembershipTierSchema()
manual_membership_schema = ManualMembershipSchema()
membership_update_schema = MembershipUpdateSchema()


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

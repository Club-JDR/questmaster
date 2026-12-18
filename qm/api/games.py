"""Game endpoints for the QuestMaster API (read + CRUD)."""

from datetime import date, time

from flask import Blueprint, g, jsonify, request
from marshmallow import ValidationError as MarshmallowValidationError

from config.constants import FIT_CRITERIA, GAME_FREQUENCIES
from core.exceptions import UnauthorizedError, ValidationError
from core.services.game import GameService
from core.services.setting import SettingsService
from qm.api.access import can_manage_game, ensure_game_editor, ensure_game_visible
from qm.api.auth import api_login_optional, api_login_required, load_current_user
from qm.api.pagination import paginated_response, parse_pagination_args
from qm.api.schemas import game_schema

games_bp = Blueprint("api_games", __name__)

# Service instances
game_service = GameService()
settings_service = SettingsService()


#: The game's Discord resources, for the people who manage it only: the channel
#: link goes to its players separately (``channel_url`` on the game page).
DISCORD_ID_FIELDS = ("channel", "msg_id", "role")


def without_discord_ids(data: dict) -> dict:
    """Blank a serialised game's Discord ids, for someone who does not manage it.

    Args:
        data: A serialised game.

    Returns:
        The same keys, the Discord ids null.
    """
    return {**data, **dict.fromkeys(DISCORD_ID_FIELDS)}


def game_detail(game, service: GameService, *, manager: bool = True) -> dict:
    """Serialize one game for a detail response (the ``GameDetail`` schema).

    Args:
        game: Game instance.
        service: The calling module's GameService (computes ``discord_sync``).
        manager: Whether the caller manages the game (its GM or an admin):
            otherwise its Discord ids are left out.

    Returns:
        The game with its relationships and ``discord_sync`` (state of the
        asynchronous Discord setup a publish starts; poll it until ``done``).
    """
    data = {
        **game.to_dict(include_relationships=True),
        "discord_sync": service.discord_sync(game),
    }
    return data if manager else without_discord_ids(data)


def game_card(game) -> dict:
    """Serialize one game for a list response (the ``GameCard`` schema).

    What a game card shows, readable by anyone: the GM as a public user, the
    system, VTT and event, the number of players (not who they are) and the
    date to display.

    Args:
        game: Game instance.

    Returns:
        The game's fields plus ``gm``, ``system``, ``vtt``, ``special_event``,
        ``player_count`` and ``display_date``.
    """
    return {
        **without_discord_ids(game.to_dict()),
        "gm": game.gm.to_public_dict(),
        "system": game.system.to_dict(),
        "vtt": game.vtt.to_dict() if game.vtt else None,
        "special_event": game.special_event.to_dict() if game.special_event else None,
        "player_count": len(game.players),
        "display_date": game_service.display_date(game).isoformat(),
    }


def search_payload() -> dict | None:
    """Who is searching games, for the drafts they may see (their own only, whatever the role).

    Returns:
        ``{"user_id": ...}``, or None (anonymous).
    """
    if not g.current_user:
        return None
    return {"user_id": g.current_user["sub"]}


def form_defaults_json(defaults: dict) -> dict:
    """Serialize the game form's starting values (the ``GameFormDefaults`` schema).

    Args:
        defaults: Resolved defaults, under the form's names
            (``GameService.new_game_defaults`` / ``.branch_defaults``).

    Returns:
        Every field under the API's names (``system_id``, ``vtt_id``), typed.
    """
    return {
        "type": defaults["type"],
        "system_id": defaults["system"],
        "vtt_id": defaults["vtt"],
        "session_length": float(defaults["session_length"]),
        "party_size": int(defaults["party_size"]),
        "party_selection": bool(defaults["party_selection"]),
        "xp": defaults["xp"],
        "characters": defaults["characters"],
        "ambience": list(defaults["ambience"] or []),
        "description": defaults["description"] or "",
        "complement": defaults["complement"] or "",
    }


def _validate_game_payload(*, partial: bool) -> dict:
    """Validate the JSON request body against the game schema.

    Args:
        partial: If True, allow a subset of fields (for PATCH updates).

    Returns:
        Validated data with clean field names.

    Raises:
        ValidationError: If the body is missing or fails validation.
    """
    payload = request.get_json(silent=True)
    if payload is None:
        raise ValidationError("Request body must be valid JSON.")
    try:
        return game_schema.load(payload, partial=partial)
    except MarshmallowValidationError as err:
        raise ValidationError("Invalid game data.", details={"fields": err.messages})


def _clean_to_service_data(clean: dict) -> dict:
    """Map a validated, clean payload onto the form-shaped dict the service expects.

    ``GameService.create`` / ``.update`` were written against form data, so
    they read ``system``/``vtt`` keys, ``class-<key>`` entries, individual
    ambience flags, and treat ``party_selection`` as a presence check. This
    helper localises that translation in the API layer.

    Args:
        clean: Validated data using clean field names.

    Returns:
        Dict shaped like the legacy form submission.
    """
    data = {}

    # Type: special events are encoded as "specialevent-<id>" oneshots.
    special_event_id = clean.get("special_event_id")
    data["type"] = f"specialevent-{special_event_id}" if special_event_id else clean["type"]

    data["name"] = clean["name"]
    data["length"] = clean["length"]
    data["system"] = clean["system_id"]
    if clean.get("vtt_id"):
        data["vtt"] = clean["vtt_id"]
    data["description"] = clean["description"]
    data["restriction"] = clean["restriction"]
    if clean.get("restriction_tags"):
        data["restriction_tags"] = clean["restriction_tags"]
    data["party_size"] = clean["party_size"]
    if clean.get("party_selection"):
        data["party_selection"] = True
    if clean.get("candidate_limit") is not None:
        data["candidate_limit"] = clean["candidate_limit"]
    if clean.get("open_to_viewers"):
        data["open_to_viewers"] = True
    data["xp"] = clean["xp"]
    date_value = clean["date"]
    data["date"] = date_value.isoformat() if hasattr(date_value, "isoformat") else date_value
    data["session_length"] = clean["session_length"]
    if clean.get("frequency"):
        data["frequency"] = clean["frequency"]
    data["characters"] = clean["characters"]
    if clean.get("complement"):
        data["complement"] = clean["complement"]
    if clean.get("img"):
        data["img"] = clean["img"]
    if clean.get("move_first_session"):
        data["move_first_session"] = True

    for key, value in (clean.get("classification") or {}).items():
        data[f"class-{key}"] = value
    for ambience in clean.get("ambience") or []:
        data[ambience] = True

    return data


def _schedule_filters(args) -> dict:
    """Read the list's date, time, weekday, frequency and GM-name filters.

    Args:
        args: The request's query arguments.

    Returns:
        The filters given, typed (see ``GameRepository.search``).

    Raises:
        ValidationError: If one is malformed.
    """
    filters: dict = {}
    for key, parse in (
        ("after", date.fromisoformat),
        ("before", date.fromisoformat),
        ("from_time", time.fromisoformat),
        ("to_time", time.fromisoformat),
    ):
        if args.get(key):
            try:
                filters[key] = parse(args[key])
            except ValueError:
                raise ValidationError(f"Invalid {key}.", field=key) from None
    weekdays = args.getlist("weekday", type=int)
    if weekdays:
        if any(day not in range(1, 8) for day in weekdays):
            raise ValidationError("Weekdays go from 1 (Monday) to 7.", field="weekday")
        filters["weekdays"] = weekdays
    frequency = args.getlist("frequency")
    if frequency:
        if any(value not in GAME_FREQUENCIES for value in frequency):
            raise ValidationError("Unknown frequency.", field="frequency")
        filters["frequency"] = frequency
    if args.get("gm"):
        filters["gm_name"] = args["gm"].strip()
    return filters


#: The roles ``?mine=`` takes: the caller's games as GM, as player.
MINE_ROLES = ("gm", "player")


def _mine_filter(args) -> dict:
    """Read ``?mine=``: the caller's own games, in one role or the other.

    Args:
        args: The request's query arguments.

    Returns:
        ``{"mine": {"user_id", "roles"}}``, or nothing without ``mine``.

    Raises:
        ValidationError: If a role is unknown, or nobody is logged in.
    """
    roles = args.getlist("mine")
    if not roles:
        return {}
    if any(role not in MINE_ROLES for role in roles):
        raise ValidationError("Unknown role: gm or player.", field="mine")
    if not g.current_user:
        raise ValidationError("Log in to list your own games.", field="mine")
    return {"mine": {"user_id": g.current_user["sub"], "roles": roles}}


def _fit_filter(args) -> dict:
    """Read ``?fit=``: the games fitting some of the caller's player preferences.

    Args:
        args: The request's query arguments.

    Returns:
        ``{"fit": {"user_id", "criteria"}}``, or nothing without ``fit``.

    Raises:
        ValidationError: If a criterion is unknown, or nobody is logged in.
    """
    criteria = args.getlist("fit")
    if not criteria:
        return {}
    if any(criterion not in FIT_CRITERIA for criterion in criteria):
        raise ValidationError(
            "Unknown criterion: systems, ambiences, vtts or availability.", field="fit"
        )
    if not g.current_user:
        raise ValidationError("Log in to list the games that fit you.", field="fit")
    return {"fit": {"user_id": g.current_user["sub"], "criteria": criteria}}


@games_bp.route("/games/", methods=["GET"])
@api_login_optional
def list_games():
    """List games with filtering and pagination.

    Public: anonymous callers see the published
    games (drafts need their GM's or an admin's token).

    Query parameters:
        status: One or more statuses (default: open, closed).
        type: One or more types (oneshot, campaign).
        restriction: One or more restrictions (all, 16+, 18+).
        name: Free-text name search.
        system_id: Filter by system ID.
        vtt_id: Filter by VTT ID.
        gm_id: Filter by GM user ID.
        player_id: Filter by player user ID.
        mine: ``gm`` and/or ``player``: the caller's games in either role
            (logged-in callers only).
        special_event_id: One or more special event IDs (any of them).
        gm: Text the GM's name contains.
        after, before: First session from / until this day (``AAAA-MM-JJ``,
            Europe/Paris, included).
        from_time, to_time: Starting from / until this time of day (``HH:MM``,
            Europe/Paris, included).
        weekday: One or more ISO weekdays of the first session (1 = Monday).
        frequency: One or more frequencies (weekly, bi-weekly, monthly, other).
        fit: One or more of the caller's player preferences the games must
            fit (logged-in callers only): ``systems``, ``ambiences``, ``vtts``
            (one of theirs; an empty preference filters nothing) and
            ``availability`` (every session to come within one of their time
            windows, none overlapping a session of their other games).
        page: Page number (default: 1).
        per_page: Items per page (default: the card-grid page size setting,
            max: 100).

    Returns:
        Paginated list of game cards.

    Raises:
        ValidationError: If a date, time, weekday, frequency, ``mine`` role or
            ``fit`` criterion is malformed, or ``mine`` or ``fit`` comes
            without a token.
    """
    page, per_page = parse_pagination_args()
    if "per_page" not in request.args:
        per_page = settings_service.get_games_per_page()

    filters = {}

    status = request.args.getlist("status")
    if status:
        filters["status"] = status

    game_type = request.args.getlist("type")
    if game_type:
        filters["game_type"] = game_type

    restriction = request.args.getlist("restriction")
    if restriction:
        filters["restriction"] = restriction

    if request.args.get("name"):
        filters["name"] = request.args["name"]

    if request.args.get("system_id"):
        filters["system_id"] = request.args.get("system_id", type=int)

    if request.args.get("vtt_id"):
        filters["vtt_id"] = request.args.get("vtt_id", type=int)

    if request.args.get("gm_id"):
        filters["gm_id"] = request.args["gm_id"]

    if request.args.get("player_id"):
        filters["player_id"] = request.args["player_id"]

    event_ids = request.args.getlist("special_event_id", type=int)
    if event_ids:
        filters["special_event_ids"] = event_ids

    filters.update(_schedule_filters(request.args))
    filters.update(_mine_filter(request.args))
    filters.update(_fit_filter(request.args))

    result = game_service.search(filters, page, per_page, search_payload())
    return paginated_response(
        [game_card(game) for game in result.items], result.total, page, per_page
    )


@games_bp.route("/games/<slug>/", methods=["GET"])
@api_login_required
def get_game(slug):
    """Get a game by slug with full relationship data.

    Args:
        slug: URL-safe game identifier.

    Returns:
        JSON game object with relationships (gm, system, vtt, players, sessions).

    Raises:
        NotFoundError: If game does not exist.
    """
    game = game_service.get_by_slug(slug)
    user = load_current_user()
    ensure_game_visible(game, user)
    return jsonify(game_detail(game, game_service, manager=can_manage_game(game, user)))


@games_bp.route("/games/<slug>/sessions/", methods=["GET"])
@api_login_required
def list_game_sessions(slug):
    """List sessions for a game.

    Args:
        slug: URL-safe game identifier.

    Returns:
        JSON array of session objects.

    Raises:
        NotFoundError: If game does not exist.
    """
    game = game_service.get_by_slug(slug)
    ensure_game_visible(game, load_current_user())
    return jsonify([s.to_dict() for s in game.sessions])


@games_bp.route("/games/<slug>/events/", methods=["GET"])
@api_login_required
def list_game_events(slug):
    """List a game's activity, newest first (its GM and admins, as on the game page).

    Args:
        slug: URL-safe game identifier.

    Returns:
        JSON array of game events, each with ``user`` (a public user, or null).

    Raises:
        NotFoundError: If game does not exist.
        UnauthorizedError: If the caller is neither the GM nor an admin.
    """
    game, _user = _require_game_editor(slug)
    events = sorted(game.events, key=lambda e: e.timestamp, reverse=True)
    return jsonify(
        [{**e.to_dict(), "user": e.user.to_public_dict() if e.user else None} for e in events]
    )


def _require_game_editor(slug):
    """Load a game and ensure the current user may modify it.

    Authorization mirrors the server-rendered views: the game's GM or any
    admin. Roles are checked live (cache-backed) rather than from JWT claims.

    Args:
        slug: URL-safe game identifier.

    Returns:
        Tuple of (Game, User) — the game and the authenticated user.

    Raises:
        NotFoundError: If the game does not exist.
        UnauthorizedError: If the user is neither the GM nor an admin.
    """
    user = load_current_user()
    game = game_service.get_by_slug(slug)
    ensure_game_editor(game, user)
    return game, user


@games_bp.route("/games/", methods=["POST"])
@api_login_required
def create_game():
    """Create a new game as a draft.

    The authenticated user becomes the GM. Discord resources are not created
    and the game is not published — use the lifecycle endpoints for that.

    Returns:
        JSON game object with relationships, HTTP 201.

    Raises:
        UnauthorizedError: If the user is not a GM or admin.
        ValidationError: If the request body is invalid.
    """
    user = load_current_user()
    if not (user.is_gm or user.is_admin):
        raise UnauthorizedError(
            "GM or admin role required to create a game.", action="create_game"
        )

    validated = _validate_game_payload(partial=False)
    service_data = _clean_to_service_data(validated)

    game = game_service.create(service_data, user.id)
    return jsonify(game_detail(game, game_service)), 201


@games_bp.route("/games/<slug>/", methods=["PATCH"])
@api_login_required
def update_game(slug):
    """Update an existing game.

    Accepts a partial body; omitted fields keep their current values. A new
    name changes the slug; the type is limited to one-shot/campaign once the game is published.
    With ``move_first_session``, the first session, still to come, follows the date.

    Args:
        slug: URL-safe game identifier.

    Returns:
        JSON game object with relationships, HTTP 200.

    Raises:
        NotFoundError: If the game does not exist.
        UnauthorizedError: If the user is neither the GM nor an admin.
        ValidationError: If the request body is invalid, or ``FIRST_SESSION_LOCKED``.
        SessionConflictError: If the moved session overlaps another one (409).
    """
    game, user = _require_game_editor(slug)

    validated = _validate_game_payload(partial=True)
    editable_keys = set(game_schema.fields.keys())
    current = {k: v for k, v in game.to_dict().items() if k in editable_keys}
    service_data = _clean_to_service_data({**current, **validated})

    updated = game_service.update(slug, service_data, user_id=user.id)
    return jsonify(game_detail(updated, game_service)), 200


@games_bp.route("/games/<slug>/branch-defaults/", methods=["GET"])
@api_login_required
def get_branch_defaults(slug):
    """Starting values of "One-shot ponctuel": a one-shot branched off a campaign.

    The game's GM or an admin. The one-shot itself is created with
    ``POST /games/`` and published silently; its players are then carried over
    with ``POST /games/<new slug>/players/carry-over/``.

    Args:
        slug: The campaign's slug.

    Returns:
        JSON ``{"source": {"slug", "name"}, "defaults": GameFormDefaults}``.

    Raises:
        NotFoundError: If the game does not exist.
        UnauthorizedError: If the user is neither the GM nor an admin.
        GameNotBranchableError: If it is not a published campaign (409).
    """
    game, user = _require_game_editor(slug)
    defaults = game_service.branch_defaults(slug, user.id)
    return jsonify(
        {
            "source": {"slug": game.slug, "name": game.name},
            "defaults": form_defaults_json(defaults),
        }
    )


@games_bp.route("/games/<slug>/", methods=["DELETE"])
@api_login_required
def delete_game(slug):
    """Permanently delete a draft (a published game is archived instead).

    Args:
        slug: URL-safe game identifier.

    Returns:
        Empty body, HTTP 204.

    Raises:
        NotFoundError: If the game does not exist.
        UnauthorizedError: If the user is neither the GM nor an admin.
    """
    _require_game_editor(slug)
    game_service.delete(slug)
    return "", 204

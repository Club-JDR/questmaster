"""User endpoints for the QuestMaster API (profiles, my games, my preferences).

The user administration is gated by ``users.view`` (the list, a member's
profile and games), and editing a member by ``users.manage``.
"""

from flask import Blueprint, g, jsonify, request

from core.permissions import USERS_MANAGE, USERS_VIEW
from core.services.game import GameService
from core.services.gratitude import GratitudeService
from core.services.kudos import KudosService
from core.services.player_preferences import PlayerPreferenceService
from core.services.rules import RulesService
from core.services.user import UserService
from qm.api.access import ensure_gm
from qm.api.auth import api_login_required, api_permission_required, load_current_user
from qm.api.games import form_defaults_json, search_payload, without_discord_ids
from qm.api.gratitude import campaign_ref
from qm.api.pagination import paginated_response, parse_pagination_args
from qm.api.schemas import (
    admin_user_schema,
    load_json_body,
    player_preferences_schema,
    preferences_schema,
)

users_bp = Blueprint("api_users", __name__)

# Service instances
user_service = UserService()
game_service = GameService()
player_preference_service = PlayerPreferenceService()
kudos_service = KudosService()
gratitude_service = GratitudeService()
rules_service = RulesService()


@users_bp.route("/users/me/", methods=["GET"])
@api_login_required
def get_current_user():
    """Get the current authenticated user's profile, with live roles and permissions.

    The front builds its navigation from this (GM/admin menus, "Poster une
    annonce"): roles come from the Discord role cache, not the JWT claims.
    In an admin's view-as session, ``impersonator`` names the admin.

    Returns:
        JSON user object, with ``impersonator`` (``{"id", "name"}`` or null) and
        ``unseen_kudos`` (kudos and letters whose toast is still to show) and
        ``gratitude_campaigns`` (the campaigns open for writing, for the bands) and
        ``rules_to_accept`` (the rules to accept before registering or publishing).
    """
    actor = g.current_user.get("act")
    impersonator = {"id": actor["sub"], "name": actor["name"]} if actor else None
    user = load_current_user()
    return jsonify(
        {
            **user.to_dict(),
            "impersonator": impersonator,
            "unseen_kudos": kudos_service.count_unseen(g.current_user["sub"]),
            "gratitude_campaigns": [campaign_ref(c) for c in gratitude_service.open_now()],
            "rules_to_accept": rules_service.to_accept(g.current_user["sub"]),
        }
    )


@users_bp.route("/users/search/", methods=["GET"])
@api_login_required
def search_users():
    """Search users by id, name, or Discord username for typeahead.

    Query parameters:
        q: Search term (matched case-insensitively).

    Returns:
        JSON array of minimal user objects (id, name, username, avatar).
    """
    term = request.args.get("q", "")
    users = user_service.search(term, limit=10)
    return jsonify(
        [{"id": u.id, "name": u.name, "username": u.username, "avatar": u.avatar} for u in users]
    )


@users_bp.route("/users/<user_id>/", methods=["GET"])
@api_login_required
def get_user(user_id):
    """Get a user by ID: in full for themselves and ``users.view``, else its public fields.

    Args:
        user_id: Discord user ID.

    Returns:
        JSON ``User``, or ``PublicUser`` for someone else's profile.

    Raises:
        NotFoundError: If user does not exist.
    """
    user = user_service.get_by_id(user_id)
    caller = load_current_user()
    if caller.id == user.id or caller.has_permission(USERS_VIEW):
        return jsonify(user.to_dict())
    return jsonify(user.to_public_dict())


@users_bp.route("/users/me/games/", methods=["GET"])
@api_login_required
def get_my_games():
    """Get games where the current user is a registered player.

    Query parameters:
        status: One or more statuses (default: open, closed).
        type: One or more types (oneshot, campaign).
        page: Page number (default: 1).
        per_page: Items per page (default: 20, max: 100).

    Returns:
        Paginated list of game objects.
    """
    page, per_page = parse_pagination_args()
    user_id = g.current_user["sub"]

    status = request.args.getlist("status") or ["open", "closed"]
    filters = {"player_id": user_id, "status": status}
    game_type = request.args.getlist("type")
    if game_type:
        filters["game_type"] = game_type

    result = game_service.search(filters, page, per_page, search_payload())
    return paginated_response(
        [without_discord_ids(game.to_dict(include_relationships=True)) for game in result.items],
        result.total,
        page,
        per_page,
    )


@users_bp.route("/users/me/games/gm/", methods=["GET"])
@api_login_required
def get_my_gm_games():
    """Get games where the current user is the GM.

    Query parameters:
        status: One or more statuses (default: open, closed, draft).
        type: One or more types (oneshot, campaign).
        page: Page number (default: 1).
        per_page: Items per page (default: 20, max: 100).

    Returns:
        Paginated list of game objects.
    """
    page, per_page = parse_pagination_args()
    user_id = g.current_user["sub"]

    status = request.args.getlist("status") or ["open", "closed", "draft"]
    filters = {"gm_id": user_id, "status": status}
    game_type = request.args.getlist("type")
    if game_type:
        filters["game_type"] = game_type

    result = game_service.search(filters, page, per_page, search_payload())
    return paginated_response(
        [game.to_dict(include_relationships=True) for game in result.items],
        result.total,
        page,
        per_page,
    )


# Stored game-form defaults use the form's names; the API uses the clean ones.
_DEFAULTS_TO_API = {"system": "system_id", "vtt": "vtt_id"}
_DEFAULTS_FROM_API = {v: k for k, v in _DEFAULTS_TO_API.items()}


def _defaults_response(user):
    stored = user.game_defaults or {}
    return jsonify({"game_defaults": {_DEFAULTS_TO_API.get(k, k): v for k, v in stored.items()}})


@users_bp.route("/users/me/preferences/", methods=["GET"])
@api_login_required
def get_my_preferences():
    """Get the caller's game-form defaults (GM only, as on the website).

    Returns:
        JSON ``{"game_defaults": {...}}``: only the fields that are set.

    Raises:
        UnauthorizedError: If the caller is not a GM.
    """
    user = load_current_user()
    ensure_gm(user)
    return _defaults_response(user)


@users_bp.route("/users/me/preferences/", methods=["PUT"])
@api_login_required
def update_my_preferences():
    """Replace the caller's game-form defaults (GM only).

    Body: ``{"game_defaults": {...}}``. A field left out, empty or invalid is
    cleared (``UserService.update_game_defaults`` whitelists and validates).

    Returns:
        JSON ``{"game_defaults": {...}}`` as saved.

    Raises:
        UnauthorizedError: If the caller is not a GM.
        ValidationError: If the body is not ``{"game_defaults": {...}}`` or a
            value has the wrong type.
    """
    user = load_current_user()
    ensure_gm(user)
    clean = load_json_body(preferences_schema)["game_defaults"]
    data = {_DEFAULTS_FROM_API.get(k, k): v for k, v in clean.items() if v is not None}
    return _defaults_response(user_service.update_game_defaults(user.id, data))


@users_bp.route("/users/me/player-preferences/", methods=["GET"])
@api_login_required
def get_my_player_preferences():
    """Get what the caller likes to play (any member).

    Returns:
        JSON ``{"system_ids", "ambiences", "vtt_ids", "availability"}``.
    """
    return jsonify(player_preference_service.get(g.current_user["sub"]))


@users_bp.route("/users/me/player-preferences/", methods=["PUT"])
@api_login_required
def update_my_player_preferences():
    """Replace what the caller likes to play (a key left out is emptied).

    The systems are the caller's player interests, as on the system pages.

    Returns:
        JSON preferences as saved.

    Raises:
        ValidationError: If a system or VTT is unknown, an ambience is unknown,
            or a window is malformed or one too many for its day.
    """
    data = load_json_body(player_preferences_schema)
    return jsonify(player_preference_service.update(g.current_user["sub"], data))


@users_bp.route("/users/me/hints/", methods=["GET"])
@api_login_required
def get_my_hints():
    """The guided-tour hints the caller has already seen.

    Returns:
        JSON ``{"seen": [...]}``.
    """
    return jsonify({"seen": user_service.get_seen_hints(load_current_user().id)})


@users_bp.route("/users/me/hints/<hint>/", methods=["POST"])
@api_login_required
def mark_my_hint_seen(hint):
    """Record that the caller has seen a guided-tour hint (idempotent).

    Args:
        hint: One of the known hints (``ONBOARDING_HINTS``).

    Returns:
        JSON ``{"seen": [...]}`` after the change.

    Raises:
        ValidationError: If the hint is unknown (400).
    """
    return jsonify({"seen": user_service.mark_hint_seen(load_current_user().id, hint)})


@users_bp.route("/users/me/game-form-defaults/", methods=["GET"])
@api_login_required
def get_my_game_form_defaults():
    """The game form's starting values for a new game by the caller (GM only).

    Their saved preferences where set and still valid, else the application's
    defaults: unlike ``/users/me/preferences/``, every field has a value.

    Returns:
        JSON ``GameFormDefaults``.

    Raises:
        UnauthorizedError: If the caller is not a GM.
    """
    user = load_current_user()
    ensure_gm(user)
    return jsonify(form_defaults_json(game_service.new_game_defaults(user.id)))


# ---------------------------------------------------------------------------
# Administration (users.view, users.manage)
# ---------------------------------------------------------------------------


@users_bp.route("/users/", methods=["GET"])
@api_permission_required(USERS_VIEW)
def list_users():
    """List the members, paginated (``users.view``).

    Query parameters:
        page, per_page: Pagination.
        search: Matched against the Discord id and the name.

    Returns:
        Paginated JSON envelope of users.
    """
    page, per_page = parse_pagination_args()
    pagination = user_service.list_paginated(
        page=page, per_page=per_page, search=(request.args.get("search") or "").strip() or None
    )
    return paginated_response(
        [user.to_dict() for user in pagination.items], pagination.total, page, per_page
    )


@users_bp.route("/users/<user_id>/", methods=["PATCH"])
@api_permission_required(USERS_MANAGE)
def update_user(user_id):
    """Edit a member's display name, posting right or "no longer a player" date (``users.manage``).

    Args:
        user_id: Discord user ID.

    Returns:
        JSON updated user.

    Raises:
        NotFoundError: If the user does not exist.
        ValidationError: If the body is invalid.
    """
    data = load_json_body(admin_user_schema, partial=True)
    return jsonify(user_service.update(user_id, data).to_dict())


@users_bp.route("/users/<user_id>/games/", methods=["GET"])
@api_permission_required(USERS_VIEW)
def get_user_games(user_id):
    """List a member's games: run as GM, played, followed as a spectator.

    Args:
        user_id: Discord user ID.

    Returns:
        JSON ``{"gm": [...], "player": [...], "viewer": [...]}`` of games.

    Raises:
        NotFoundError: If the user does not exist.
    """
    user_service.get_by_id(user_id)
    return jsonify(
        {
            "gm": [game.to_dict() for game in game_service.list_by_gm(user_id)],
            "player": [game.to_dict() for game in game_service.list_by_player(user_id)],
            "viewer": [game.to_dict() for game in game_service.list_by_viewer(user_id)],
        }
    )

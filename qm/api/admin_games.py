"""Games administration (admins only, as the admin's games section).

The raw field editor (``GameService.admin_update``: any column, slug, status and
Discord ids included; only a new type follows on Discord), the roster override (an archived game's
players too, as a record-only correction) and spectator moderation. Everyday
game actions stay on ``/games/<slug>/…`` (an admin passes their GM-or-admin
checks): editing through ``PATCH /games/<slug>/``, deletion through
``DELETE /games/<slug>/``.
"""

from flask import Blueprint, jsonify, request

from config.constants import GAME_STATUS, GAME_TYPES, RESTRICTIONS
from core.repositories.list_filters import Bounds
from core.services.game import GameService
from core.services.game_broadcast import GameBroadcastService
from qm.api.auth import api_admin_required, load_current_user
from qm.api.games import game_detail
from qm.api.pagination import paginated_response, parse_pagination_args
from qm.api.query_args import bounds_arg, choices_arg, flag_arg, search_arg, text_arg
from qm.api.schemas import admin_game_schema, game_broadcast_schema, load_json_body

admin_games_bp = Blueprint("api_admin_games", __name__, url_prefix="/admin/games")

game_service = GameService()
broadcast_service = GameBroadcastService()


def _admin_game(game) -> dict:
    """Serialise a game for the admin editor: its detail plus its spectators.

    Args:
        game: Game instance.

    Returns:
        The ``GameDetail`` fields, its GM and players in full (username,
        posting right) and ``viewers`` (public users).
    """
    return {
        **game_detail(game, game_service),
        "gm": game.gm.to_dict() if game.gm else None,
        "players": [player.to_dict() for player in game.players],
        "viewers": [v.user.to_public_dict() for v in game_service.list_viewers(game.id)],
    }


def _filters() -> dict:
    """The admin list's filters, from the query string (see ``GameRepository.paginate_admin``).

    Returns:
        The filters given, by their repository names.

    Raises:
        ValidationError: If a status, type, restriction, flag or number of days is invalid.
    """
    filters = {
        "search": search_arg(),
        "status": list(choices_arg("status", GAME_STATUS)),
        "game_type": list(choices_arg("type", GAME_TYPES)),
        "restriction": list(choices_arg("restriction", RESTRICTIONS)),
        "system_id": request.args.get("system_id", type=int),
        "vtt_id": request.args.get("vtt_id", type=int),
        "gm_name": text_arg("gm"),
        "trophies_awarded": flag_arg("trophies"),
        "idle_days": bounds_arg("idle_min", "idle_max"),
        "paused_days": bounds_arg("paused_min", "paused_max"),
    }
    return {key: value for key, value in filters.items() if value not in (None, [], Bounds())}


def _admin_row(game) -> dict:
    """Serialise a game for the admin list.

    Args:
        game: Game instance, its GM, players and sessions loaded.

    Returns:
        The ``Game`` fields, its GM (a public user) and the end of its last session,
        planned ones included (None without a session).
    """
    last_end = max((session.end for session in game.sessions), default=None)
    return {
        **game.to_dict(),
        "gm": game.gm.to_public_dict() if game.gm else None,
        "last_session_at": last_end.isoformat() if last_end else None,
    }


@admin_games_bp.route("/", methods=["GET"])
@api_admin_required
def list_games():
    """List every game (drafts included), newest first, paginated.

    Query parameters:
        page, per_page: Pagination.
        search: Matched against the name and the slug.
        status, type, restriction: One or more values each (any of them).
        system_id, vtt_id: Keep the games of this system / VTT.
        gm: Text the GM's name contains.
        trophies: ``true``: badges awarded; ``false``: not awarded.
        idle_min, idle_max: Days since the last session of an open or closed game that
            is not paused.
        paused_min, paused_max: Days since a campaign was paused.

    Returns:
        Paginated JSON envelope of games, each with its GM (a public user) and its last session.

    Raises:
        ValidationError: If a filter is invalid.
    """
    page, per_page = parse_pagination_args()
    pagination = game_service.list_paginated(page=page, per_page=per_page, filters=_filters())
    items = [_admin_row(game) for game in pagination.items]
    return paginated_response(items, pagination.total, page, per_page)


@admin_games_bp.route("/broadcast/", methods=["POST"])
@api_admin_required
def broadcast():
    """Write the same message in the channels of several games, their GM mentioned.

    Body: ``{"game_ids": [1, 2], "message": "...", "mention_players": false}``. The
    messages leave through the Discord outbox.

    Returns:
        JSON ``{"queued": n, "skipped": n}``; skipped: games without a channel,
        or neither open nor closed.

    Raises:
        ValidationError: No game, too many, an empty message, or ``MESSAGE_TOO_LONG`` once
            the mentions are added (``details.overflow``).
        RateLimitedError: If the admin sent too many of them.
    """
    body = load_json_body(game_broadcast_schema)
    report = broadcast_service.send(
        body["game_ids"],
        body["message"],
        load_current_user().id,
        mention_players=body["mention_players"],
    )
    return jsonify({"queued": report.queued, "skipped": report.skipped})


@admin_games_bp.route("/<int:game_id>/", methods=["GET"])
@api_admin_required
def get_game(game_id):
    """Get a game for the raw editor (by id: the slug is editable there).

    Args:
        game_id: Game ID.

    Returns:
        JSON game detail with its spectators.

    Raises:
        NotFoundError: If the game does not exist.
    """
    return jsonify(_admin_game(game_service.get_by_id(game_id)))


@admin_games_bp.route("/<int:game_id>/", methods=["PATCH"])
@api_admin_required
def update_game(game_id):
    """Overwrite some of a game's columns as is (no slug regeneration).

    Only a new type follows on Discord.

    Args:
        game_id: Game ID.

    Returns:
        JSON game detail with its spectators.

    Raises:
        NotFoundError: If the game does not exist.
        ValidationError: If the body is invalid or ``gm_id`` is an unknown user.
    """
    data = load_json_body(admin_game_schema, partial=True)
    return jsonify(_admin_game(game_service.admin_update(game_id, data)))


@admin_games_bp.route("/<int:game_id>/players/<user_id>/", methods=["PUT"])
@api_admin_required
def add_player(game_id, user_id):
    """Add a player (trusted add, archived games included: record only, no Discord access).

    Args:
        game_id: Game ID.
        user_id: Discord user ID (a user row is created for an unknown id).

    Returns:
        JSON game detail with its spectators.

    Raises:
        NotFoundError: If the game does not exist.
        ValidationError: ``NOT_A_PLAYER`` or ``GM_CANNOT_REGISTER``.
        DuplicateRegistrationError: If the user is already registered.
    """
    game = game_service.get_by_id(game_id)
    return jsonify(_admin_game(game_service.add_player(game.slug, user_id, allow_archived=True)))


@admin_games_bp.route("/<int:game_id>/players/<user_id>/", methods=["DELETE"])
@api_admin_required
def remove_player(game_id, user_id):
    """Remove a player (archived games included: record only, no Discord access change).

    Args:
        game_id: Game ID.
        user_id: Discord user ID.

    Returns:
        JSON game detail with its spectators.

    Raises:
        NotFoundError: If the game does not exist.
        ValidationError: ``NOT_REGISTERED`` if the user is not a player.
    """
    game = game_service.get_by_id(game_id)
    return jsonify(
        _admin_game(game_service.remove_player(game.slug, user_id, allow_archived=True))
    )


@admin_games_bp.route("/<int:game_id>/viewers/<user_id>/", methods=["DELETE"])
@api_admin_required
def remove_viewer(game_id, user_id):
    """Remove a spectator's follow (idempotent).

    Args:
        game_id: Game ID.
        user_id: Discord user ID of the spectator.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If the game does not exist.
    """
    game_service.unfollow(game_service.get_by_id(game_id).slug, user_id)
    return "", 204

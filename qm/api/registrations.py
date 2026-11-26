"""Registration endpoints: sign up, leave, follow as a spectator, manage the roster.

Thin controllers over ``GameService`` (``register_self``, ``remove_player``,
``follow``/``unfollow``, ``add_player``), the same rules as the website. Every
response is the updated game with its relationships.
"""

from flask import Blueprint, g, jsonify

from core.services.game import GameService
from qm.api.access import can_manage_game, ensure_game_editor, ensure_game_visible
from qm.api.auth import api_login_required, load_current_user
from qm.api.games import game_detail

registrations_bp = Blueprint("api_registrations", __name__)

game_service = GameService()


def _game_response(game):
    """The updated game, its Discord ids for its GM and the admins only."""
    manager = can_manage_game(game, load_current_user())
    return jsonify(game_detail(game, game_service, manager=manager))


@registrations_bp.route("/games/<slug>/register/", methods=["POST"])
@api_login_required
def register(slug):
    """Register the caller to a game.

    Args:
        slug: Game slug.

    Returns:
        The game, HTTP 200.

    Raises:
        ValidationError: ``GM_CANNOT_REGISTER`` for the game's own GM.
        GameClosedError: Draft, archived or closed game (409).
        GameFullError: Full game, unless the GM picks the players (409).
        DuplicateRegistrationError: Already registered (409).
        ScheduleConflictError: Another game at an overlapping time (409).
    """
    return _game_response(game_service.register_self(slug, g.current_user["sub"]))


@registrations_bp.route("/games/<slug>/unregister/", methods=["POST"])
@api_login_required
def unregister(slug):
    """Unregister the caller from a game.

    Args:
        slug: Game slug.

    Returns:
        The game, HTTP 200.

    Raises:
        ValidationError: ``NOT_REGISTERED``, or ``GAME_ARCHIVED`` (final roster).
    """
    return _game_response(game_service.remove_player(slug, g.current_user["sub"]))


@registrations_bp.route("/games/<slug>/follow/", methods=["POST"])
@api_login_required
def follow(slug):
    """Follow a game as a spectator (personal agenda only; idempotent).

    Args:
        slug: Game slug.

    Returns:
        The game, HTTP 200.

    Raises:
        ValidationError: The game is not open to viewers, or the caller is its GM
            or a registered player.
    """
    ensure_game_visible(game_service.get_by_slug(slug), load_current_user())
    return _game_response(game_service.follow(slug, g.current_user["sub"]))


@registrations_bp.route("/games/<slug>/unfollow/", methods=["POST"])
@api_login_required
def unfollow(slug):
    """Stop following a game as a spectator (idempotent).

    Args:
        slug: Game slug.

    Returns:
        The game, HTTP 200.
    """
    ensure_game_visible(game_service.get_by_slug(slug), load_current_user())
    return _game_response(game_service.unfollow(slug, g.current_user["sub"]))


@registrations_bp.route("/games/<slug>/players/<user_id>/", methods=["PUT"])
@api_login_required
def add_player(slug, user_id):
    """Add a member to the game's players (GM of the game or admin).

    Capacity, status and schedule checks are bypassed, as on the website; the
    member must hold the Discord player role.

    Args:
        slug: Game slug.
        user_id: Discord id of the member.

    Returns:
        The game, HTTP 200.

    Raises:
        UnauthorizedError: If the caller is neither the GM nor an admin.
        ValidationError: ``NOT_A_PLAYER``, ``GM_CANNOT_REGISTER`` or ``GAME_ARCHIVED``.
        DuplicateRegistrationError: Already registered (409).
    """
    ensure_game_editor(game_service.get_by_slug(slug), load_current_user())
    return _game_response(game_service.add_player(slug, user_id))


@registrations_bp.route("/games/<slug>/players/<user_id>/", methods=["DELETE"])
@api_login_required
def remove_player(slug, user_id):
    """Remove a player from the game (GM of the game or admin).

    Args:
        slug: Game slug.
        user_id: Discord id of the player.

    Returns:
        The game, HTTP 200.

    Raises:
        UnauthorizedError: If the caller is neither the GM nor an admin.
        ValidationError: ``NOT_REGISTERED`` or ``GAME_ARCHIVED``.
    """
    ensure_game_editor(game_service.get_by_slug(slug), load_current_user())
    return _game_response(game_service.remove_player(slug, user_id))

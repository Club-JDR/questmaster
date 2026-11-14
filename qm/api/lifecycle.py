"""Game lifecycle endpoints: publish, close, reopen, archive.

Thin controllers over ``GameService``: the GM of the game or an admin only.
Every response is the updated game with its relationships.
"""

from flask import Blueprint, jsonify

from core.services.game import GameService
from qm.api.access import ensure_game_editor
from qm.api.auth import api_login_required, load_current_user
from qm.api.games import game_detail
from qm.api.schemas import archive_schema, load_json_body, publish_schema

lifecycle_bp = Blueprint("api_lifecycle", __name__)

game_service = GameService()


def _require_game_editor(slug: str):
    """Load the game and the caller, and ensure the caller may manage it."""
    user = load_current_user()
    game = game_service.get_by_slug(slug)
    ensure_game_editor(game, user)
    return game, user


def _game_response(slug: str):
    return jsonify(game_detail(game_service.get_by_slug(slug), game_service))


@lifecycle_bp.route("/games/<slug>/publish/", methods=["POST"])
@api_login_required
def publish_game(slug):
    """Publish a game; its Discord channel/role and announcement follow asynchronously.

    Body (optional): ``{"silent": false, "allow_past_date": false}``. ``silent``
    opens the game as *closed* without an announcement; ``allow_past_date``
    confirms a start date already past (otherwise ``PAST_DATE``, 409). The
    response has ``discord_sync: "pending"``: poll ``GET /games/<slug>/`` until
    it is ``done`` (or ``failed``) for the channel and announcement ids.

    Args:
        slug: Game slug.

    Returns:
        The published game, HTTP 200.

    Raises:
        UnauthorizedError: If the caller is neither the GM nor an admin, or the
            GM is blocked from posting (``GAME_POSTING_BLOCKED``).
        ValidationError: If the game is already published, full, or still being
            set up on Discord (``PUBLISH_PENDING``).
        PastDateError: If the start date is past and not confirmed.
    """
    _game, user = _require_game_editor(slug)
    options = load_json_body(publish_schema, optional=True)
    game_service.publish(
        slug,
        silent=options["silent"],
        user_id=user.id,
        allow_past_date=options["allow_past_date"],
    )
    return _game_response(slug)


@lifecycle_bp.route("/games/<slug>/close/", methods=["POST"])
@api_login_required
def close_game(slug):
    """Close a published game to new registrations (no-op when already closed).

    Args:
        slug: Game slug.

    Returns:
        The game, HTTP 200.

    Raises:
        UnauthorizedError: If the caller is neither the GM nor an admin.
        ValidationError: ``INVALID_STATUS`` for a draft or an archived game.
    """
    _game, user = _require_game_editor(slug)
    game_service.close(slug, user_id=user.id)
    return _game_response(slug)


@lifecycle_bp.route("/games/<slug>/reopen/", methods=["POST"])
@api_login_required
def reopen_game(slug):
    """Reopen a closed game to registrations (no-op when already open).

    Args:
        slug: Game slug.

    Returns:
        The game, HTTP 200.

    Raises:
        UnauthorizedError: If the caller is neither the GM nor an admin.
        ValidationError: ``INVALID_STATUS`` for a draft or an archived game.
    """
    _game, user = _require_game_editor(slug)
    game_service.reopen(slug, user_id=user.id)
    return _game_response(slug)


@lifecycle_bp.route("/games/<slug>/archive/", methods=["POST"])
@api_login_required
def archive_game(slug):
    """Archive a game, clean up its Discord resources and award its trophies.

    Body (optional): ``{"award_trophies": true}``. Trophies are never awarded
    for a draft or a game that never had a session. Idempotent.

    Args:
        slug: Game slug.

    Returns:
        The archived game (``trophies_awarded`` tells what happened), HTTP 200.

    Raises:
        UnauthorizedError: If the caller is neither the GM nor an admin.
    """
    _game, user = _require_game_editor(slug)
    options = load_json_body(archive_schema, optional=True)
    game_service.archive(slug, award_trophies=options["award_trophies"], user_id=user.id)
    return _game_response(slug)

"""Game lifecycle endpoints: publish, close, reopen, pause, archive, trophy corrections.

Thin controllers over ``GameService`` and ``GamePauseService``: the GM of the game or an admin only
(an admin only for the after-the-fact trophy award/revoke, as in the admin). Refused in an admin's
view-as session: the game's log would credit the GM.
Every response is the updated game with its relationships.
"""

from flask import Blueprint, g, jsonify

from core.services.game import GameService
from core.services.game_pause import GamePauseService
from qm.api.access import ensure_game_editor
from qm.api.auth import (
    api_admin_required,
    api_login_required,
    load_current_user,
    not_while_viewing_as,
)
from qm.api.games import game_detail
from qm.api.schemas import archive_schema, load_json_body, pause_schema, publish_schema

lifecycle_bp = Blueprint("api_lifecycle", __name__)

game_service = GameService()
pause_service = GamePauseService()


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
@not_while_viewing_as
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
        ValidationError: If the game is already published, full, still being
            set up on Discord (``PUBLISH_PENDING``), or closed to registrations
            (``REGISTRATIONS_CLOSED``).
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


@lifecycle_bp.route("/games/<slug>/discord-setup/retry/", methods=["POST"])
@api_login_required
@not_while_viewing_as
def retry_discord_setup(slug):
    """Try a failed Discord setup again, once (limited: see the page's ``discord_retry``).

    Args:
        slug: Game slug.

    Returns:
        The game, its ``discord_sync`` pending, HTTP 200.

    Raises:
        UnauthorizedError: If the caller is neither the GM nor an admin, or the
            GM is blocked from posting (``GAME_POSTING_BLOCKED``).
        ValidationError: ``INVALID_STATUS``, ``SETUP_NOT_FAILED``,
            ``SETUP_RETRIES_EXHAUSTED`` or ``SETUP_RETRY_TOO_SOON``.
        RateLimitedError: Retried too often (429).
    """
    _game, user = _require_game_editor(slug)
    game_service.retry_discord_setup(slug, user.id)
    return _game_response(slug)


@lifecycle_bp.route("/games/<slug>/close/", methods=["POST"])
@api_login_required
@not_while_viewing_as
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
@not_while_viewing_as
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


@lifecycle_bp.route("/games/<slug>/pause/", methods=["POST"])
@api_login_required
@not_while_viewing_as
def pause_game(slug):
    """Pause a campaign, or change the return day of a paused one.

    Body (optional): ``{"until": "2027-01-10"}``, the day it resumes by itself.

    Args:
        slug: Game slug.

    Returns:
        The game, HTTP 200.

    Raises:
        UnauthorizedError: If the caller is neither the GM nor an admin.
        ValidationError: ``INVALID_STATUS`` for a draft or an archived game,
            ``NOT_A_CAMPAIGN``, or ``INVALID_PAUSE_DATE`` for a day not to come.
    """
    _game, user = _require_game_editor(slug)
    options = load_json_body(pause_schema, optional=True)
    pause_service.pause(slug, options["until"], user_id=user.id)
    return _game_response(slug)


@lifecycle_bp.route("/games/<slug>/resume/", methods=["POST"])
@api_login_required
@not_while_viewing_as
def resume_game(slug):
    """Resume a paused campaign (no-op when it is not paused).

    Args:
        slug: Game slug.

    Returns:
        The game, HTTP 200.

    Raises:
        UnauthorizedError: If the caller is neither the GM nor an admin.
    """
    _game, user = _require_game_editor(slug)
    pause_service.resume(slug, user_id=user.id)
    return _game_response(slug)


@lifecycle_bp.route("/games/<slug>/archive/", methods=["POST"])
@api_login_required
@not_while_viewing_as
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


@lifecycle_bp.route("/games/<slug>/trophies/award/", methods=["POST"])
@api_admin_required
def award_game_trophies(slug):
    """Award an archived game's badges that were skipped at archive time (admin).

    Args:
        slug: Game slug.

    Returns:
        The game (``trophies_awarded: true``), HTTP 200.

    Raises:
        UnauthorizedError: If the caller is not an admin (``ADMIN_REQUIRED``).
        ValidationError: If the game is not archived.
        TrophiesAlreadyAwardedError: If its badges were already awarded.
        TrophyAwardFailedError: If some recipients could not be awarded (retry).
    """
    game = game_service.get_by_slug(slug)
    game_service.award_trophies(game.id, user_id=g.api_user.id)
    return _game_response(slug)


@lifecycle_bp.route("/games/<slug>/trophies/revoke/", methods=["POST"])
@api_admin_required
def revoke_game_trophies(slug):
    """Take back the badges an archived game awarded (admin).

    Args:
        slug: Game slug.

    Returns:
        The game (``trophies_awarded: false``), HTTP 200.

    Raises:
        UnauthorizedError: If the caller is not an admin (``ADMIN_REQUIRED``).
        ValidationError: If the game is not archived.
        TrophiesNotAwardedError: If its badges were not awarded.
    """
    game = game_service.get_by_slug(slug)
    game_service.revoke_trophies(game.id, user_id=g.api_user.id)
    return _game_response(slug)

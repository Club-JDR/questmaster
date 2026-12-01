"""Game session write endpoints (the list is ``GET /games/<slug>/sessions/``).

Thin controllers over ``GameSessionService``: the GM of the game or an admin
only. Each change is announced in the game channel (Discord outbox) and
recorded in the game's event log under the caller, as on the website.
"""

from datetime import timedelta

from flask import Blueprint, jsonify

from core.services.game import GameService
from core.services.game_session import GameSessionService, SessionChange
from core.utils.scheduling import resolve_session_end
from core.utils.timezone import to_utc
from qm.api.access import ensure_game_editor
from qm.api.auth import api_login_required, load_current_user
from qm.api.schemas import load_json_body, session_schema

sessions_bp = Blueprint("api_sessions", __name__)

game_service = GameService()
session_service = GameSessionService()


def _require_game_editor(slug: str):
    """Load the game and the caller, and ensure the caller may manage it."""
    user = load_current_user()
    game = game_service.get_by_slug(slug)
    ensure_game_editor(game, user)
    return game, user


@sessions_bp.route("/games/<slug>/sessions/", methods=["POST"])
@api_login_required
def create_session(slug):
    """Schedule a session.

    Body: ``{"start": "<datetime>", "end": "<datetime>"}`` (offset-less values
    are Europe/Paris wall-clock time), or a ``duration`` (``"2h30"``) in place of
    ``end``; with neither, the session lasts as long as the game's sessions do.

    Args:
        slug: Game slug.

    Returns:
        The created session, HTTP 201.

    Raises:
        UnauthorizedError: If the caller is neither the GM nor an admin.
        ValidationError: Invalid body, end before start or over 24 hours,
            ``INVALID_DURATION``, or ``GAME_DRAFT`` (a draft gets its first session when published).
        SessionConflictError: Overlaps another session of the game (409).
    """
    game, user = _require_game_editor(slug)
    body = load_json_body(session_schema)
    start = to_utc(body["start"])
    end = resolve_session_end(
        start,
        to_utc(body["end"]) if "end" in body else None,
        body.get("duration"),
        timedelta(hours=float(game.session_length)),
    )
    session = session_service.create(
        game, start, end, SessionChange(notify=True, actor_id=user.id)
    )
    return jsonify(session.to_dict()), 201


@sessions_bp.route("/games/<slug>/sessions/<int:session_id>/", methods=["PATCH"])
@api_login_required
def update_session(slug, session_id):
    """Reschedule a session; an omitted ``start``/``end`` keeps its value.

    A ``duration`` (``"2h30"``) sets the end from the start, unless ``end`` is given.

    Args:
        slug: Game slug.
        session_id: Session ID (must belong to the game).

    Returns:
        The updated session, HTTP 200.

    Raises:
        NotFoundError: No such session under this game.
        UnauthorizedError: If the caller is neither the GM nor an admin.
        ValidationError: Invalid body, end before start or over 24 hours, or
            ``INVALID_DURATION``.
        SessionConflictError: Overlaps another session of the game (409).
    """
    game, user = _require_game_editor(slug)
    session = session_service.get_for_game(game, session_id)
    body = load_json_body(session_schema, partial=True)
    start = to_utc(body["start"]) if "start" in body else session.start
    end = resolve_session_end(
        start,
        to_utc(body["end"]) if "end" in body else None,
        body.get("duration"),
        session.end - start,
    )
    session = session_service.update(
        session, start, end, SessionChange(notify=True, actor_id=user.id)
    )
    return jsonify(session.to_dict())


@sessions_bp.route("/games/<slug>/sessions/<int:session_id>/", methods=["DELETE"])
@api_login_required
def delete_session(slug, session_id):
    """Cancel a session.

    Args:
        slug: Game slug.
        session_id: Session ID (must belong to the game).

    Returns:
        Empty body, HTTP 204.

    Raises:
        NotFoundError: No such session under this game.
        UnauthorizedError: If the caller is neither the GM nor an admin.
    """
    game, user = _require_game_editor(slug)
    session = session_service.get_for_game(game, session_id)
    session_service.delete(session, notify=True, actor_id=user.id)
    return "", 204

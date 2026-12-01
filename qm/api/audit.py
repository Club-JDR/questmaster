"""Read-only audit endpoints: application logs (``app_log.view``) and game events (``game_event.view``)."""

import logging

from flask import Blueprint, request

from config.constants import EVENT_ACTIONS
from core.exceptions import ValidationError
from core.models import GameEvent
from core.permissions import APP_LOG_VIEW, GAME_EVENT_VIEW
from core.repositories.list_filters import AppLogFilters, GameEventFilters
from core.services.app_log import AppLogService
from core.services.game_event import GameEventService
from qm.api.auth import api_permission_required
from qm.api.pagination import paginated_response, parse_pagination_args
from qm.api.query_args import choices_arg, search_arg, text_arg, utc_arg

audit_bp = Blueprint("api_audit", __name__)

app_log_service = AppLogService()
game_event_service = GameEventService()

#: Levels the log filter accepts, in increasing severity.
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


def _game_event_dict(event: GameEvent) -> dict:
    """A game event for the audit trail: who acted (public) and on which game."""
    return {
        **event.to_dict(),
        "user": event.user.to_public_dict() if event.user else None,
        "game": {"id": event.game.id, "slug": event.game.slug, "name": event.game.name},
    }


@audit_bp.route("/app-logs/", methods=["GET"])
@api_permission_required(APP_LOG_VIEW)
def list_app_logs():
    """List the application log records, newest first, paginated.

    Query parameters:
        page, per_page: Pagination.
        level: Minimum level (``DEBUG`` … ``CRITICAL``).
        start, end: ISO 8601 bounds (no offset = UTC).
        logger: Logger name substring.
        search: Matched against the message, the logger and the trace id.

    Returns:
        Paginated JSON envelope of log records.

    Raises:
        ValidationError: If ``level``, ``start`` or ``end`` is invalid.
    """
    page, per_page = parse_pagination_args()
    level = (request.args.get("level") or "").strip().upper()
    if level and level not in LOG_LEVELS:
        raise ValidationError("Unknown log level.", field="level")
    filters = AppLogFilters(
        level_no=logging.getLevelNamesMapping()[level] if level else None,
        start=utc_arg("start"),
        end=utc_arg("end"),
        logger=(request.args.get("logger") or "").strip() or None,
        search=search_arg(),
    )
    pagination = app_log_service.list_paginated(page, per_page, filters)
    return paginated_response(
        [record.to_dict() for record in pagination.items], pagination.total, page, per_page
    )


@audit_bp.route("/game-events/", methods=["GET"])
@api_permission_required(GAME_EVENT_VIEW)
def list_game_events():
    """List the game event audit trail across all games, newest first, paginated.

    Query parameters:
        page, per_page: Pagination.
        search: Matched against the action, the description, the game slug and the user.
        action: One or more actions (any of them).
        user: Text the acting user's name contains.
        game: Text the game's name or slug contains.
        start, end: ISO 8601 bounds (no offset = UTC).

    Returns:
        Paginated JSON envelope of game events, each with its ``user`` (public,
        or null) and its ``game`` (id, slug, name).

    Raises:
        ValidationError: If an action, ``start`` or ``end`` is invalid.
    """
    page, per_page = parse_pagination_args()
    filters = GameEventFilters(
        search=search_arg(),
        actions=choices_arg("action", EVENT_ACTIONS),
        user=text_arg("user"),
        game=text_arg("game"),
        start=utc_arg("start"),
        end=utc_arg("end"),
    )
    pagination = game_event_service.list_paginated(page=page, per_page=per_page, filters=filters)
    return paginated_response(
        [_game_event_dict(event) for event in pagination.items], pagination.total, page, per_page
    )

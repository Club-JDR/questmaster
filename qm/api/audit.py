"""Read-only audit endpoints: application logs (``app_log.view``) and game events (``game_event.view``)."""

import logging
from datetime import datetime, timezone

from flask import Blueprint, request

from core.exceptions import ValidationError
from core.models import GameEvent
from core.services.app_log import AppLogService
from core.services.game_event import GameEventService
from qm.api.auth import api_permission_required
from qm.api.pagination import paginated_response, parse_pagination_args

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


def _search_arg() -> str | None:
    return (request.args.get("search") or "").strip() or None


def _utc_arg(name: str) -> datetime | None:
    """Parse an ISO 8601 query parameter as UTC (no offset = UTC, like the stored logs).

    Args:
        name: Query parameter name.

    Returns:
        The aware datetime, or None when absent.

    Raises:
        ValidationError: If the value is not an ISO 8601 datetime.
    """
    raw = (request.args.get(name) or "").strip()
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        raise ValidationError("Invalid datetime.", field=name) from None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


@audit_bp.route("/app-logs/", methods=["GET"])
@api_permission_required("app_log.view")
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
    pagination = app_log_service.list_paginated(
        page=page,
        per_page=per_page,
        level_no=logging.getLevelNamesMapping()[level] if level else None,
        start=_utc_arg("start"),
        end=_utc_arg("end"),
        logger=(request.args.get("logger") or "").strip() or None,
        search=_search_arg(),
    )
    return paginated_response(
        [record.to_dict() for record in pagination.items], pagination.total, page, per_page
    )


@audit_bp.route("/game-events/", methods=["GET"])
@api_permission_required("game_event.view")
def list_game_events():
    """List the game event audit trail across all games, newest first, paginated.

    Query parameters:
        page, per_page: Pagination.
        search: Matched against the action, the description, the game slug and the user.

    Returns:
        Paginated JSON envelope of game events, each with its ``user`` (public,
        or null) and its ``game`` (id, slug, name).
    """
    page, per_page = parse_pagination_args()
    pagination = game_event_service.list_paginated(
        page=page, per_page=per_page, search=_search_arg()
    )
    return paginated_response(
        [_game_event_dict(event) for event in pagination.items], pagination.total, page, per_page
    )

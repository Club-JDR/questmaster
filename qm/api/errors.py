"""JSON error handling for the QuestMaster API.

Every error raised under ``/api/`` answers with the same JSON envelope,
``{"error": <message>, "code": <CODE>, "details": {...}?}``. The handlers are
scoped to the API blueprint (registered by ``create_api_blueprint()``), so the
server-rendered views keep their HTML error pages (``qm.views.errors``) and
neither package imports the other.

Blueprint error handlers only see errors raised by the blueprint's own views;
a URL that matches no route (404) or no method (405) fails during routing,
before any blueprint is known. ``_json_routing_error`` covers those by
answering routing errors for ``/api/`` paths from a ``before_app_request``
hook.
"""

import logging

from flask import Blueprint, jsonify, request
from werkzeug.exceptions import HTTPException, InternalServerError, default_exceptions

from core.exceptions import DatabaseError, DiscordAPIError, QuestMasterError

logger = logging.getLogger(__name__)

API_PATH_PREFIX = "/api/"

# Werkzeug exception names → API error codes kept from the former handlers.
_HTTP_CODES = {
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
}


def _http_error_response(exc: HTTPException):
    """Serialise a Werkzeug HTTP exception as the API's JSON error envelope.

    Args:
        exc: The HTTP exception (``abort(404)``, a routing error, ...).

    Returns:
        Tuple of (JSON response, status code).
    """
    status = exc.code or 500
    code = _HTTP_CODES.get(status) or exc.name.upper().replace(" ", "_").replace("'", "")
    response = jsonify({"error": exc.description, "code": code})
    valid_methods = getattr(exc, "valid_methods", None)
    if status == 405 and valid_methods:
        response.headers["Allow"] = ", ".join(valid_methods)
    return response, status


def handle_discord_api_error(exc: DiscordAPIError):
    """Answer a Discord API failure with a generic 502 (no Discord details leak).

    Args:
        exc: The Discord API error.

    Returns:
        Tuple of (JSON response, 502).
    """
    logger.error("Discord API error: %s", exc)
    return jsonify({"error": "Discord API error", "code": "DISCORD_API_ERROR"}), 502


def handle_database_error(exc: DatabaseError):
    """Answer a database failure with a generic 500.

    Args:
        exc: The database error.

    Returns:
        Tuple of (JSON response, 500).
    """
    logger.error("Database error: %s", exc)
    return jsonify({"error": "Internal server error", "code": "DATABASE_ERROR"}), 500


def handle_questmaster_error(exc: QuestMasterError):
    """Answer a domain error with its own message, code and HTTP status.

    Args:
        exc: Any ``QuestMasterError`` (validation, not found, unauthorized, game rules).

    Returns:
        Tuple of (JSON response, status code).
    """
    return jsonify(exc.to_dict()), exc.http_status or 500


def handle_http_exception(exc: HTTPException):
    """Answer an HTTP exception raised by an API view (``abort(...)``).

    Args:
        exc: The HTTP exception.

    Returns:
        Tuple of (JSON response, status code).
    """
    return _http_error_response(exc)


def handle_server_error(exc: InternalServerError):
    """Answer an unhandled exception with a generic 500.

    Args:
        exc: The wrapped internal server error.

    Returns:
        Tuple of (JSON response, 500).
    """
    return jsonify({"error": "Internal server error", "code": "INTERNAL_ERROR"}), 500


def _json_routing_error():
    """Answer a routing failure (no such URL or method) under ``/api/`` as JSON.

    Runs before every request; does nothing unless routing failed for an API
    path. Redirects raised by routing (code < 400) are left to Flask.

    Returns:
        The JSON error response, or None to let the request proceed.
    """
    exc = request.routing_exception
    if exc is None or not request.path.startswith(API_PATH_PREFIX):
        return None
    if not isinstance(exc, HTTPException) or (exc.code or 0) < 400:
        return None
    return _http_error_response(exc)


def register_error_handlers(bp: Blueprint) -> None:
    """Register the API's JSON error handlers on its top-level blueprint.

    Handlers registered on the parent blueprint also apply to the views of its
    nested blueprints. The more specific classes are listed explicitly so their
    generic messages win over the ``QuestMasterError`` catch-all. HTTP errors
    are registered per status code: Flask looks up code-specific handlers
    (including the app-wide HTML ones of ``qm.views.errors``) before
    class-based ones, so a generic ``HTTPException`` handler alone would lose
    to the HTML 404 page.

    Args:
        bp: The ``/api/v1`` blueprint.
    """
    bp.register_error_handler(DiscordAPIError, handle_discord_api_error)
    bp.register_error_handler(DatabaseError, handle_database_error)
    bp.register_error_handler(QuestMasterError, handle_questmaster_error)
    for status in default_exceptions:
        if status >= 400 and status != InternalServerError.code:
            bp.register_error_handler(status, handle_http_exception)
    bp.register_error_handler(InternalServerError, handle_server_error)
    bp.before_app_request(_json_routing_error)

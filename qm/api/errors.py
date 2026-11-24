"""JSON error handling, app-wide.

Every error answers with the same JSON envelope,
``{"error": <message>, "code": <CODE>, "details": {...}?}``, a URL matching no
route (404) or no method (405) included: the app serves no page.
"""

import logging

from flask import Flask, jsonify
from sqlalchemy.exc import DataError, IntegrityError
from werkzeug.exceptions import HTTPException, InternalServerError

from core.exceptions import DatabaseError, DiscordAPIError, QuestMasterError
from core.extensions import db

logger = logging.getLogger(__name__)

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


def handle_data_error(exc: DataError):
    """Answer a value the database cannot hold (unknown enum, NUL, huge number) with a 400.

    Args:
        exc: The database's refusal.

    Returns:
        Tuple of (JSON response, 400).
    """
    db.session.rollback()
    logger.info("Value refused by the database: %s", type(exc.orig).__name__)
    return jsonify({"error": "Invalid value", "code": "VALIDATION_ERROR"}), 400


def handle_integrity_error(exc: IntegrityError):
    """Answer a reference to a missing row, or a duplicate, with a 409.

    Args:
        exc: The database's refusal.

    Returns:
        Tuple of (JSON response, 409).
    """
    db.session.rollback()
    logger.warning("Integrity error: %s", exc.orig)
    return jsonify({"error": "Conflicting data", "code": "CONFLICT"}), 409


def handle_questmaster_error(exc: QuestMasterError):
    """Answer a domain error with its own message, code and HTTP status.

    Args:
        exc: Any ``QuestMasterError`` (validation, not found, unauthorized, game rules).

    Returns:
        Tuple of (JSON response, status code).
    """
    response = jsonify(exc.to_dict())
    if "retry_after" in exc.details:
        response.headers["Retry-After"] = str(exc.details["retry_after"])
    return response, exc.http_status or 500


def handle_http_exception(exc: HTTPException):
    """Answer an HTTP exception (``abort(...)``, or a routing failure).

    Args:
        exc: The HTTP exception.

    Returns:
        Tuple of (JSON response, status code), or the exception itself when
        it is not an error (a redirect).
    """
    if exc.code is not None and exc.code < 400:
        return exc
    return _http_error_response(exc)


def handle_server_error(exc: InternalServerError):
    """Answer an unhandled exception with a generic 500.

    Args:
        exc: The wrapped internal server error.

    Returns:
        Tuple of (JSON response, 500).
    """
    return jsonify({"error": "Internal server error", "code": "INTERNAL_ERROR"}), 500


def register_error_handlers(app: Flask) -> None:
    """Register the JSON error handlers on the app.

    The more specific classes are listed explicitly so their generic messages
    win over the ``QuestMasterError`` catch-all.

    Args:
        app: The application to configure.
    """
    app.register_error_handler(DiscordAPIError, handle_discord_api_error)
    app.register_error_handler(DatabaseError, handle_database_error)
    app.register_error_handler(DataError, handle_data_error)
    app.register_error_handler(IntegrityError, handle_integrity_error)
    app.register_error_handler(QuestMasterError, handle_questmaster_error)
    app.register_error_handler(HTTPException, handle_http_exception)
    app.register_error_handler(InternalServerError, handle_server_error)

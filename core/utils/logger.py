"""Logging utility helpers.

Request context (trace_id, user_id, endpoint) is injected on every handler by
``core.logging_config.ContextFilter``, so callers just use a plain
``logging.getLogger(__name__)`` module logger — no adapter or shared logger
instance needed.
"""

import logging

logger = logging.getLogger(__name__)


def sanitize_log_value(value: object) -> str:
    """Sanitize a user-controlled value for safe logging.

    Strips characters that could forge or break log lines (CR, LF and other
    control characters), mitigating log injection from user-supplied data.

    Args:
        value: Value to sanitize (coerced to ``str``).

    Returns:
        A single-line string safe to embed in a log message.
    """
    return "".join(c for c in str(value) if c.isprintable())


def log_game_event(action, game_id, description=None, user_id=None, commit=True):
    """Convenience wrapper to log a game event via GameEventService.

    Args:
        action: Event action type.
        game_id: ID of the related game.
        description: Optional event description.
        user_id: Optional ID of the user that performed the action.
        commit: True (default) after the action's own commit: a failure is logged and
            never fails the action. False inside its transaction: the event commits with it.
    """
    from sqlalchemy.exc import SQLAlchemyError

    from core.extensions import db
    from core.services.game_event import GameEventService

    if not commit:
        GameEventService().log_event(action, game_id, description, user_id, commit=False)
        return
    try:
        GameEventService().log_event(action, game_id, description, user_id)
    except SQLAlchemyError:
        db.session.rollback()
        logger.exception(f"Event '{action}' of game {game_id} could not be recorded")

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


def log_game_event(
    action: str,
    game_id: int,
    description: str | None = None,
    user_id: str | None = None,
    *,
    commit: bool = False,
) -> None:
    """Record a game event in the audit trail (``game_event``).

    By default the event joins the caller's transaction: call it before the action's
    ``commit()``, so the action and its event are written together or not at all.

    Args:
        action: Event action type.
        game_id: ID of the related game.
        description: Optional event description.
        user_id: Optional ID of the user that performed the action.
        commit: True only for an action outside the database that already happened (a
            Discord message sent): the event commits alone, and a failure is logged
            without failing the action.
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

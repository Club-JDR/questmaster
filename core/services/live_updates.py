"""Tell the open pages that a game changed, once the change is committed.

Signals, not data: ``{"game": <id>, "rev": <ms>}`` on the Redis channel
``LIVE_EVENTS_CHANNEL``, which the ``events`` container (``asgi_events.py``) passes
on to the browsers as server-sent events; a page then reloads what it shows through
the API. Every write path flushes through the ORM session, so the signals are found
there rather than asked of each service: a flush queues the published games it
touched in ``session.info``, the commit publishes them, a rollback drops them.
Publishing before the commit would have the pages reload the old state.

Best effort: a lost signal only delays a page until its next poll, so a Redis
failure is logged and never fails the request.
"""

import json
import logging
import time
from collections.abc import Iterable

import redis
from flask import current_app, has_app_context
from sqlalchemy import event
from sqlalchemy.orm import Session, scoped_session

from config.constants import GAME_STATUS_DRAFT, LIVE_EVENTS_CHANNEL
from core.models import DiscordTask, Game, GameSession, GameViewer
from core.models.discord_task import SETUP_GAME_RESOURCES_TASK

logger = logging.getLogger(__name__)

#: ``session.info`` key of the game ids waiting for the commit.
PENDING_KEY = "live_updates.games"
# A commit must never wait on a struggling Redis.
SOCKET_TIMEOUT_SECONDS = 0.5


def queue_game_change(session: Session, game_id: int) -> None:
    """Signal a game's change once the session commits.

    The flush listener calls it for every change it sees; call it only for a
    change that does not go through the ORM.

    Args:
        session: The session the change is made in.
        game_id: The game's primary key.
    """
    session.info.setdefault(PENDING_KEY, set()).add(game_id)


class LiveUpdateService:
    """Publish game changes on Redis."""

    _client: redis.Redis | None = None

    @property
    def client(self) -> redis.Redis:
        """The cache's Redis server (connected on first use).

        Returns:
            The Redis client, shared by every instance.
        """
        if LiveUpdateService._client is None:
            config = current_app.config
            LiveUpdateService._client = redis.Redis(
                host=config["CACHE_REDIS_HOST"],
                port=config["CACHE_REDIS_PORT"],
                db=config["CACHE_REDIS_DB"],
                socket_timeout=SOCKET_TIMEOUT_SECONDS,
                socket_connect_timeout=SOCKET_TIMEOUT_SECONDS,
            )
        return LiveUpdateService._client

    def publish(self, game_ids: Iterable[int]) -> None:
        """Signal that games changed, one message each (ascending ids).

        Args:
            game_ids: The games' primary keys.
        """
        if not current_app.config["LIVE_UPDATES_ENABLED"]:
            return
        rev = time.time_ns() // 1_000_000
        try:
            pipeline = self.client.pipeline(transaction=False)
            for game_id in sorted(game_ids):
                pipeline.publish(LIVE_EVENTS_CHANNEL, json.dumps({"game": game_id, "rev": rev}))
            pipeline.execute()
        except (redis.RedisError, OSError) as exc:
            logger.warning(f"Live updates of games {sorted(game_ids)} not sent: {exc}")


def _game_status(session: Session, game_id: int) -> str | None:
    """A game's status if the session holds it (never a query: we are in a flush)."""
    game = session.identity_map.get(session.identity_key(Game, game_id))
    return game.status if isinstance(game, Game) else None


def _changed_game(session: Session, obj: object) -> int | None:
    """The published game a flushed object belongs to, if any."""
    if isinstance(obj, Game):
        return obj.id if obj.status != GAME_STATUS_DRAFT else None
    if isinstance(obj, DiscordTask):
        # The setup's progress is the page's "Discord" status (pending → done or failed).
        if obj.task_type != SETUP_GAME_RESOURCES_TASK:
            return None
        game_id = obj.game_id
    elif isinstance(obj, (GameSession, GameViewer)):
        game_id = obj.game_id
    else:
        return None
    if game_id is None:
        return None
    # A game not in the session is signalled anyway: one reload too many is harmless.
    return game_id if _game_status(session, game_id) != GAME_STATUS_DRAFT else None


def _collect(session: Session, _flush_context) -> None:
    """``after_flush``: queue the published games the flush touched."""
    dirty = (obj for obj in session.dirty if session.is_modified(obj))
    for group in (session.new, dirty, session.deleted):
        for obj in group:
            game_id = _changed_game(session, obj)
            if game_id is not None:
                queue_game_change(session, game_id)


def _publish(session: Session) -> None:
    """``after_commit``: publish what the transaction changed."""
    game_ids = session.info.pop(PENDING_KEY, None)
    if game_ids and has_app_context():
        LiveUpdateService().publish(game_ids)


def _drop(session: Session, _previous_transaction) -> None:
    """``after_soft_rollback``: nothing changed after all."""
    session.info.pop(PENDING_KEY, None)


def register_live_updates(session: scoped_session) -> None:
    """Listen to a session's flushes and commits (idempotent).

    Args:
        session: The app's scoped session (``db.session``); its session class is
            the one listened to.
    """
    for name, listener in (
        ("after_flush", _collect),
        ("after_commit", _publish),
        ("after_soft_rollback", _drop),
    ):
        if not event.contains(session, name, listener):
            event.listen(session, name, listener)

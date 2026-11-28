"""How often each redirection of the public site is served.

The site never writes to the database: each served redirection is counted in a
Redis hash (``record``, from the anonymous ``/public/redirect/``), and the
scheduler adds the counts to ``redirect.hits`` / ``last_hit_at`` (``flush``).
Best effort: without Redis a hit is not counted, the visitor is still redirected.
"""

import logging
from datetime import datetime, timezone

import redis
from flask import current_app

from core.extensions import db
from core.repositories.redirect import RedirectRepository
from core.utils.timezone import now_utc

logger = logging.getLogger(__name__)

#: Hits not yet in the database: ``count:<source_path>`` and ``last:<source_path>`` fields.
HITS_KEY = "QuestMaster:redirect-hits"
#: The hits a flush is adding to the database (kept until committed).
FLUSHING_KEY = "QuestMaster:redirect-hits:flushing"
# A visitor's redirection must never wait on a struggling Redis.
SOCKET_TIMEOUT_SECONDS = 0.5


class RedirectHitService:
    """Count the redirections served, then store the counts."""

    _client: redis.Redis | None = None

    def __init__(self, repository: RedirectRepository | None = None):
        self.repo = repository or RedirectRepository()

    @property
    def client(self) -> redis.Redis:
        """The cache's Redis server (connected on first use).

        Returns:
            The Redis client, shared by every instance.
        """
        if RedirectHitService._client is None:
            config = current_app.config
            RedirectHitService._client = redis.Redis(
                host=config["CACHE_REDIS_HOST"],
                port=config["CACHE_REDIS_PORT"],
                db=config["CACHE_REDIS_DB"],
                socket_timeout=SOCKET_TIMEOUT_SECONDS,
                socket_connect_timeout=SOCKET_TIMEOUT_SECONDS,
                decode_responses=True,
            )
        return RedirectHitService._client

    def record(self, source_path: str) -> None:
        """Count one serving of a redirection.

        Args:
            source_path: The redirection's source path, as stored.
        """
        try:
            pipeline = self.client.pipeline()
            pipeline.hincrby(HITS_KEY, f"count:{source_path}", 1)
            pipeline.hset(HITS_KEY, f"last:{source_path}", now_utc().timestamp())
            pipeline.execute()
        except redis.RedisError as exc:
            logger.warning(f"Redirect hit not counted: {exc}")

    def _take_pending(self) -> dict[str, str]:
        """Move the counted hits aside for this flush, after a failed flush's.

        A flush that failed before its commit left its hits under ``FLUSHING_KEY``:
        they are flushed first, the newer ones on the next run.

        Returns:
            The hash fields to add to the database.
        """
        if not self.client.exists(FLUSHING_KEY):
            try:
                self.client.rename(HITS_KEY, FLUSHING_KEY)
            except redis.ResponseError:  # no hit since the last flush
                return {}
        return self.client.hgetall(FLUSHING_KEY)

    def flush(self) -> int:
        """Add the hits counted in Redis to the redirections.

        A redirection deleted in between is skipped.

        Returns:
            Number of redirections updated.

        Raises:
            redis.RedisError: If Redis cannot be read (the hits stay there).
        """
        fields = self._take_pending()
        updated = 0
        for field, value in fields.items():
            kind, _, source_path = field.partition(":")
            if kind != "count":
                continue
            last = fields.get(f"last:{source_path}")
            last_hit_at = datetime.fromtimestamp(float(last), timezone.utc) if last else now_utc()
            updated += self.repo.add_hits(source_path, int(value), last_hit_at)
        if fields:
            db.session.commit()
            self.client.delete(FLUSHING_KEY)
        return updated

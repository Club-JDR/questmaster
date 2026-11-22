"""Redis set of the users whose Discord profile a request found missing from Redis.

Requests never call Discord (see ``core.models.user.ProfileLookup``): they add
the users they could not resolve here, and the scheduler refreshes them first
(``qm.scheduler.refresh_missing_profiles``). A set, so a user seen on many
pages is queued once.
"""

import logging
from collections.abc import Iterable, Mapping
from typing import Any, Self

import redis

logger = logging.getLogger(__name__)

QUEUE_KEY = "QuestMaster:profile_refresh_queue"
# A request's teardown must never wait on a struggling Redis.
SOCKET_TIMEOUT_SECONDS = 0.5


class ProfileRefreshQueue:
    """Queue of user IDs whose Discord profile should be refreshed soon."""

    def __init__(self, client: redis.Redis):
        self.client = client

    @classmethod
    def from_config(cls, config: Mapping[str, Any]) -> Self:
        """Connect to the cache's Redis server.

        Args:
            config: The Flask app config (``CACHE_REDIS_HOST``/``_PORT``/``_DB``).

        Returns:
            A queue on that server.
        """
        client = redis.Redis(
            host=config["CACHE_REDIS_HOST"],
            port=config["CACHE_REDIS_PORT"],
            db=config["CACHE_REDIS_DB"],
            socket_timeout=SOCKET_TIMEOUT_SECONDS,
            socket_connect_timeout=SOCKET_TIMEOUT_SECONDS,
        )
        return cls(client)

    def push(self, user_ids: Iterable[str]) -> None:
        """Queue users for a refresh; best effort, a Redis error is only logged.

        Args:
            user_ids: Discord user IDs.
        """
        ids = list(user_ids)
        if not ids:
            return
        try:
            self.client.sadd(QUEUE_KEY, *ids)
        except redis.RedisError as exc:
            logger.warning(f"Could not queue {len(ids)} profile refreshes: {exc}")

    def pop(self, count: int) -> list[str]:
        """Take up to ``count`` queued users off the queue.

        Args:
            count: Largest number of users to take.

        Returns:
            Their Discord user IDs, in no particular order.
        """
        return [raw.decode() for raw in self.client.spop(QUEUE_KEY, count) or []]

    def size(self) -> int:
        """Return how many users are waiting for a refresh.

        Returns:
            The queue length.
        """
        return self.client.scard(QUEUE_KEY)

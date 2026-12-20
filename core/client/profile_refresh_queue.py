"""Redis set of the users whose Discord profile a request found missing from Redis.

Requests never call Discord (see ``core.models.user.ProfileLookup``): they add
the users they could not resolve here, and the scheduler refreshes them first
(``qm.scheduler.refresh_missing_profiles``). A set, so a user seen on many
pages is queued once.
"""

import logging
import random
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Self

import redis

from core.utils.redis_client import REDIS_ERRORS, cache_redis

logger = logging.getLogger(__name__)

QUEUE_KEY = "QuestMaster:profile_refresh_queue"
#: The last user whose turn came (``next_in_turn``).
TURN_KEY = "QuestMaster:profile_refresh_turn"


def take_turn(user_ids: Iterable[str], last: str | None, count: int) -> list[str]:
    """The next users after ``last``, in id order, starting over past the end.

    Args:
        user_ids: Everyone whose turn comes.
        last: The last one whose turn came (None: start from the beginning).
        count: Largest number of users to take.

    Returns:
        Their ids, each once.
    """
    ordered = sorted(user_ids)
    after = [user_id for user_id in ordered if last is None or user_id > last]
    return [*after, *ordered[: len(ordered) - len(after)]][:count]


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
        return cls(cache_redis(config))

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
        except REDIS_ERRORS as exc:
            logger.warning(f"Could not queue {len(ids)} profile refreshes: {exc}")

    def pop(self, count: int) -> list[str]:
        """Take up to ``count`` queued users off the queue.

        Args:
            count: Largest number of users to take.

        Returns:
            Their Discord user IDs, in no particular order.
        """
        return [raw.decode() for raw in self.client.spop(QUEUE_KEY, count) or []]

    def next_in_turn(self, user_ids: Sequence[str], count: int) -> list[str]:
        """Take users in turn, so that everyone's comes; at random when Redis fails.

        Args:
            user_ids: Everyone whose turn comes.
            count: Largest number of users to take.

        Returns:
            Their Discord user IDs.
        """
        try:
            raw = self.client.get(TURN_KEY)
            turn = take_turn(user_ids, raw.decode() if raw else None, count)
            if turn:
                self.client.set(TURN_KEY, turn[-1])
            return turn
        except REDIS_ERRORS as exc:
            logger.warning(f"Could not read whose profile is next: {exc}")
            return random.sample(user_ids, min(count, len(user_ids)))

    def size(self) -> int:
        """Return how many users are waiting for a refresh.

        Returns:
            The queue length.
        """
        return self.client.scard(QUEUE_KEY)

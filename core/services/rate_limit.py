"""How often someone may do what costs Discord a call or a person their attention.

Fixed windows counted in Redis, shared by every worker. Best effort: without
Redis nothing is limited, the action matters more than its limit.
"""

import ipaddress
import logging
from dataclasses import dataclass
from datetime import timedelta

import redis
from flask import current_app

from core.exceptions import RateLimitedError
from core.utils.logger import sanitize_log_value
from core.utils.redis_client import REDIS_ERRORS, cache_redis

logger = logging.getLogger(__name__)

KEY_PREFIX = "QuestMaster:rate:"


@dataclass(frozen=True)
class RateLimit:
    """A number of actions per window.

    Attributes:
        scope: What is counted.
        count: Actions allowed per window.
        window: Length of the window, from the first action.
    """

    scope: str
    count: int
    window: timedelta


#: Discord logins and token exchanges, per client address.
AUTH_LIMIT = RateLimit("auth", 20, timedelta(minutes=1))
#: Reports to the admins, per member.
ALERT_LIMIT = RateLimit("alert", 5, timedelta(minutes=10))
#: Messages to a game's players, per sender.
NOTIFY_LIMIT = RateLimit("notify", 10, timedelta(minutes=10))
#: Messages to several games' channels at once, per admin.
BROADCAST_LIMIT = RateLimit("broadcast", 5, timedelta(minutes=10))
#: Kudos left (or rewritten), per member.
KUDOS_LIMIT = RateLimit("kudos", 20, timedelta(minutes=10))
#: Failed Discord setups tried again, per member, whatever the game.
SETUP_RETRY_LIMIT = RateLimit("setup-retry", 5, timedelta(hours=1))
#: Checkouts opened or confirmed from the return page, per member (each one calls HelloAsso).
PAYMENT_LIMIT = RateLimit("payment", 10, timedelta(minutes=10))
#: HelloAsso notifications, per client address: the webhook is public and each call
#: reads HelloAsso back, where HelloAsso itself sends a few a day.
PAYMENT_WEBHOOK_LIMIT = RateLimit("payment-webhook", 60, timedelta(minutes=1))
#: Answers to « Cette réponse vous a-t-elle aidé ? », per client address (public).
HELP_FEEDBACK_LIMIT = RateLimit("help-feedback", 20, timedelta(minutes=10))
#: Unanswered help searches recorded, per client address (public): beyond, not recorded.
HELP_UNANSWERED_LIMIT = RateLimit("help-unanswered", 30, timedelta(minutes=10))


class RateLimitService:
    """Count actions and refuse those over their limit."""

    #: Set by the tests to another client; None: the cache's.
    _client: redis.Redis | None = None

    @property
    def client(self) -> redis.Redis:
        """The cache's Redis server (connected on first use).

        Returns:
            The Redis client, shared by the process.
        """
        return RateLimitService._client or cache_redis(current_app.config)

    def hit(self, limit: RateLimit, key: str) -> None:
        """Count an action about to be done.

        Args:
            limit: The limit it falls under.
            key: Who does it (member id, client address).

        Raises:
            RateLimitedError: If they already did it as often as allowed.
        """
        if not current_app.config["RATE_LIMITS_ENABLED"]:
            return
        name = f"{KEY_PREFIX}{limit.scope}:{key}"
        try:
            pipeline = self.client.pipeline()
            pipeline.incr(name)
            pipeline.expire(name, int(limit.window.total_seconds()), nx=True)
            pipeline.ttl(name)
            count, _, ttl = pipeline.execute()
        except REDIS_ERRORS as exc:
            logger.warning(f"Rate limit '{limit.scope}' not checked: {exc}")
            return
        if count > limit.count:
            if count == limit.count + 1:  # once per window: a flood must not flood the logs
                logger.warning(f"Rate limit '{limit.scope}' hit by {sanitize_log_value(key)}")
            raise RateLimitedError("Too many requests.", retry_after=max(1, ttl))

    def hit_from_address(self, limit: RateLimit, address: str | None) -> None:
        """Count an action of an anonymous client; an IPv6 network (/64) is one client.

        Args:
            limit: The limit it falls under.
            address: The client's address.

        Raises:
            RateLimitedError: If it already did it as often as allowed.
        """
        self.hit(limit, _client_key(address))

    def reset(self) -> None:
        """Forget every count (E2E seed)."""
        for name in self.client.scan_iter(f"{KEY_PREFIX}*"):
            self.client.delete(name)


def _client_key(address: str | None) -> str:
    try:
        ip = ipaddress.ip_address(address or "")
    except ValueError:
        return "unknown"
    if ip.version == 6 and ip.ipv4_mapped is None:
        return str(ipaddress.ip_network((ip, 64), strict=False).network_address)
    return str(ip)

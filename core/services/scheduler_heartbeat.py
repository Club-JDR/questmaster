"""Scheduler heartbeat: proof, readable from the API, that the background jobs still run.

The scheduler runs in its own container, with no web server: nothing would notice it
stopped, and the Discord outbox would silently stop draining. Each successful drain
writes the time in Redis; the API's health endpoints read it back.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from core.extensions import cache
from core.utils.timezone import now_utc

logger = logging.getLogger(__name__)

#: Cache key of the last beat (under the app's ``CACHE_KEY_PREFIX``).
HEARTBEAT_KEY = "scheduler:heartbeat"
#: Beyond this age the scheduler is reported stale (the outbox drains every 5 s).
HEARTBEAT_MAX_AGE = timedelta(minutes=2)
#: How long a beat is kept: a stopped scheduler reads "stale" (with its last beat)
#: for a week, then "missing".
_HEARTBEAT_TTL_SECONDS = int(timedelta(days=7).total_seconds())


@dataclass(frozen=True)
class SchedulerHealth:
    """What the last heartbeat says about the scheduler.

    Attributes:
        status: ``ok`` (recent beat), ``stale`` (too old), ``missing`` (none known)
            or ``error`` (the cache could not be read).
        last_beat: Time of the last beat, when known.
    """

    status: str
    last_beat: datetime | None = None

    @property
    def healthy(self) -> bool:
        """Whether the scheduler beat recently."""
        return self.status == "ok"


class SchedulerHeartbeatService:
    """Write (scheduler side) and read (API side) the scheduler's heartbeat."""

    def beat(self) -> None:
        """Record that the scheduler is alive, now.

        A cache failure is logged and swallowed: it must never stop the job that beats.
        """
        try:
            cache.set(HEARTBEAT_KEY, now_utc().isoformat(), timeout=_HEARTBEAT_TTL_SECONDS)
        except Exception:
            logger.warning("Scheduler heartbeat could not be written", exc_info=True)

    def health(self) -> SchedulerHealth:
        """Read the last heartbeat and judge it.

        Returns:
            The scheduler's health as of now.
        """
        try:
            raw = cache.get(HEARTBEAT_KEY)
        except Exception:
            logger.exception("Scheduler heartbeat could not be read")
            return SchedulerHealth("error")
        if not raw:
            return SchedulerHealth("missing")
        last_beat = datetime.fromisoformat(raw)
        status = "ok" if now_utc() - last_beat <= HEARTBEAT_MAX_AGE else "stale"
        return SchedulerHealth(status, last_beat)

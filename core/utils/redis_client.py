"""The cache's Redis server, for the code that talks to it directly.

Rate limits, live updates, redirect hits and the profile refresh queue use the
cache's server and database (``CACHE_REDIS_*``) and must never hold a request on
a struggling Redis: short timeouts, and the errors to treat as "Redis is out of
reach" in one place. One client per process and decoding mode, built on first use
(after the server forks its workers).
"""

from collections.abc import Mapping
from typing import Any

import redis

#: A request must never wait long on a struggling Redis.
SOCKET_TIMEOUT_SECONDS = 0.5
#: What a call to an unreachable or failing Redis raises (a refused socket can
#: surface as a bare ``OSError``).
REDIS_ERRORS = (redis.RedisError, OSError)

_clients: dict[tuple, redis.Redis] = {}


def cache_redis(config: Mapping[str, Any], *, decode_responses: bool = False) -> redis.Redis:
    """The client of the cache's Redis server, shared by the whole process.

    Args:
        config: The app config (``CACHE_REDIS_HOST``, ``CACHE_REDIS_PORT``, ``CACHE_REDIS_DB``).
        decode_responses: Return ``str`` rather than ``bytes``.

    Returns:
        The client (it connects on its first command).
    """
    key = (
        config["CACHE_REDIS_HOST"],
        config["CACHE_REDIS_PORT"],
        config["CACHE_REDIS_DB"],
        decode_responses,
    )
    if key not in _clients:
        host, port, db, _decode = key
        _clients[key] = redis.Redis(
            host=host,
            port=port,
            db=db,
            socket_timeout=SOCKET_TIMEOUT_SECONDS,
            socket_connect_timeout=SOCKET_TIMEOUT_SECONDS,
            decode_responses=decode_responses,
        )
    return _clients[key]

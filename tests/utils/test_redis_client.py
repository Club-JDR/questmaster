"""The shared client of the cache's Redis server."""

import redis

from core.utils import redis_client
from core.utils.redis_client import REDIS_ERRORS, SOCKET_TIMEOUT_SECONDS, cache_redis

CONFIG = {"CACHE_REDIS_HOST": "redis.test", "CACHE_REDIS_PORT": 6380, "CACHE_REDIS_DB": 3}


def setup_function():
    redis_client._clients.clear()


def test_one_client_per_process():
    assert cache_redis(CONFIG) is cache_redis(dict(CONFIG))


def test_a_client_of_its_own_per_decoding_mode():
    raw, decoded = cache_redis(CONFIG), cache_redis(CONFIG, decode_responses=True)

    assert raw is not decoded
    assert decoded.get_connection_kwargs()["decode_responses"] is True
    assert raw.get_connection_kwargs()["decode_responses"] is False


def test_the_cache_server_with_short_timeouts():
    kwargs = cache_redis(CONFIG).get_connection_kwargs()

    assert (kwargs["host"], kwargs["port"], kwargs["db"]) == ("redis.test", 6380, 3)
    assert kwargs["socket_timeout"] == kwargs["socket_connect_timeout"] == SOCKET_TIMEOUT_SECONDS


def test_another_server_another_client():
    assert cache_redis(CONFIG) is not cache_redis({**CONFIG, "CACHE_REDIS_DB": 4})


def test_a_refused_socket_counts_as_redis_out_of_reach():
    assert issubclass(redis.ConnectionError, REDIS_ERRORS)
    assert isinstance(ConnectionRefusedError(), REDIS_ERRORS)

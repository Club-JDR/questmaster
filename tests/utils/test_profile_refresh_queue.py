"""Tests for the Redis queue of profiles to refresh (real Redis, own key)."""

from unittest.mock import MagicMock, patch

import pytest
import redis

from core.client import profile_refresh_queue
from core.client.profile_refresh_queue import ProfileRefreshQueue

TEST_KEY = "QuestMaster:test_profile_refresh_queue"
TEST_TURN_KEY = "QuestMaster:test_profile_refresh_turn"


@pytest.fixture
def queue(test_app):
    """A queue on the test Redis server, under a key of its own."""
    with (
        patch.object(profile_refresh_queue, "QUEUE_KEY", TEST_KEY),
        patch.object(profile_refresh_queue, "TURN_KEY", TEST_TURN_KEY),
    ):
        queue = ProfileRefreshQueue.from_config(test_app.config)
        queue.client.delete(TEST_KEY, TEST_TURN_KEY)
        yield queue
        queue.client.delete(TEST_KEY, TEST_TURN_KEY)


def test_a_user_queued_twice_is_refreshed_once(queue):
    queue.push(["1", "2"])
    queue.push(["2", "3"])

    assert queue.size() == 3
    assert sorted(queue.pop(10)) == ["1", "2", "3"]
    assert queue.size() == 0


def test_pop_takes_at_most_count(queue):
    queue.push(["1", "2", "3"])

    assert len(queue.pop(2)) == 2
    assert queue.size() == 1


def test_pop_on_an_empty_queue(queue):
    assert queue.pop(5) == []


def test_push_never_raises_on_a_redis_error():
    client = MagicMock()
    client.sadd.side_effect = redis.ConnectionError("down")

    ProfileRefreshQueue(client).push(["1"])  # logged, not raised

    client.sadd.assert_called_once()


def test_push_of_nothing_skips_redis():
    client = MagicMock()

    ProfileRefreshQueue(client).push([])

    client.sadd.assert_not_called()


def test_everyone_gets_their_turn_whoever_comes_and_goes(queue):
    assert queue.next_in_turn(["3", "1", "2"], 2) == ["1", "2"]
    assert queue.next_in_turn(["1", "3", "4"], 2) == ["3", "4"]
    assert queue.next_in_turn(["1", "3", "4"], 5) == ["1", "3", "4"]
    assert queue.next_in_turn([], 2) == []


def test_turns_are_drawn_at_random_without_redis():
    client = MagicMock()
    client.get.side_effect = redis.ConnectionError("down")

    assert sorted(ProfileRefreshQueue(client).next_in_turn(["1", "2"], 5)) == ["1", "2"]

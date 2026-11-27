"""Live game updates: what a commit publishes on Redis (core/services/live_updates.py)."""

import json
from unittest.mock import Mock, patch

import pytest
import redis

from config.constants import LIVE_EVENTS_CHANNEL
from core.models import DiscordTask
from core.models.discord_task import SETUP_GAME_RESOURCES_TASK
from core.services.live_updates import PENDING_KEY, LiveUpdateService, queue_game_change
from tests.factories import GameFactory, GameSessionFactory


@pytest.fixture
def published(test_app):
    """Turn live updates on and record the game ids each commit publishes."""
    calls: list[set[int]] = []
    test_app.config["LIVE_UPDATES_ENABLED"] = True
    with patch.object(
        LiveUpdateService, "publish", autospec=True, side_effect=lambda _s, ids: calls.append(ids)
    ):
        yield calls
    test_app.config["LIVE_UPDATES_ENABLED"] = False


@pytest.fixture
def open_game(db_session, admin_user, default_system):
    """A published game, committed before the test looks."""
    game = GameFactory(db_session, gm_id=admin_user.id, system_id=default_system.id, status="open")
    db_session.commit()
    return game


class TestWhatIsSignalled:
    def test_a_registration_is_signalled_after_the_commit(
        self, db_session, open_game, regular_user, game_service, published
    ):
        published.clear()
        game_service.register_player(open_game.slug, regular_user.id)

        assert published == [{open_game.id}]

    def test_a_removal_is_signalled(
        self, db_session, open_game, regular_user, game_service, published
    ):
        open_game.players.append(regular_user)
        db_session.commit()
        published.clear()

        game_service.remove_player(open_game.slug, regular_user.id)

        assert published == [{open_game.id}]

    def test_nothing_before_the_commit(self, db_session, open_game, published):
        published.clear()
        open_game.description = "Changed"
        db_session.flush()

        assert published == []
        assert db_session.info[PENDING_KEY] == {open_game.id}

    def test_a_draft_says_nothing(self, db_session, sample_game, published):
        published.clear()
        sample_game.description = "Changed"
        GameSessionFactory(db_session, game_id=sample_game.id)
        db_session.commit()

        assert published == []

    def test_publishing_a_draft_is_signalled(self, db_session, sample_game, published):
        published.clear()
        sample_game.status = "open"
        db_session.commit()

        assert published == [{sample_game.id}]

    def test_a_new_session_is_signalled(self, db_session, open_game, published):
        published.clear()
        GameSessionFactory(db_session, game_id=open_game.id)
        db_session.commit()

        assert published == [{open_game.id}]

    def test_the_discord_setup_progress_is_signalled(self, db_session, open_game, published):
        task = DiscordTask(
            task_type=SETUP_GAME_RESOURCES_TASK, game_id=open_game.id, payload={"game": 1}
        )
        db_session.add(task)
        db_session.commit()
        published.clear()

        task.status = "done"
        db_session.commit()

        assert published == [{open_game.id}]

    def test_an_unchanged_game_says_nothing(self, db_session, open_game, published):
        published.clear()
        open_game.description = open_game.description  # set, but not modified
        db_session.commit()

        assert published == []

    def test_a_rollback_drops_the_signals(self, db_session, open_game, published):
        published.clear()
        open_game.description = "Changed"
        db_session.flush()
        db_session.rollback()
        db_session.commit()

        assert published == []

    def test_a_change_outside_the_orm_can_be_queued(self, db_session, open_game, published):
        published.clear()
        queue_game_change(db_session(), open_game.id)
        db_session.commit()

        assert published == [{open_game.id}]


class TestPublish:
    @pytest.fixture
    def client(self, test_app):
        """A fake Redis client, live updates on."""
        client = Mock()
        test_app.config["LIVE_UPDATES_ENABLED"] = True
        with patch.object(LiveUpdateService, "_client", client):
            yield client
        test_app.config["LIVE_UPDATES_ENABLED"] = False

    def test_one_signal_per_game(self, client):
        LiveUpdateService().publish({12, 3})

        pipeline = client.pipeline.return_value
        sent = [call.args for call in pipeline.publish.call_args_list]
        assert [channel for channel, _ in sent] == [LIVE_EVENTS_CHANNEL] * 2
        messages = [json.loads(data) for _, data in sent]
        assert [message["game"] for message in messages] == [3, 12]
        assert all(isinstance(message["rev"], int) for message in messages)
        pipeline.execute.assert_called_once()

    def test_redis_down_never_fails_the_request(self, client, caplog):
        client.pipeline.return_value.execute.side_effect = redis.ConnectionError("down")

        LiveUpdateService().publish({3})

        assert "not sent" in caplog.text

    def test_off_sends_nothing(self, client, test_app):
        test_app.config["LIVE_UPDATES_ENABLED"] = False

        LiveUpdateService().publish({3})

        client.pipeline.assert_not_called()

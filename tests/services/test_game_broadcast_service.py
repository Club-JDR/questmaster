"""Tests for GameBroadcastService: an admin's message to several games' channels."""

from uuid import uuid4

import pytest

from core.exceptions import ValidationError
from core.models import GameEvent
from core.repositories.discord_task import DiscordTaskRepository
from core.services.discord_outbox import TASK_REGISTRY, DiscordOutboxService
from core.services.game_broadcast import BroadcastReport, GameBroadcastService
from tests.factories import GameFactory


@pytest.fixture
def service(mock_discord):
    """The service under test, its outbox on the mocked DiscordService."""
    return GameBroadcastService(outbox=DiscordOutboxService(discord_service=mock_discord))


@pytest.fixture
def make(db_session, gm_user, default_system):
    """Games with a channel and a role, open unless told otherwise."""

    def _make(**overrides):
        fields = {"status": "open", "channel": str(uuid4().int)[:18], "role": "role_1"}
        return GameFactory(
            db_session, gm_id=gm_user.id, system_id=default_system.id, **{**fields, **overrides}
        )

    return _make


def _tasks(game):
    return [t for t in DiscordTaskRepository().list_for_game(game.id)]


def _run(service, game):
    for task in _tasks(game):
        TASK_REGISTRY[task.task_type](service.outbox.discord, dict(task.payload))


def test_queues_one_message_per_live_game_with_a_channel(service, make, admin_user):
    live = [make(), make(status="closed")]
    left_out = [make(status="archived"), make(status="draft"), make(channel=None)]

    report = service.send([g.id for g in live + left_out], " Toujours là ? ", admin_user.id)

    assert report == BroadcastReport(queued=2, skipped=3)
    assert [len(_tasks(g)) for g in live + left_out] == [1, 1, 0, 0, 0]
    assert GameEvent.query.filter_by(game_id=live[0].id).one().user_id == admin_user.id


@pytest.mark.parametrize("mention_players", [False, True])
def test_mentions_the_gm_and_the_players_on_demand(
    service, make, admin_user, mock_discord, mention_players
):
    game = make()
    service.send([game.id], "Toujours là ?", admin_user.id, mention_players=mention_players)
    _run(service, game)

    content, channel = mock_discord.send_message.call_args.args
    assert channel == game.channel
    assert content.startswith(f"<@{game.gm_id}>")
    assert "Toujours là ?" in content
    assert ("<@&role_1>" in content) is mention_players


def test_a_game_archived_meanwhile_gets_nothing(
    service, make, admin_user, mock_discord, db_session
):
    game = make()
    service.send([game.id], "Toujours là ?", admin_user.id)
    game.status = "archived"
    db_session.commit()
    _run(service, game)

    mock_discord.send_message.assert_not_called()


def test_a_message_too_long_for_one_game_goes_to_none(service, make, admin_user):
    games = [make(name="Court"), make(name="L" * 60)]
    with pytest.raises(ValidationError) as refused:
        service.send([g.id for g in games], "x" * 1950, admin_user.id)

    assert refused.value.code == "MESSAGE_TOO_LONG"
    assert refused.value.details["overflow"] > 0
    assert [_tasks(g) for g in games] == [[], []]


def test_an_empty_message_is_refused(service, make, admin_user):
    with pytest.raises(ValidationError):
        service.send([make().id], "  ", admin_user.id)

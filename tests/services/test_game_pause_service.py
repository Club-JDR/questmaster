"""Tests for GamePauseService: a campaign's pause, its messages and its end."""

from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

import pytest

from config.constants import DISCORD_RESUME_BUTTON_ID
from core.exceptions import DiscordAPIError, NotFoundError, ValidationError
from core.models import GameEvent
from core.repositories.discord_task import DiscordTaskRepository
from core.services.discord_outbox import DiscordOutboxService
from core.services.game_pause import GamePauseService
from core.services.game_session import GameSessionService
from core.utils.timezone import now_utc
from tests.factories import GameFactory, GameSessionFactory

# Noon in Paris, on the 10th of January 2035.
NOW = datetime(2035, 1, 10, 11, 0, tzinfo=timezone.utc)
RETURN_DAY = date(2035, 2, 1)


@pytest.fixture(autouse=True)
def clock():
    """The service's clock, set to ``NOW``."""
    with patch("core.services.game_pause.now_utc", return_value=NOW) as mocked:
        yield mocked


@pytest.fixture
def outbox(mock_discord):
    """Outbox whose executors call the mocked DiscordService."""
    mock_discord.send_embed.side_effect = [{"id": f"msg_{n}"} for n in range(1, 10)]
    return DiscordOutboxService(discord_service=mock_discord)


@pytest.fixture
def service(outbox):
    """The service under test."""
    return GamePauseService(outbox=outbox)


@pytest.fixture
def campaign(db_session, admin_user, default_system):
    """An open campaign with a channel and a role."""
    return GameFactory(
        db_session,
        gm_id=admin_user.id,
        system_id=default_system.id,
        type="campaign",
        status="open",
        channel=str(uuid4().int)[:18],
        role="role_123",
    )


def _task_types(game):
    return [task.task_type for task in DiscordTaskRepository().list_for_game(game.id)]


def _run_tasks(outbox, game):
    """Execute the game's pending tasks (the dev DB's own tasks are left alone)."""
    from core.services.discord_outbox import TASK_REGISTRY

    for task in DiscordTaskRepository().list_for_game(game.id):
        if task.status == "pending":
            TASK_REGISTRY[task.task_type](outbox.discord, dict(task.payload))
            task.status = "done"


class TestPause:
    def test_records_the_pause_and_queues_its_message(self, service, campaign, admin_user):
        game = service.pause(campaign.slug, RETURN_DAY, user_id=admin_user.id)

        assert (game.paused_at, game.paused_until) == (NOW, RETURN_DAY)
        assert game.status == "open"
        assert _task_types(game) == ["announce_game_pause"]
        event = GameEvent.query.filter_by(game_id=game.id).one()
        assert event.description == "La campagne est en pause : jusqu'au 01/02/2035."
        assert event.user_id == admin_user.id

    def test_without_a_date(self, service, campaign):
        game = service.pause(campaign.slug)

        assert game.paused_at == NOW
        assert game.paused_until is None

    def test_changing_the_day_keeps_the_start(self, service, campaign, clock):
        service.pause(campaign.slug)
        clock.return_value = NOW + timedelta(days=1)

        game = service.pause(campaign.slug, RETURN_DAY)

        assert (game.paused_at, game.paused_until) == (NOW, RETURN_DAY)
        assert len(_task_types(game)) == 2

    def test_the_same_pause_again_changes_nothing(self, service, campaign):
        service.pause(campaign.slug, RETURN_DAY)
        service.pause(campaign.slug, RETURN_DAY)

        assert len(_task_types(campaign)) == 1

    @pytest.mark.parametrize("status", ["draft", "archived"])
    def test_refuses_a_game_that_is_not_running(self, db_session, service, campaign, status):
        campaign.status = status
        db_session.commit()

        with pytest.raises(ValidationError) as refused:
            service.pause(campaign.slug)
        assert refused.value.code == "INVALID_STATUS"

    def test_refuses_a_oneshot(self, db_session, service, campaign):
        campaign.type = "oneshot"
        db_session.commit()

        with pytest.raises(ValidationError) as refused:
            service.pause(campaign.slug)
        assert refused.value.code == "NOT_A_CAMPAIGN"

    @pytest.mark.parametrize("until", [NOW.date(), NOW.date() - timedelta(days=1)])
    def test_refuses_a_day_not_to_come(self, service, campaign, until):
        with pytest.raises(ValidationError) as refused:
            service.pause(campaign.slug, until)
        assert refused.value.code == "INVALID_PAUSE_DATE"
        assert campaign.paused_at is None

    def test_unknown_game(self, service, db_session):
        with pytest.raises(NotFoundError):
            service.pause("no-such-game")


class TestResume:
    def test_clears_the_pause(self, service, campaign):
        service.pause(campaign.slug, RETURN_DAY)

        game = service.resume(campaign.slug)

        assert (game.paused_at, game.paused_until, game.pause_msg_id) == (None, None, None)
        assert _task_types(game) == ["announce_game_pause", "announce_game_resume"]

    def test_a_running_campaign_is_left_alone(self, service, campaign):
        service.resume(campaign.slug)

        assert _task_types(campaign) == []


class TestResumeDue:
    """The dev DB may hold other paused games: only this campaign is looked at."""

    def _run(self, service, campaign):
        with patch.object(service.repo, "find_pause_ended_slugs", return_value=[campaign.slug]):
            return service.resume_due()

    def test_resumes_on_the_day(self, service, campaign, clock):
        service.pause(campaign.slug, RETURN_DAY)
        clock.return_value = datetime(2035, 2, 1, 8, 0, tzinfo=timezone.utc)  # 9 a.m. in Paris

        assert self._run(service, campaign) == 1
        assert campaign.paused_at is None

    def test_waits_for_the_morning(self, service, campaign, clock):
        service.pause(campaign.slug, RETURN_DAY)
        clock.return_value = datetime(2035, 2, 1, 7, 59, tzinfo=timezone.utc)

        assert self._run(service, campaign) == 0
        assert campaign.paused_at is not None

    def test_a_day_put_off_meanwhile_is_respected(self, service, campaign):
        service.pause(campaign.slug, RETURN_DAY)

        assert self._run(service, campaign) == 0
        assert campaign.paused_at is not None

    def test_the_query_finds_only_the_days_reached(self, service, campaign):
        service.pause(campaign.slug, RETURN_DAY)

        find = service.repo.find_pause_ended_slugs
        assert campaign.slug in find(RETURN_DAY)
        assert campaign.slug not in find(RETURN_DAY - timedelta(days=1))

    def test_a_pause_without_a_day_never_ends_by_itself(self, service, campaign):
        service.pause(campaign.slug)

        assert campaign.slug not in service.repo.find_pause_ended_slugs(date(2099, 1, 1))


class TestChannelMessages:
    def test_the_pause_is_told_with_its_button(self, service, outbox, campaign, mock_discord):
        service.pause(campaign.slug, RETURN_DAY)
        _run_tasks(outbox, campaign)

        (embed, channel), options = mock_discord.send_embed.call_args
        assert channel == campaign.channel
        assert embed["title"] == "Campagne en pause jusqu'au 01/02/2035"
        assert "<@&role_123>" in embed["description"]
        button = options["components"][0]["components"][0]
        assert button["custom_id"] == DISCORD_RESUME_BUTTON_ID
        assert campaign.pause_msg_id == "msg_1"

    def test_a_new_day_replaces_the_message(self, service, outbox, campaign, mock_discord):
        service.pause(campaign.slug)
        _run_tasks(outbox, campaign)
        mock_discord.delete_message.side_effect = DiscordAPIError("gone", status_code=404)
        service.pause(campaign.slug, RETURN_DAY)
        _run_tasks(outbox, campaign)

        mock_discord.delete_message.assert_called_once_with("msg_1", campaign.channel)
        assert campaign.pause_msg_id == "msg_2"

    def test_resuming_closes_the_message_and_tells_the_channel(
        self, db_session, service, outbox, campaign, mock_discord
    ):
        start = now_utc() + timedelta(days=3)
        GameSessionFactory(
            db_session, game_id=campaign.id, start=start, end=start + timedelta(hours=3)
        )
        db_session.refresh(campaign)
        service.pause(campaign.slug)
        _run_tasks(outbox, campaign)
        service.resume(campaign.slug)
        _run_tasks(outbox, campaign)

        edited = mock_discord.edit_embed.call_args
        assert (edited.args[0], edited.kwargs["components"]) == ("msg_1", [])
        embed = mock_discord.send_embed.call_args.args[0]
        assert embed["title"] == "La campagne reprend"
        assert "Prochaine session" in embed["description"]

    def test_a_deleted_pause_message_does_not_stop_the_resumption(
        self, service, outbox, campaign, mock_discord
    ):
        service.pause(campaign.slug)
        _run_tasks(outbox, campaign)
        mock_discord.edit_embed.side_effect = DiscordAPIError("gone", status_code=404)
        service.resume(campaign.slug)
        _run_tasks(outbox, campaign)

        assert mock_discord.send_embed.call_args.args[0]["title"] == "La campagne reprend"

    def test_a_pause_already_over_is_not_told(self, service, outbox, campaign, mock_discord):
        service.pause(campaign.slug)
        service.resume(campaign.slug)
        _run_tasks(outbox, campaign)

        titles = [call.args[0]["title"] for call in mock_discord.send_embed.call_args_list]
        assert titles == ["La campagne reprend"]


class TestReminders:
    def test_none_while_paused_then_again(self, db_session, service, campaign):
        start = now_utc() + timedelta(hours=5)
        session = GameSessionFactory(
            db_session, game_id=campaign.id, start=start, end=start + timedelta(hours=3)
        )
        sessions = GameSessionService()

        service.pause(campaign.slug)
        assert session.id not in {s.id for s in sessions.get_sessions_needing_reminder()}

        service.resume(campaign.slug)
        assert session.id in {s.id for s in sessions.get_sessions_needing_reminder()}


def test_archiving_ends_the_pause_in_silence(service, campaign, game_service):
    service.pause(campaign.slug, RETURN_DAY)

    game_service.archive(campaign.slug, award_trophies=False)

    assert (campaign.paused_at, campaign.paused_until) == (None, None)
    assert "announce_game_resume" not in _task_types(campaign)

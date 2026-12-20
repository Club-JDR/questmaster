"""Tests for the transactional Discord outbox (DiscordOutboxService)."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from sqlalchemy.exc import SQLAlchemyError

from core.exceptions import (
    DiscordAPIError,
    GamePostingBlockedError,
    NotFoundError,
    RateLimitedError,
    ValidationError,
)
from core.extensions import db
from core.models import DiscordTask, Todo
from core.models.discord_task import FAILED_TASKS_ALERT_TASK
from core.repositories.discord_task import DiscordTaskRepository
from core.services.discord_outbox import (
    FAILED_ALERT_INTERVAL,
    GM_SETUP_RETRIES,
    GM_SETUP_RETRY_COOLDOWN,
    MAX_ATTEMPTS,
    DiscordOutboxService,
)
from core.services.game_session import GameSessionService
from core.services.todo import TodoDraft, TodoService
from core.utils.game_embeds import EmbedDetails
from core.utils.timezone import now_utc
from tests.factories import GameFactory, GameSessionFactory


@pytest.fixture
def outbox(mock_discord):
    """Outbox whose executors call the mocked DiscordService."""
    return DiscordOutboxService(discord_service=mock_discord)


@pytest.fixture
def open_game(db_session, sample_game):
    """A published game with a role and a channel."""
    sample_game.status = "open"
    sample_game.role = "role_123"
    sample_game.channel = "channel_123"
    db_session.commit()
    return sample_game


def _tasks(game):
    return DiscordTaskRepository().list_for_game(game.id)


class TestEnqueueRidesTheTransaction:
    def test_rolled_back_enqueue_leaves_no_task(self, db_session, outbox, open_game):
        outbox.enqueue_game_embed(open_game, "annonce")
        db_session.rollback()

        assert _tasks(open_game) == []

    def test_failed_registration_commit_enqueues_nothing(
        self, db_session, open_game, regular_user, game_service
    ):
        with (
            patch.object(db.session, "commit", side_effect=SQLAlchemyError("db down")),
            pytest.raises(SQLAlchemyError),
        ):
            game_service.register_player(open_game.slug, regular_user.id)

        assert _tasks(open_game) == []
        assert regular_user not in open_game.players

    def test_registration_enqueues_access_then_embed(
        self, db_session, open_game, regular_user, game_service
    ):
        game_service.register_player(open_game.slug, regular_user.id)

        tasks = _tasks(open_game)
        assert [t.task_type for t in tasks] == ["grant_game_access", "game_embed"]
        assert tasks[0].payload == {"game_id": open_game.id, "user_id": regular_user.id}
        assert all(t.status == "pending" for t in tasks)

    def test_unknown_task_type_is_refused(self, db_session, outbox):
        with pytest.raises(ValueError, match="Unknown Discord task type"):
            outbox.enqueue("make_coffee", {})

    def test_unknown_embed_argument_is_refused(self, db_session, outbox, open_game):
        with pytest.raises(ValueError, match="Unsupported embed arguments"):
            outbox.enqueue_game_embed(open_game, "register", colour="red")


class TestDrain:
    def test_success_marks_task_done(self, db_session, outbox, mock_discord, open_game):
        task = outbox.enqueue_game_embed(open_game, "add-session", start="lun.", end="mar.")
        db_session.commit()

        assert outbox.drain() >= 1

        mock_discord.send_game_embed.assert_called_once_with(
            open_game, embed_type="add-session", details=EmbedDetails(start="lun.", end="mar.")
        )
        db_session.refresh(task)
        assert (task.status, task.attempts) == ("done", 1)
        assert task.completed_at is not None

    def test_transient_failure_schedules_a_retry(
        self, db_session, outbox, mock_discord, open_game
    ):
        mock_discord.send_game_embed.side_effect = DiscordAPIError("Bad gateway", 502)
        task = outbox.enqueue_game_embed(open_game, "add-session", start="a", end="b")
        db_session.commit()

        outbox.drain()

        db_session.refresh(task)
        assert task.status == "pending"
        assert task.attempts == 1
        assert "Bad gateway" in task.last_error
        delay = task.next_attempt_at - now_utc()
        assert timedelta(seconds=30) < delay <= timedelta(minutes=1)

    def test_unknown_stored_type_does_not_stall_the_queue(
        self, db_session, outbox, mock_discord, open_game
    ):
        """A task of a type this image does not know fails; the next one still runs."""
        unknown = outbox.enqueue_game_embed(open_game, "add-session", start="a", end="b")
        unknown.task_type = "make_coffee"
        unknown.game_id = None  # one game's tasks wait for each other
        following = outbox.enqueue_game_embed(open_game, "add-session", start="c", end="d")
        db_session.commit()

        outbox.drain()

        db_session.refresh(unknown)
        db_session.refresh(following)
        assert (unknown.status, unknown.attempts) == ("pending", 1)
        assert "make_coffee" in unknown.last_error
        assert following.status == "done"

    def test_permanent_discord_error_dead_letters_at_once(
        self, db_session, outbox, mock_discord, open_game
    ):
        mock_discord.send_game_embed.side_effect = DiscordAPIError("Missing Permissions", 403)
        task = outbox.enqueue_game_embed(open_game, "add-session", start="a", end="b")
        db_session.commit()

        outbox.drain()

        db_session.refresh(task)
        assert (task.status, task.attempts) == ("failed", 1)

    def test_rate_limit_is_retried(self, db_session, outbox, mock_discord, open_game):
        mock_discord.send_game_embed.side_effect = DiscordAPIError("Too many requests", 429)
        task = outbox.enqueue_game_embed(open_game, "add-session", start="a", end="b")
        db_session.commit()

        outbox.drain()

        db_session.refresh(task)
        assert task.status == "pending"

    def test_dead_letter_after_max_attempts(self, db_session, outbox, mock_discord, open_game):
        mock_discord.send_game_embed.side_effect = DiscordAPIError("Bad gateway", 502)
        task = outbox.enqueue_game_embed(open_game, "add-session", start="a", end="b")
        task.attempts = MAX_ATTEMPTS - 1
        db_session.commit()

        outbox.drain()

        db_session.refresh(task)
        assert (task.status, task.attempts) == ("failed", MAX_ATTEMPTS)

    def test_unexpected_error_is_recorded_and_retried(
        self, db_session, outbox, mock_discord, open_game
    ):
        mock_discord.send_game_embed.side_effect = RuntimeError("bug")
        task = outbox.enqueue_game_embed(open_game, "add-session", start="a", end="b")
        db_session.commit()

        outbox.drain()

        db_session.refresh(task)
        assert task.status == "pending"
        assert task.last_error == "RuntimeError: bug"

    def test_not_due_task_is_left_alone(self, db_session, outbox, mock_discord, open_game):
        task = outbox.enqueue_game_embed(open_game, "add-session", start="a", end="b")
        task.next_attempt_at = now_utc() + timedelta(minutes=5)
        db_session.commit()

        outbox.drain()

        mock_discord.send_game_embed.assert_not_called()
        db_session.refresh(task)
        assert task.status == "pending"


class TestPerGameOrdering:
    def test_failed_task_holds_back_later_tasks_of_its_game_only(
        self, db_session, outbox, mock_discord, open_game, admin_user, default_system
    ):
        other_game = GameFactory(
            db_session, gm_id=admin_user.id, system_id=default_system.id, channel="other"
        )
        mock_discord.send_game_embed.side_effect = [DiscordAPIError("Bad gateway", 502), "ok"]
        first = outbox.enqueue_game_embed(open_game, "add-session", start="a", end="b")
        second = outbox.enqueue_game_embed(open_game, "del-session", start="a", end="b")
        independent = outbox.enqueue_game_embed(other_game, "add-session", start="c", end="d")
        db_session.commit()

        outbox.drain()

        for task in (first, second, independent):
            db_session.refresh(task)
        assert first.status == "pending" and first.attempts == 1
        assert second.status == "pending" and second.attempts == 0
        assert independent.status == "done"

        # Still held back on the next run, while the first one waits for its retry.
        outbox.drain()
        db_session.refresh(second)
        assert second.attempts == 0

    def test_tasks_of_a_game_run_in_enqueue_order(
        self, db_session, outbox, mock_discord, open_game
    ):
        outbox.enqueue_game_embed(open_game, "add-session", start="a", end="b")
        outbox.enqueue_game_embed(open_game, "del-session", start="a", end="b")
        db_session.commit()

        outbox.drain()

        sent = [c.kwargs["embed_type"] for c in mock_discord.send_game_embed.call_args_list]
        assert sent == ["add-session", "del-session"]

    def test_dead_lettered_task_does_not_block_its_game(
        self, db_session, outbox, mock_discord, open_game
    ):
        dead = outbox.enqueue_game_embed(open_game, "add-session", start="a", end="b")
        dead.status = "failed"
        later = outbox.enqueue_game_embed(open_game, "del-session", start="a", end="b")
        db_session.commit()

        outbox.drain()

        db_session.refresh(later)
        assert later.status == "done"


class TestExecutors:
    def test_grant_uses_role_when_game_has_one(
        self, db_session, outbox, mock_discord, open_game, regular_user
    ):
        open_game.players.append(regular_user)
        outbox.enqueue_grant_access(open_game, regular_user.id)
        db_session.commit()

        outbox.drain()

        mock_discord.add_role_to_user.assert_called_once_with(regular_user.id, "role_123")

    def test_grant_skipped_when_player_left_meanwhile(
        self, db_session, outbox, mock_discord, open_game, regular_user
    ):
        outbox.enqueue_grant_access(open_game, regular_user.id)
        db_session.commit()

        outbox.drain()

        mock_discord.add_role_to_user.assert_not_called()

    def test_revoke_tolerates_already_removed(
        self, db_session, outbox, mock_discord, open_game, regular_user
    ):
        mock_discord.remove_role_from_user.side_effect = DiscordAPIError("Unknown Member", 404)
        task = outbox.enqueue_revoke_access(open_game, regular_user.id)
        db_session.commit()

        outbox.drain()

        db_session.refresh(task)
        assert task.status == "done"

    def test_announcement_refresh_skipped_without_announcement(
        self, db_session, outbox, mock_discord, open_game
    ):
        open_game.msg_id = None
        task = outbox.enqueue_game_embed(open_game, "annonce")
        db_session.commit()

        outbox.drain()

        mock_discord.send_game_embed.assert_not_called()
        db_session.refresh(task)
        assert task.status == "done"

    def test_deleted_game_means_nothing_to_do(
        self, db_session, outbox, mock_discord, open_game, game_service
    ):
        outbox.enqueue_game_embed(open_game, "add-session", start="a", end="b")
        db_session.commit()
        task_id = _tasks(open_game)[0].id
        open_game.status = "draft"  # the only status deletion accepts
        game_service.delete(open_game.slug)

        outbox.drain()

        mock_discord.send_game_embed.assert_not_called()
        task = db_session.get(DiscordTask, task_id)
        assert (task.status, task.game_id) == ("done", None)

    def test_archive_cleanup_uses_captured_ids(
        self, db_session, mock_discord, open_game, game_service
    ):
        open_game.msg_id = "announce_1"
        db_session.commit()

        game_service.archive(open_game.slug, award_trophies=False)

        assert open_game.msg_id is None
        assert [t.task_type for t in _tasks(open_game)] == [
            "delete_game_channel",
            "delete_role",
            "delete_message",
        ]
        game_service.outbox.drain()
        mock_discord.delete_channel.assert_called_once_with("channel_123")
        mock_discord.delete_role.assert_called_once_with("role_123")
        assert mock_discord.delete_message.call_args.args[0] == "announce_1"

    def test_deleting_a_session_of_an_archived_game_posts_nothing(
        self, db_session, mock_discord, open_game, game_service
    ):
        session = GameSessionFactory(db_session, game_id=open_game.id)
        game_service.archive(open_game.slug, award_trophies=False)
        game_service.outbox.drain()
        service = GameSessionService(outbox=game_service.outbox)

        service.delete(session, notify=True, actor_id=open_game.gm_id)
        game_service.outbox.drain()

        mock_discord.send_game_embed.assert_not_called()
        assert {t.status for t in _tasks(open_game)} == {"done"}

    @pytest.mark.parametrize(
        ("task_type", "payload", "call"),
        [
            ("game_embed", {"embed_type": "edit-session", "start": "a"}, "send_game_embed"),
            ("rename_game_resources", {}, "rename_channel"),
            ("sync_game_type", {}, "update_role_color"),
            ("grant_game_access", {"user_id": "u1"}, "add_role_to_user"),
        ],
    )
    def test_an_archived_game_has_nothing_left_on_discord(
        self, db_session, outbox, mock_discord, open_game, task_type, payload, call
    ):
        open_game.status = "archived"  # its channel and role ids kept, both deleted
        task = outbox.enqueue(
            task_type, {"game_id": open_game.id, **payload}, game_id=open_game.id
        )
        db_session.commit()

        outbox.drain()

        getattr(mock_discord, call).assert_not_called()
        db_session.refresh(task)
        assert task.status == "done"

    def test_close_refreshes_announcement(self, db_session, mock_discord, open_game, game_service):
        open_game.msg_id = "announce_1"
        db_session.commit()

        game_service.close(open_game.slug)
        game_service.outbox.drain()

        mock_discord.send_game_embed.assert_called_once_with(open_game, embed_type="annonce")


class TestAdminOperations:
    def test_retry_requeues_a_dead_letter(self, db_session, outbox, open_game):
        task = outbox.enqueue_game_embed(open_game, "annonce")
        task.status, task.attempts = "failed", MAX_ATTEMPTS
        db_session.commit()

        outbox.retry(task.id)

        assert (task.status, task.attempts, task.completed_at) == ("pending", 0, None)

    def test_retry_refuses_a_done_task(self, db_session, outbox, open_game):
        task = outbox.enqueue_game_embed(open_game, "annonce")
        task.status = "done"
        db_session.commit()

        with pytest.raises(ValidationError):
            outbox.retry(task.id)

    def test_cancel_takes_a_task_out_of_the_queue(
        self, db_session, outbox, mock_discord, open_game
    ):
        task = outbox.enqueue_game_embed(open_game, "add-session", start="a", end="b")
        db_session.commit()

        outbox.cancel(task.id)
        outbox.drain()

        assert task.status == "cancelled"
        mock_discord.send_game_embed.assert_not_called()

    def test_unknown_task_raises_not_found(self, db_session, outbox):
        with pytest.raises(NotFoundError):
            outbox.cancel(-1)

    def test_prune_keeps_dead_letters_and_recent_tasks(self, db_session, outbox, open_game):
        old = now_utc() - timedelta(days=30)
        old_done = outbox.enqueue_game_embed(open_game, "annonce")
        old_done.status, old_done.completed_at = "done", old
        old_failed = outbox.enqueue_game_embed(open_game, "annonce")
        old_failed.status, old_failed.completed_at = "failed", old
        recent_done = outbox.enqueue_game_embed(open_game, "annonce")
        recent_done.status, recent_done.completed_at = "done", now_utc()
        db_session.commit()
        ids = (old_done.id, old_failed.id, recent_done.id)

        outbox.prune()

        assert [db_session.get(DiscordTask, i) is not None for i in ids] == [False, True, True]


# ---------------------------------------------------------------------------
# Phase B: asynchronous, checkpointed publish
# ---------------------------------------------------------------------------


def _make_due(task):
    """Let a task waiting for its backoff run on the next drain."""
    task.next_attempt_at = now_utc()
    db.session.commit()


def _setup_task(game):
    return next(t for t in _tasks(game) if t.task_type == "setup_game_resources")


@pytest.fixture
def publish_service(mock_discord, oneshot_channel, isolated_channel_categories):
    """GameService publishing with the mocked Discord, in role mode."""
    from core.services.game import GameService

    with patch(
        "core.services.setting.SettingsService.is_direct_permissions_enabled",
        return_value=False,
    ):
        yield GameService(discord_service=mock_discord)


class TestAsyncPublish:
    def test_publish_commits_transition_session_and_task_together(
        self, db_session, publish_service, sample_game, mock_discord
    ):
        game = publish_service.publish(sample_game.slug, allow_past_date=True)

        assert game.status == "open"
        assert len(game.sessions) == 1
        task = _setup_task(game)
        assert task.payload == {
            "game_id": game.id,
            "setup": True,
            "announce": True,
            "progress": {},
        }
        mock_discord.create_role.assert_not_called()

    def test_failed_publish_commit_leaves_draft_without_session_or_task(
        self, db_session, publish_service, sample_game
    ):
        db_session.commit()  # the draft exists before the failed publish
        with (
            patch.object(db.session, "commit", side_effect=SQLAlchemyError("db down")),
            pytest.raises(SQLAlchemyError),
        ):
            publish_service.publish(sample_game.slug, allow_past_date=True)

        db_session.expire_all()
        assert sample_game.status == "draft"
        assert sample_game.sessions == []
        assert _tasks(sample_game) == []

    @pytest.mark.parametrize(
        "failing_call", ["create_role", "create_channel", "pin_message", "announce"]
    )
    def test_retry_resumes_after_the_failed_step_exactly_once(
        self, db_session, publish_service, sample_game, mock_discord, failing_call
    ):
        """Resume matrix: whichever step fails, the retry completes the rest once."""
        error = DiscordAPIError("Bad gateway", 502)
        mock_discord.send_game_embed.side_effect = ["details_msg", "annonce_msg"]
        if failing_call == "announce":
            mock_discord.send_game_embed.side_effect = ["details_msg", error, "annonce_msg"]
        elif failing_call == "create_role":
            mock_discord.create_role.side_effect = [error, {"id": "mock_role_id"}]
        elif failing_call == "create_channel":
            mock_discord.create_channel.side_effect = [error, {"id": "mock_channel_id"}]
        else:
            mock_discord.pin_message.side_effect = [error, None]
        game = publish_service.publish(sample_game.slug, allow_past_date=True)

        publish_service.outbox.drain()
        task = _setup_task(game)
        assert task.status == "pending"
        assert task.attempts == 1
        _make_due(task)
        publish_service.outbox.drain()

        db_session.expire_all()
        assert _setup_task(game).status == "done"
        assert game.role == "mock_role_id"
        assert game.channel == "mock_channel_id"
        assert game.msg_id == "annonce_msg"
        # Only the failed call is repeated: nothing done before it runs twice.
        assert mock_discord.create_role.call_count == (2 if failing_call == "create_role" else 1)
        assert mock_discord.create_channel.call_count == (
            2 if failing_call == "create_channel" else 1
        )
        embed_types = [c.kwargs["embed_type"] for c in mock_discord.send_game_embed.call_args_list]
        assert embed_types.count("annonce_details") == 1
        assert mock_discord.pin_message.call_args.args == ("details_msg", "mock_channel_id")

    def test_silent_publish_creates_resources_without_announcement(
        self, db_session, publish_service, sample_game, mock_discord
    ):
        game = publish_service.publish(sample_game.slug, silent=True, allow_past_date=True)
        publish_service.outbox.drain()

        assert game.status == "closed"
        assert game.channel == "mock_channel_id"
        assert game.msg_id is None
        mock_discord.send_game_embed.assert_called_once_with(game, embed_type="annonce_details")

    def test_republish_after_silent_only_announces(
        self, db_session, publish_service, sample_game, mock_discord
    ):
        publish_service.publish(sample_game.slug, silent=True, allow_past_date=True)
        publish_service.outbox.drain()
        mock_discord.send_game_embed.return_value = "annonce_msg"

        with pytest.raises(ValidationError) as exc_info:
            publish_service.publish(sample_game.slug)
        assert exc_info.value.code == "REGISTRATIONS_CLOSED"

        publish_service.reopen(sample_game.slug)
        game = publish_service.publish(sample_game.slug)
        latest = _tasks(game)[-1]
        assert latest.payload["setup"] is False
        assert latest.payload["announce"] is True
        publish_service.outbox.drain()

        assert game.msg_id == "annonce_msg"
        mock_discord.create_channel.assert_called_once()
        assert len(game.sessions) == 1  # no second "first session"

    def test_duplicate_publish_is_refused_while_setup_pending(
        self, db_session, publish_service, sample_game
    ):
        publish_service.publish(sample_game.slug, silent=True, allow_past_date=True)

        with pytest.raises(ValidationError) as exc_info:
            publish_service.publish(sample_game.slug)

        assert exc_info.value.code == "PUBLISH_PENDING"
        assert len(_tasks(sample_game)) == 1

    def test_registration_during_pending_setup_drains_after_it(
        self, db_session, publish_service, sample_game, regular_user, mock_discord
    ):
        game = publish_service.publish(sample_game.slug, allow_past_date=True)
        publish_service.register_player(game.slug, regular_user.id)
        assert [t.task_type for t in _tasks(game)] == [
            "setup_game_resources",
            "grant_game_access",
            "game_embed",
        ]

        publish_service.outbox.drain()

        # The grant found the role the setup had just created.
        mock_discord.add_role_to_user.assert_called_once_with(regular_user.id, "mock_role_id")
        assert all(t.status == "done" for t in _tasks(game))

    def test_dead_lettered_setup_blocks_grants_until_admin_retry(
        self, db_session, publish_service, sample_game, regular_user, mock_discord
    ):
        mock_discord.create_role.side_effect = DiscordAPIError("Missing Permissions", 403)
        game = publish_service.publish(sample_game.slug, allow_past_date=True)
        publish_service.register_player(game.slug, regular_user.id)

        publish_service.outbox.drain()

        setup = _setup_task(game)
        assert setup.status == "failed"
        assert publish_service.discord_sync(game) == "failed"
        # The grant waits for the channel instead of completing as a no-op.
        assert [t.status for t in _tasks(game)[1:]] == ["pending", "pending"]
        mock_discord.add_role_to_user.assert_not_called()

        mock_discord.create_role.side_effect = None
        publish_service.outbox.retry(setup.id)
        publish_service.outbox.drain()

        assert publish_service.discord_sync(game) == "done"
        mock_discord.add_role_to_user.assert_called_once_with(regular_user.id, "mock_role_id")

    @pytest.fixture
    def failed_setup(self, publish_service, sample_game, mock_discord):
        """A published game whose setup Discord refused, its delay over."""
        mock_discord.create_channel.side_effect = DiscordAPIError("Missing Permissions", 403)
        game = publish_service.publish(sample_game.slug, allow_past_date=True)
        publish_service.outbox.drain()
        task = _setup_task(game)
        self._end_delay(task)
        return game, task

    @staticmethod
    def _end_delay(task):
        task.completed_at = now_utc() - GM_SETUP_RETRY_COOLDOWN
        db.session.commit()

    def test_gm_retry_resumes_the_setup(
        self, db_session, publish_service, failed_setup, mock_discord
    ):
        game, task = failed_setup
        mock_discord.create_channel.side_effect = None

        publish_service.retry_discord_setup(game.slug, game.gm_id)
        assert publish_service.discord_sync(game) == "pending"
        assert publish_service.discord_retry(game) is None
        publish_service.outbox.drain()

        assert publish_service.discord_sync(game) == "done"
        mock_discord.create_role.assert_called_once()

    def test_gm_retry_is_one_attempt_and_they_run_out(
        self, db_session, publish_service, failed_setup, mock_discord
    ):
        game, task = failed_setup
        mock_discord.create_channel.side_effect = DiscordAPIError("down", 500)
        for left in (1, 0):
            publish_service.retry_discord_setup(game.slug, game.gm_id)
            publish_service.outbox.drain()
            assert task.status == "failed"  # even for what is usually retried
            assert publish_service.discord_retry(game).remaining == left
            self._end_delay(task)

        with pytest.raises(ValidationError) as refused:
            publish_service.retry_discord_setup(game.slug, game.gm_id)
        assert refused.value.code == "SETUP_RETRIES_EXHAUSTED"

        publish_service.outbox.retry(task.id)  # an admin's
        assert task.attempts == 0
        task.status = "failed"
        db_session.commit()
        assert publish_service.discord_retry(game).remaining == GM_SETUP_RETRIES

    def test_gm_retry_waits_after_a_failure(self, db_session, publish_service, failed_setup):
        game, task = failed_setup
        task.completed_at = now_utc() - timedelta(minutes=5)
        db_session.commit()

        with pytest.raises(ValidationError) as refused:
            publish_service.retry_discord_setup(game.slug, game.gm_id)

        assert refused.value.code == "SETUP_RETRY_TOO_SOON"
        assert 590 <= refused.value.details["retry_after"] <= 601
        assert task.status == "failed"

    @pytest.mark.parametrize("status", ["pending", "done", "cancelled"])
    def test_gm_retry_needs_a_failure(self, db_session, publish_service, failed_setup, status):
        game, task = failed_setup
        task.status = status
        db_session.commit()

        with pytest.raises(ValidationError) as refused:
            publish_service.retry_discord_setup(game.slug, game.gm_id)
        assert refused.value.code == "SETUP_NOT_FAILED"
        assert publish_service.discord_retry(game) is None

    def test_gm_retry_refused_once_archived_or_blocked(
        self, db_session, publish_service, failed_setup
    ):
        game, task = failed_setup
        game.status = "archived"
        db_session.commit()
        with pytest.raises(ValidationError) as refused:
            publish_service.retry_discord_setup(game.slug, game.gm_id)
        assert refused.value.code == "INVALID_STATUS"
        assert publish_service.discord_retry(game) is None

        game.status = "open"
        game.gm.can_post_games = False
        db_session.commit()
        with pytest.raises(GamePostingBlockedError):
            publish_service.retry_discord_setup(game.slug, game.gm_id)
        assert task.status == "failed"

    def test_a_limited_gm_loses_no_retry(self, db_session, publish_service, failed_setup):
        game, task = failed_setup
        with (
            patch.object(
                publish_service.rate_limits, "hit", side_effect=RateLimitedError("slow down")
            ),
            pytest.raises(RateLimitedError),
        ):
            publish_service.retry_discord_setup(game.slug, game.gm_id)

        assert task.status == "failed"
        assert publish_service.discord_retry(game).remaining == GM_SETUP_RETRIES

    def test_archived_before_drain_skips_setup(
        self, db_session, publish_service, sample_game, mock_discord
    ):
        game = publish_service.publish(sample_game.slug, allow_past_date=True)
        game.status = "archived"
        db_session.commit()

        publish_service.outbox.drain()

        assert _setup_task(game).status == "done"
        mock_discord.create_channel.assert_not_called()

    def test_discord_sync_is_none_for_a_draft(self, db_session, publish_service, sample_game):
        assert publish_service.discord_sync(sample_game) is None


@pytest.fixture
def admin_channel(db_session, mock_discord):
    """The admins' channel, where the todo tells about the dead letters."""
    db_session.query(Todo).delete()
    mock_discord.create_message.return_value = {"id": "alert-msg"}
    with patch("core.services.setting.SettingsService.get", return_value="admin_chan"):
        yield "admin_chan"


def _dead_letter(db_session, outbox, mock_discord, game):
    """Enqueue an embed that Discord rejects for good, and drain it."""
    mock_discord.send_game_embed.side_effect = DiscordAPIError("Missing Permissions", 403)
    task = outbox.enqueue_game_embed(game, "add-session", start="a", end="b")
    db_session.commit()
    outbox.drain()
    return task


def _alerts():
    return db.session.query(DiscordTask).filter_by(task_type=FAILED_TASKS_ALERT_TASK).all()


def _alert_task():
    """The open task of the admins' todo about the dead letters, if any."""
    return db.session.query(Todo).filter_by(source="system", done_at=None).one_or_none()


class TestFailedTasksAlert:
    def test_a_dead_letter_is_a_task_of_the_admins(
        self, db_session, outbox, mock_discord, open_game, admin_channel
    ):
        _dead_letter(db_session, outbox, mock_discord, open_game)

        todo = _alert_task()
        assert todo.title == "1 tâche Discord en échec"
        assert open_game.slug in todo.body
        assert "Missing Permissions" in todo.body
        assert todo.links == [
            {"kind": "discord_tasks", "url": "/admin/discord/tasks/?status=failed"}
        ]
        assert [(e.action, e.detail, e.user_id) for e in todo.logs] == [("alerted", "1", None)]
        assert mock_discord.create_message.call_args.args == (admin_channel,)
        assert [alert.status for alert in _alerts()] == ["done"]

    def test_failures_while_an_alert_waits_share_it(
        self, db_session, outbox, mock_discord, open_game, admin_channel
    ):
        mock_discord.send_game_embed.side_effect = DiscordAPIError("Missing Permissions", 403)
        for _ in range(3):
            outbox.enqueue_game_embed(open_game, "add-session", start="a", end="b")
        db_session.commit()

        outbox.drain()

        assert len(_alerts()) == 1
        assert _alert_task().title == "3 tâches Discord en échec"

    def test_a_retried_failure_does_not_alert(
        self, db_session, outbox, mock_discord, open_game, admin_channel
    ):
        mock_discord.send_game_embed.side_effect = DiscordAPIError("Bad gateway", 502)
        outbox.enqueue_game_embed(open_game, "add-session", start="a", end="b")
        db_session.commit()

        outbox.drain()

        assert _alerts() == []

    def test_the_alert_rides_the_dead_letter_transaction(
        self, db_session, outbox, mock_discord, open_game, admin_channel
    ):
        task = outbox.enqueue_game_embed(open_game, "add-session", start="a", end="b")
        task.attempts = MAX_ATTEMPTS - 1
        db_session.commit()
        mock_discord.send_game_embed.side_effect = DiscordAPIError("Bad gateway", 502)

        outbox.drain(batch_size=1)

        db_session.refresh(task)
        assert task.status == "failed"
        assert [alert.payload for alert in _alerts()] == [{"task_id": task.id}]

    def test_a_closed_admins_channel_does_not_loop(
        self, db_session, outbox, mock_discord, open_game, admin_channel
    ):
        mock_discord.create_message.side_effect = DiscordAPIError("Unknown Channel", 404)

        _dead_letter(db_session, outbox, mock_discord, open_game)
        outbox.drain()

        # The alert's own message failed: no alert about it, the task is on QuestMaster.
        assert [alert.status for alert in _alerts()] == ["done"]
        assert outbox.count_by_status()["failed"] == 2
        assert _alert_task() is not None

    def test_another_tasks_message_refused_does_alert(
        self, db_session, outbox, mock_discord, open_game, admin_channel
    ):
        mock_discord.create_message.side_effect = DiscordAPIError("Bad embed", 400)
        TodoService(outbox=outbox).create(TodoDraft("x"), open_game.gm_id)

        outbox.drain()

        assert _alert_task() is not None

    def test_nothing_is_said_once_the_failures_are_dealt_with(
        self, db_session, outbox, mock_discord, open_game, admin_channel
    ):
        task = _dead_letter(db_session, outbox, mock_discord, open_game)
        TodoService(outbox=outbox).finish(_alert_task().id, open_game.gm_id)
        outbox.cancel(task.id)
        DiscordOutboxService().enqueue(FAILED_TASKS_ALERT_TASK, {"task_id": task.id})
        db_session.commit()

        outbox.drain()

        assert _alert_task() is None

    def test_an_alert_waits_an_hour_after_the_last_one_then_counts_all(
        self, db_session, outbox, mock_discord, open_game, admin_channel
    ):
        _dead_letter(db_session, outbox, mock_discord, open_game)
        todo = _alert_task()
        _dead_letter(db_session, outbox, mock_discord, open_game)
        sent, waiting = sorted(_alerts(), key=lambda alert: alert.id)
        assert waiting.status == "pending"
        assert waiting.next_attempt_at == sent.completed_at + FAILED_ALERT_INTERVAL
        mock_discord.send_game_embed.side_effect = DiscordAPIError("Unknown Role", 404)
        outbox.enqueue_game_embed(open_game, "add-session", start="a", end="b")
        db_session.commit()
        outbox.drain()  # the third failure joins the waiting alert
        assert todo.title == "1 tâche Discord en échec"

        with patch(
            "core.services.discord_outbox.now_utc",
            return_value=now_utc() + FAILED_ALERT_INTERVAL,
        ):
            outbox.drain()

        # The same task, brought up to date.
        assert _alert_task() is todo
        assert todo.title == "3 tâches Discord en échec"
        assert "Unknown Role" in todo.body
        assert mock_discord.update_message.call_args.args == ("alert-msg", admin_channel)

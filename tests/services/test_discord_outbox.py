"""Tests for the transactional Discord outbox (DiscordOutboxService)."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from sqlalchemy.exc import SQLAlchemyError

from core.exceptions import DiscordAPIError, NotFoundError, ValidationError
from core.extensions import db
from core.models import DiscordTask
from core.repositories.discord_task import DiscordTaskRepository
from core.services.discord_outbox import MAX_ATTEMPTS, DiscordOutboxService
from core.utils.timezone import now_utc
from tests.factories import GameFactory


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
            open_game, embed_type="add-session", start="lun.", end="mar."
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

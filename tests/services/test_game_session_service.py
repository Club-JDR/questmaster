"""Tests for GameSessionService."""

from datetime import datetime, timedelta, timezone

import pytest

from config.constants import HUMAN_TIMEFORMAT
from core.exceptions import SessionConflictError, ValidationError
from core.models import GameSession
from core.repositories.discord_task import DiscordTaskRepository
from core.services.game_session import GameSessionService, SessionChange
from core.utils.timezone import format_local


class TestGameSessionService:
    def test_create(self, db_session, sample_game):
        service = GameSessionService()
        start = datetime(2025, 9, 1, 20, 0, tzinfo=timezone.utc)
        end = datetime(2025, 9, 1, 23, 0, tzinfo=timezone.utc)
        session = service.create(sample_game, start, end)
        assert session.id is not None
        assert session.game_id == sample_game.id

    def test_create_invalid_times(self, db_session, sample_game):
        service = GameSessionService()
        start = datetime(2025, 9, 1, 23, 0, tzinfo=timezone.utc)
        end = datetime(2025, 9, 1, 20, 0, tzinfo=timezone.utc)
        with pytest.raises(ValidationError):
            service.create(sample_game, start, end)

    def test_create_rejects_implausibly_long_session(self, db_session, sample_game):
        """A session spanning more than the allowed max (e.g. an end-year typo) is rejected."""
        service = GameSessionService()
        start = datetime(2024, 7, 31, 20, 30, tzinfo=timezone.utc)
        end = datetime(2025, 7, 31, 23, 0, tzinfo=timezone.utc)  # one-year typo -> ~8762h
        with pytest.raises(ValidationError):
            service.create(sample_game, start, end)

    def test_create_conflict(self, db_session, sample_game):
        service = GameSessionService()
        start = datetime(2025, 9, 1, 20, 0, tzinfo=timezone.utc)
        end = datetime(2025, 9, 1, 23, 0, tzinfo=timezone.utc)
        service.create(sample_game, start, end)
        # Overlapping session
        with pytest.raises(SessionConflictError):
            service.create(sample_game, start, end)

    def test_delete(self, db_session, sample_game):
        service = GameSessionService()
        start = datetime(2025, 9, 2, 20, 0, tzinfo=timezone.utc)
        end = datetime(2025, 9, 2, 23, 0, tzinfo=timezone.utc)
        session = service.create(sample_game, start, end)
        session_id = session.id
        service.delete(session)
        assert db_session.get(GameSession, session_id) is None

    def test_find_in_range(self, db_session, sample_game):
        service = GameSessionService()
        start = datetime(2025, 9, 3, 20, 0, tzinfo=timezone.utc)
        end = datetime(2025, 9, 3, 23, 0, tzinfo=timezone.utc)
        service.create(sample_game, start, end)
        results = service.find_in_range(
            datetime(2025, 9, 1, 0, 0, tzinfo=timezone.utc),
            datetime(2025, 9, 30, 23, 59, tzinfo=timezone.utc),
        )
        assert len(results) >= 1

    def test_update_valid_times(self, db_session, sample_game):
        service = GameSessionService()
        start = datetime(2025, 10, 1, 20, 0, tzinfo=timezone.utc)
        end = datetime(2025, 10, 1, 23, 0, tzinfo=timezone.utc)
        session = service.create(sample_game, start, end)

        new_start = datetime(2025, 10, 1, 19, 0, tzinfo=timezone.utc)
        new_end = datetime(2025, 10, 1, 22, 0, tzinfo=timezone.utc)
        updated = service.update(session, new_start, new_end)

        assert updated.start == new_start
        assert updated.end == new_end
        assert updated.id == session.id

    def test_update_invalid_times(self, db_session, sample_game):
        service = GameSessionService()
        session = service.create(
            sample_game,
            datetime(2025, 10, 2, 20, 0, tzinfo=timezone.utc),
            datetime(2025, 10, 2, 23, 0, tzinfo=timezone.utc),
        )

        with pytest.raises(ValidationError):
            service.update(
                session,
                datetime(2025, 10, 2, 23, 0, tzinfo=timezone.utc),
                datetime(2025, 10, 2, 20, 0, tzinfo=timezone.utc),
            )

    def test_update_rejects_implausibly_long_session(self, db_session, sample_game):
        """Editing a session to an out-of-range duration is rejected."""
        service = GameSessionService()
        session = service.create(
            sample_game,
            datetime(2025, 10, 2, 20, 0, tzinfo=timezone.utc),
            datetime(2025, 10, 2, 23, 0, tzinfo=timezone.utc),
        )
        with pytest.raises(ValidationError):
            service.update(
                session,
                datetime(2025, 10, 2, 20, 0, tzinfo=timezone.utc),
                datetime(2025, 10, 30, 23, 0, tzinfo=timezone.utc),
            )

    def test_update_conflict_with_other_session(self, db_session, sample_game):
        service = GameSessionService()
        service.create(
            sample_game,
            datetime(2025, 10, 3, 20, 0, tzinfo=timezone.utc),
            datetime(2025, 10, 3, 23, 0, tzinfo=timezone.utc),
        )
        session_b = service.create(
            sample_game,
            datetime(2025, 10, 4, 20, 0, tzinfo=timezone.utc),
            datetime(2025, 10, 4, 23, 0, tzinfo=timezone.utc),
        )

        # Try to move session_b into session_a's time slot
        with pytest.raises(SessionConflictError):
            service.update(
                session_b,
                datetime(2025, 10, 3, 21, 0, tzinfo=timezone.utc),
                datetime(2025, 10, 3, 22, 0, tzinfo=timezone.utc),
            )

    def test_update_no_self_conflict(self, db_session, sample_game):
        service = GameSessionService()
        start = datetime(2025, 10, 5, 20, 0, tzinfo=timezone.utc)
        end = datetime(2025, 10, 5, 23, 0, tzinfo=timezone.utc)
        session = service.create(sample_game, start, end)

        # Updating a session to overlap with its own original times should succeed
        new_start = datetime(2025, 10, 5, 19, 0, tzinfo=timezone.utc)
        new_end = datetime(2025, 10, 5, 22, 0, tzinfo=timezone.utc)
        updated = service.update(session, new_start, new_end)

        assert updated.start == new_start
        assert updated.end == new_end

    def test_update_resets_reminder_sent(self, db_session, sample_game):
        """A session rescheduled out of the window gets a fresh reminder later."""
        service = GameSessionService()
        now = datetime.now(timezone.utc)
        session = service.create(sample_game, now + timedelta(hours=1), now + timedelta(hours=4))
        assert session.reminder_sent is True

        updated = service.update(
            session, now + timedelta(days=5), now + timedelta(days=5, hours=3)
        )

        assert updated.reminder_sent is False

    def test_update_into_window_skips_reminder(self, db_session, sample_game):
        """Rescheduling into the window already notifies players: no extra reminder."""
        service = GameSessionService()
        now = datetime.now(timezone.utc)
        session = service.create(
            sample_game, now + timedelta(days=5), now + timedelta(days=5, hours=3)
        )
        assert session.reminder_sent is False

        updated = service.update(session, now + timedelta(hours=2), now + timedelta(hours=5))

        assert updated.reminder_sent is True

    def test_create_within_window_skips_reminder(self, db_session, sample_game):
        """A session added for tonight is announced by the add embed: no extra reminder."""
        service = GameSessionService()
        now = datetime.now(timezone.utc)

        session = service.create(sample_game, now + timedelta(hours=1), now + timedelta(hours=4))

        assert session.reminder_sent is True

    def test_create_past_session_skips_reminder(self, db_session, sample_game):
        """Sessions logged after being played never need a reminder."""
        service = GameSessionService()

        session = service.create(
            sample_game,
            datetime(2025, 10, 6, 20, 0, tzinfo=timezone.utc),
            datetime(2025, 10, 6, 23, 0, tzinfo=timezone.utc),
        )

        assert session.reminder_sent is True


class TestGetSessionsNeedingReminder:
    """Sessions are created 5 days out (so ``create`` leaves them un-reminded), then
    a wider horizon stands in for the passage of time."""

    LOOKAHEAD_HOURS = 24 * 6

    def _create_upcoming(self, service, game):
        now = datetime.now(timezone.utc)
        return service.create(game, now + timedelta(days=5), now + timedelta(days=5, hours=3))

    def test_returns_session_due_within_horizon(self, db_session, sample_game):
        service = GameSessionService()
        sample_game.status = "open"
        session = self._create_upcoming(service, sample_game)

        due = service.get_sessions_needing_reminder(horizon_hours=self.LOOKAHEAD_HOURS)

        assert any(s.id == session.id for s in due)

    def test_excludes_session_outside_horizon(self, db_session, sample_game):
        service = GameSessionService()
        sample_game.status = "open"
        session = self._create_upcoming(service, sample_game)

        due = service.get_sessions_needing_reminder()

        assert not any(s.id == session.id for s in due)

    def test_excludes_already_reminded_session(self, db_session, sample_game):
        service = GameSessionService()
        sample_game.status = "open"
        session = self._create_upcoming(service, sample_game)
        session.reminder_sent = True
        db_session.commit()

        due = service.get_sessions_needing_reminder(horizon_hours=self.LOOKAHEAD_HOURS)

        assert not any(s.id == session.id for s in due)


class TestQueueReminders:
    def test_enqueues_reminder_and_sets_flag_together(self, db_session, sample_game):
        service = GameSessionService()
        sample_game.status = "open"
        sample_game.channel = "channel_123"
        now = datetime.now(timezone.utc)
        session = service.create(
            sample_game, now + timedelta(days=5), now + timedelta(days=5, hours=3)
        )
        # Move it inside the reminder horizon without recomputing the flag.
        session.start = now + timedelta(hours=2)
        session.end = now + timedelta(hours=5)
        db_session.commit()
        assert session.reminder_sent is False

        assert service.queue_reminders() >= 1

        assert db_session.get(GameSession, session.id).reminder_sent is True
        tasks = DiscordTaskRepository().list_for_game(sample_game.id)
        assert [(t.task_type, t.payload["embed_type"]) for t in tasks] == [
            ("game_embed", "session-reminder")
        ]
        assert tasks[0].payload["start"] == format_local(session.start, HUMAN_TIMEFORMAT)

    def test_reminder_not_queued_twice(self, db_session, sample_game):
        service = GameSessionService()
        sample_game.status = "open"
        now = datetime.now(timezone.utc)
        session = service.create(
            sample_game, now + timedelta(days=5), now + timedelta(days=5, hours=3)
        )
        session.start = now + timedelta(hours=2)
        session.end = now + timedelta(hours=5)
        db_session.commit()

        service.queue_reminders()
        service.queue_reminders()

        assert len(DiscordTaskRepository().list_for_game(sample_game.id)) == 1


class TestSessionNotifications:
    """``notify=True`` enqueues the session embed with the change; default stays silent."""

    def test_create_without_notify_enqueues_nothing(self, db_session, sample_game):
        now = datetime.now(timezone.utc)
        GameSessionService().create(
            sample_game, now + timedelta(days=5), now + timedelta(days=5, hours=3)
        )

        assert DiscordTaskRepository().list_for_game(sample_game.id) == []

    def test_create_update_delete_enqueue_their_embeds(self, db_session, sample_game):
        sample_game.status = "open"
        service = GameSessionService()
        now = datetime.now(timezone.utc)
        start, end = now + timedelta(days=5), now + timedelta(days=5, hours=3)

        session = service.create(sample_game, start, end, SessionChange(notify=True))
        service.update(
            session,
            start + timedelta(hours=1),
            end + timedelta(hours=1),
            SessionChange(notify=True),
        )
        service.delete(session, notify=True)

        tasks = DiscordTaskRepository().list_for_game(sample_game.id)
        assert [t.payload["embed_type"] for t in tasks] == [
            "add-session",
            "edit-session",
            "del-session",
        ]
        edit = tasks[1].payload
        assert edit["old_start"] == format_local(start, HUMAN_TIMEFORMAT)
        assert edit["start"] == format_local(start + timedelta(hours=1), HUMAN_TIMEFORMAT)

    def test_rejected_session_enqueues_nothing(self, db_session, sample_game):
        sample_game.status = "open"
        service = GameSessionService()
        now = datetime.now(timezone.utc)
        with pytest.raises(ValidationError):
            service.create(sample_game, now + timedelta(days=5), now, SessionChange(notify=True))

        assert DiscordTaskRepository().list_for_game(sample_game.id) == []

    def test_announced_session_on_a_draft_is_refused(self, db_session, sample_game):
        """A draft has no channel: its first session comes with ``publish()``."""
        now = datetime.now(timezone.utc)
        with pytest.raises(ValidationError) as exc:
            GameSessionService().create(
                sample_game,
                now + timedelta(days=5),
                now + timedelta(days=5, hours=3),
                SessionChange(notify=True),
            )
        assert exc.value.code == "GAME_DRAFT"
        assert sample_game.sessions == []


class TestSessionEventLog:
    """``actor_id`` records the change in the game's event log; without it nothing is logged."""

    def _events(self, db_session, game):
        from core.models import GameEvent

        return (
            db_session.query(GameEvent)
            .filter(GameEvent.game_id == game.id)
            .order_by(GameEvent.id)
            .all()
        )

    def test_actor_changes_are_logged(self, db_session, sample_game, regular_user):
        sample_game.status = "open"
        service = GameSessionService()
        now = datetime.now(timezone.utc)
        start, end = now + timedelta(days=5), now + timedelta(days=5, hours=3)

        session = service.create(sample_game, start, end, SessionChange(actor_id=regular_user.id))
        service.update(
            session,
            start + timedelta(hours=1),
            end + timedelta(hours=1),
            SessionChange(actor_id=regular_user.id),
        )
        service.delete(session, actor_id=regular_user.id)

        events = self._events(db_session, sample_game)
        assert [e.action for e in events] == ["create-session", "edit-session", "delete-session"]
        assert {e.user_id for e in events} == {regular_user.id}
        assert format_local(start, HUMAN_TIMEFORMAT) in events[0].description
        assert "remplacée par" in events[1].description

    def test_system_changes_are_not_logged(self, db_session, sample_game):
        now = datetime.now(timezone.utc)
        GameSessionService().create(
            sample_game, now + timedelta(days=5), now + timedelta(days=5, hours=3)
        )
        assert self._events(db_session, sample_game) == []

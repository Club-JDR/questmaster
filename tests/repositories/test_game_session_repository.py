"""Tests for GameSessionRepository."""

from datetime import datetime, timedelta, timezone

from core.models import GameSession
from core.repositories.game_session import GameSessionRepository


class TestGameSessionRepository:
    def test_find_in_range(self, db_session, sample_game):
        repo = GameSessionRepository()
        start = datetime(2025, 8, 1, 20, 0)
        end = datetime(2025, 8, 1, 23, 0)
        session = GameSession(start=start, end=end, game_id=sample_game.id)
        repo.add(session)

        results = repo.find_in_range(datetime(2025, 8, 1, 0, 0), datetime(2025, 8, 1, 23, 59))
        assert any(s.id == session.id for s in results)

    def test_find_in_range_excludes_outside(self, db_session, sample_game):
        repo = GameSessionRepository()
        start = datetime(2025, 8, 1, 20, 0)
        end = datetime(2025, 8, 1, 23, 0)
        session = GameSession(start=start, end=end, game_id=sample_game.id)
        repo.add(session)

        # Search in a different month
        results = repo.find_in_range(datetime(2025, 9, 1, 0, 0), datetime(2025, 9, 30, 23, 59))
        assert not any(s.id == session.id for s in results)

    def test_find_in_range_keeps_an_evening_ending_after_the_range(self, db_session, sample_game):
        repo = GameSessionRepository()
        midnight = datetime(2025, 9, 1, tzinfo=timezone.utc)
        late = GameSession(
            start=midnight - timedelta(hours=3),
            end=midnight + timedelta(hours=1),
            game_id=sample_game.id,
        )
        next_month = GameSession(
            start=midnight, end=midnight + timedelta(hours=3), game_id=sample_game.id
        )
        repo.add(late)
        repo.add(next_month)

        august = repo.find_in_range(midnight - timedelta(days=31), midnight)
        september = repo.find_in_range(midnight, midnight + timedelta(days=30))

        assert late in august and next_month not in august
        assert next_month in september and late not in september

    def test_find_due_for_reminder_returns_session_in_window(self, db_session, published_game):
        repo = GameSessionRepository()
        now = datetime.now(timezone.utc)
        session = GameSession(
            start=now + timedelta(hours=1),
            end=now + timedelta(hours=4),
            game_id=published_game.id,
        )
        repo.add(session)

        results = repo.find_due_for_reminder(now, now + timedelta(hours=24))

        assert any(s.id == session.id for s in results)

    def test_find_due_for_reminder_excludes_already_reminded(self, db_session, published_game):
        repo = GameSessionRepository()
        now = datetime.now(timezone.utc)
        session = GameSession(
            start=now + timedelta(hours=1),
            end=now + timedelta(hours=4),
            game_id=published_game.id,
            reminder_sent=True,
        )
        repo.add(session)

        results = repo.find_due_for_reminder(now, now + timedelta(hours=24))

        assert not any(s.id == session.id for s in results)

    def test_find_due_for_reminder_excludes_outside_window(self, db_session, published_game):
        repo = GameSessionRepository()
        now = datetime.now(timezone.utc)
        session = GameSession(
            start=now + timedelta(days=5),
            end=now + timedelta(days=5, hours=3),
            game_id=published_game.id,
        )
        repo.add(session)

        results = repo.find_due_for_reminder(now, now + timedelta(hours=24))

        assert not any(s.id == session.id for s in results)

    def test_find_due_for_reminder_excludes_draft_games(self, db_session, sample_game):
        repo = GameSessionRepository()
        now = datetime.now(timezone.utc)
        assert sample_game.status == "draft"
        session = GameSession(
            start=now + timedelta(hours=1),
            end=now + timedelta(hours=4),
            game_id=sample_game.id,
        )
        repo.add(session)

        results = repo.find_due_for_reminder(now, now + timedelta(hours=24))

        assert not any(s.id == session.id for s in results)

    def test_find_due_for_reminder_excludes_archived_games(self, db_session, published_game):
        repo = GameSessionRepository()
        published_game.status = "archived"
        db_session.flush()
        now = datetime.now(timezone.utc)
        session = GameSession(
            start=now + timedelta(hours=1),
            end=now + timedelta(hours=4),
            game_id=published_game.id,
        )
        repo.add(session)

        results = repo.find_due_for_reminder(now, now + timedelta(hours=24))

        assert not any(s.id == session.id for s in results)

"""GameSession repository for session data access."""

from datetime import datetime

from sqlalchemy.orm import joinedload

from config.constants import GAME_STATUS_ARCHIVED, GAME_STATUS_DRAFT
from core.models import Game, GameSession
from core.repositories.base import BaseRepository


class GameSessionRepository(BaseRepository[GameSession]):
    """Repository for GameSession entities."""

    model_class = GameSession

    def find_in_range(self, start: datetime, end: datetime) -> list[GameSession]:
        """Find the sessions that start within a date range, whenever they end.

        Args:
            start: Range start datetime (inclusive).
            end: Range end datetime (exclusive).

        Returns:
            List of GameSession instances starting in the range, their game loaded.
        """
        return (
            self.session.query(GameSession)
            .options(joinedload(GameSession.game))
            .filter(GameSession.start >= start, GameSession.start < end)
            .all()
        )

    def find_due_for_reminder(self, start: datetime, end: datetime) -> list[GameSession]:
        """Find sessions starting within a window that still need a reminder.

        Draft games are excluded since they were never actually published,
        and archived games are excluded since the game is already over. A paused
        campaign's sessions wait for it to resume.

        Args:
            start: Window start datetime (typically "now"), inclusive.
            end: Window end datetime (typically now + reminder horizon), inclusive.

        Returns:
            List of GameSession instances due a reminder, oldest start first, their
            game loaded.
        """
        return (
            self.session.query(GameSession)
            .join(Game, GameSession.game_id == Game.id)
            .options(joinedload(GameSession.game))
            .filter(
                GameSession.reminder_sent.is_(False),
                GameSession.start >= start,
                GameSession.start <= end,
                Game.status.notin_([GAME_STATUS_DRAFT, GAME_STATUS_ARCHIVED]),
                Game.paused_at.is_(None),
            )
            .order_by(GameSession.start)
            .all()
        )

    def find_next_per_game(self, after: datetime, limit: int) -> list[GameSession]:
        """Find each published game's next session, soonest first.

        One session per game: its first starting at or after ``after``. Draft
        games were never published and archived ones are over, so both are left
        out; open and closed games are kept.

        Args:
            after: Earliest start (typically now), inclusive.
            limit: Maximum number of sessions (hence of games).

        Returns:
            Sessions ordered by start, their game loaded with its GM, system and
            players.
        """
        first_per_game = (
            self.session.query(GameSession.id)
            .join(Game, GameSession.game_id == Game.id)
            .filter(
                GameSession.start >= after,
                Game.status.notin_([GAME_STATUS_DRAFT, GAME_STATUS_ARCHIVED]),
            )
            .distinct(GameSession.game_id)
            .order_by(GameSession.game_id, GameSession.start)
        )
        game = joinedload(GameSession.game)
        return (
            self.session.query(GameSession)
            .options(
                game.joinedload(Game.gm),
                game.joinedload(Game.system),
                game.selectinload(Game.players),
            )
            .filter(GameSession.id.in_(first_per_game.scalar_subquery()))
            .order_by(GameSession.start, GameSession.id)
            .limit(limit)
            .all()
        )

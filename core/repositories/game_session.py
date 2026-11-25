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
        and archived games are excluded since the game is already over.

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
            )
            .order_by(GameSession.start)
            .all()
        )

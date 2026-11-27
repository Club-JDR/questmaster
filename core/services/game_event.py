"""GameEvent service for audit trail management."""

from core.extensions import db
from core.models import GameEvent
from core.repositories.base import Pagination
from core.repositories.game_event import GameEventRepository
from core.repositories.list_filters import GameEventFilters


class GameEventService:
    """Service layer for game event logging.

    Provides transaction-safe event recording for the game audit trail.
    """

    def __init__(self, repository=None):
        self.repo = repository or GameEventRepository()

    def get_recent(self, limit: int = 200) -> list[GameEvent]:
        """Get the most recent game events for the audit trail.

        Args:
            limit: Maximum number of events to return. Defaults to 200.

        Returns:
            List of GameEvent instances ordered by timestamp (newest first).
        """
        return self.repo.get_recent(limit)

    def list_paginated(
        self, page: int = 1, per_page: int = 25, filters: GameEventFilters = GameEventFilters()
    ) -> Pagination:
        """Get a filtered page of audit events.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            filters: Text, actions, user, game and period (see :class:`GameEventFilters`).

        Returns:
            Pagination result of GameEvent instances (newest first).
        """
        return self.repo.paginate_filtered(page=page, per_page=per_page, filters=filters)

    def log_event(
        self,
        action: str,
        game_id: int,
        description: str | None = None,
        user_id: str | None = None,
        *,
        commit: bool = True,
    ) -> GameEvent:
        """Log a game event.

        Args:
            action: Event action type (create, edit, delete, etc.).
            game_id: ID of the related game.
            description: Optional human-readable description.
            user_id: Optional ID of the user that performed the action.
            commit: Commit (default); False: it goes with the caller's transaction.

        Returns:
            Created GameEvent instance.
        """
        event = self.repo.log(action, game_id, description, user_id)
        if commit:
            db.session.commit()
        return event

"""SpecialEvent repository for themed event data access."""

from core.models import Game, SpecialEvent
from core.repositories.base import BaseRepository


class SpecialEventRepository(BaseRepository[SpecialEvent]):
    """Repository for SpecialEvent data access.

    Handles querying special events with optional filtering by active status.
    """

    model_class = SpecialEvent
    search_columns = [SpecialEvent.name]

    def base_query(self):
        """Return all special events ordered by name."""
        return self.session.query(SpecialEvent).order_by(SpecialEvent.name)

    def get_all(self, active_only: bool = False) -> list[SpecialEvent]:
        """Get all special events, optionally filtered by active status.

        Args:
            active_only: If True, only return active events. Defaults to False.

        Returns:
            List of SpecialEvent instances ordered by name.
        """
        query = self.session.query(SpecialEvent).order_by(SpecialEvent.name)
        if active_only:
            query = query.filter_by(active=True)
        return query.all()

    def get_active(self) -> list[SpecialEvent]:
        """Get all active special events.

        Convenience method for getting active events only.

        Returns:
            List of active SpecialEvent instances ordered by name.
        """
        return self.get_all(active_only=True)

    def is_in_use(self, event_id: int) -> bool:
        """Whether any game (draft included) belongs to this event.

        Args:
            event_id: Special event ID.

        Returns:
            True if at least one game references the event.
        """
        query = self.session.query(Game.id).filter(Game.special_event_id == event_id)
        return query.first() is not None

    def get_by_name(self, name: str) -> SpecialEvent | None:
        """Get special event by name.

        Args:
            name: Name of the special event.

        Returns:
            SpecialEvent instance if found, None otherwise.
        """
        return self.session.query(SpecialEvent).filter_by(name=name).first()

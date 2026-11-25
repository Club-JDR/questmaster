"""SpecialEvent service for themed event business logic."""

import logging

from core.exceptions import NotFoundError, ResourceInUseError, ValidationError
from core.extensions import cache, db
from core.models import SpecialEvent
from core.repositories.base import Pagination
from core.repositories.game import GameRepository
from core.repositories.special_event import SpecialEventRepository
from core.utils.logger import sanitize_log_value

logger = logging.getLogger(__name__)

# Number of entries shown per leaderboard table.
_LEADERBOARD_SIZE = 10
_LEADERBOARD_CACHE_KEY = "event_leaderboard:public:{}"
_LEADERBOARD_CACHE_TIMEOUT = 3600


class SpecialEventService:
    """Service layer for SpecialEvent business logic.

    Handles creation, updates, deletion, and retrieval of special events.
    Manages transaction boundaries and validation.
    """

    def __init__(self, repository=None, game_repository=None):
        self.repo = repository or SpecialEventRepository()
        self.game_repo = game_repository or GameRepository()

    def get_all(self, active_only: bool = False) -> list[SpecialEvent]:
        """Get all special events, optionally filtered by active status.

        Args:
            active_only: If True, only return active events. Defaults to False.

        Returns:
            List of SpecialEvent instances ordered by name.
        """
        return self.repo.get_all(active_only=active_only)

    def list_paginated(
        self, page: int = 1, per_page: int = 25, search: str | None = None
    ) -> Pagination:
        """Get a paginated, optionally searched, list of special events.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            search: Optional term matched against the event name.

        Returns:
            Pagination result of SpecialEvent instances.
        """
        return self.repo.paginate(page=page, per_page=per_page, search=search)

    def get_active(self) -> list[SpecialEvent]:
        """Get all active special events.

        Convenience method for dropdowns and context processors.

        Returns:
            List of active SpecialEvent instances ordered by name.
        """
        return self.repo.get_active()

    def get_by_id(self, id: int) -> SpecialEvent:
        """Get special event by ID.

        Args:
            id: Special event ID.

        Returns:
            SpecialEvent instance.

        Raises:
            NotFoundError: If special event with given ID doesn't exist.
        """
        event = self.repo.get_by_id(id)
        if not event:
            raise NotFoundError(
                f"SpecialEvent with id {id} not found",
                resource_type="SpecialEvent",
                resource_id=id,
            )
        return event

    def create(
        self, name: str, emoji: str = None, color: int = None, active: bool = False
    ) -> SpecialEvent:
        """Create a new special event.

        Args:
            name: Name of the special event (must be unique).
            emoji: Optional emoji for the event.
            color: Optional color as integer (e.g., 0xFF6600).
            active: Whether the event is active. Defaults to False.

        Returns:
            Created SpecialEvent instance.

        Raises:
            ValidationError: If name already exists or validation fails.
        """
        if self.repo.get_by_name(name):
            raise ValidationError("Special event name already exists.", field="name")

        event = SpecialEvent(name=name, emoji=emoji, color=color, active=active)
        self.repo.add(event)
        db.session.commit()
        logger.info(f"Special event {event.id} created: {sanitize_log_value(name)}")
        return event

    def update(self, id: int, data: dict) -> SpecialEvent:
        """Update special event.

        Args:
            id: Special event ID.
            data: Dictionary of fields to update.

        Returns:
            Updated SpecialEvent instance.

        Raises:
            NotFoundError: If special event doesn't exist.
            ValidationError: If name conflicts with existing event.
        """
        event = self.repo.get_by_id_or_404(id)

        # Check for name uniqueness if name is being changed
        if "name" in data and data["name"] != event.name:
            existing = self.repo.get_by_name(data["name"])
            if existing:
                raise ValidationError("Special event name already exists.", field="name")

        event.update_from_dict(data)
        db.session.commit()
        cache.delete(_LEADERBOARD_CACHE_KEY.format(id))
        logger.info(f"Special event {id} updated")
        return event

    def get_leaderboard(self, event_id: int) -> dict:
        """Get the player and GM leaderboards for a special event.

        Args:
            event_id: Special event ID.

        Returns:
            Dict with keys ``event`` (the SpecialEvent), ``player_leaderboard``
            and ``gm_leaderboard`` (each a list of (User, game_count) tuples
            ordered by game_count descending).

        Raises:
            NotFoundError: If special event doesn't exist.
        """
        event = self.get_by_id(event_id)
        return {
            "event": event,
            "player_leaderboard": self.game_repo.get_player_leaderboard_for_event(
                event_id, limit=_LEADERBOARD_SIZE
            ),
            "gm_leaderboard": self.game_repo.get_gm_leaderboard_for_event(
                event_id, limit=_LEADERBOARD_SIZE
            ),
        }

    def get_leaderboard_data(self, event_id: int) -> dict:
        """Get a special event's player and GM leaderboards, serialised.

        Cached for an hour per event as plain dicts (never ORM objects):
        cleared by ``clear_leaderboard_cache()`` (``flask clear-cache badges``).

        Args:
            event_id: Special event ID.

        Returns:
            Dict with keys ``event`` (event dict), ``players`` and ``gms``
            (each a list of ``{"user": <public user dict>, "count": <game count>}``
            ordered by count).

        Raises:
            NotFoundError: If special event doesn't exist.
        """
        key = _LEADERBOARD_CACHE_KEY.format(event_id)
        cached = cache.get(key)
        if cached is not None:
            return cached
        result = self.get_leaderboard(event_id)
        data = {
            "event": result["event"].to_dict(),
            "players": [
                {"user": user.to_public_dict(), "count": count}
                for user, count in result["player_leaderboard"]
            ],
            "gms": [
                {"user": user.to_public_dict(), "count": count}
                for user, count in result["gm_leaderboard"]
            ],
        }
        cache.set(key, data, timeout=_LEADERBOARD_CACHE_TIMEOUT)
        return data

    def clear_leaderboard_cache(self) -> None:
        """Drop every event's cached leaderboard (see ``get_leaderboard_data``)."""
        keys = [_LEADERBOARD_CACHE_KEY.format(event.id) for event in self.get_all()]
        if keys:
            cache.delete_many(*keys)

    def delete(self, id: int) -> None:
        """Delete special event.

        Args:
            id: Special event ID.

        Raises:
            NotFoundError: If special event doesn't exist.
            ResourceInUseError: If a game (draft included) belongs to the event.
        """
        event = self.repo.get_by_id_or_404(id)
        if self.repo.is_in_use(id):
            raise ResourceInUseError(
                "Special event is used by games.", resource_type="SpecialEvent", resource_id=id
            )
        self.repo.delete(event)
        db.session.commit()
        cache.delete(_LEADERBOARD_CACHE_KEY.format(id))
        logger.info(f"Special event {id} deleted")

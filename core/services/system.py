"""System service for game system business logic."""

import logging
from datetime import datetime
from urllib.parse import urlparse

from config.constants import (
    SYSTEM_ACTIVITY_PERIODS,
    SYSTEM_INTEREST_ROLE_GM,
    SYSTEM_INTEREST_ROLE_PLAYER,
    SYSTEM_INTEREST_ROLES,
)
from core.exceptions import NotFoundError, ResourceInUseError, ValidationError
from core.extensions import cache, db
from core.models import System, User, UserSystemInterest
from core.repositories.base import Pagination
from core.repositories.system import SystemRepository
from core.repositories.user_system_interest import UserSystemInterestRepository
from core.services.media import MediaService
from core.utils.logger import sanitize_log_value
from core.utils.stats_period import resolve_period
from core.utils.timezone import now_utc

logger = logging.getLogger(__name__)

_LIST_CACHE_KEY = "systems:list"


class SystemService:
    """Service layer for System (RPG game system) operations.

    Handles CRUD operations with cache invalidation, plus the system public
    page's lightweight matchmaking: who has run a system, who wants to run
    or play it, and the logged-in user's own declared interest.
    """

    def __init__(self, repository=None, interest_repository=None, media_service=None):
        self.repo = repository or SystemRepository()
        self.interest_repo = interest_repository or UserSystemInterestRepository()
        self.media = media_service or MediaService()

    def _validate_reference_url(self, url: str | None) -> None:
        """Ensure a reference URL, if set, is a well-formed http(s) URL.

        Args:
            url: URL to validate, or None/empty (always valid).

        Raises:
            ValidationError: If set but not an absolute http(s) URL.
        """
        if not url:
            return
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValidationError(
                "reference_url must be an absolute http(s) URL.",
                field="reference_url",
                details={"value": url},
            )

    def get_all(self) -> list[System]:
        """Get all systems ordered by name.

        Returns:
            List of System instances.
        """
        return self.repo.get_all_ordered()

    def get_all_data(self) -> list[dict]:
        """Get all systems, serialised.

        Cached as plain dicts, never ORM objects: a deployment that adds a column
        must not read rows pickled before it.

        Returns:
            The systems' dicts, ordered by name.
        """
        data = cache.get(_LIST_CACHE_KEY)
        if data is None:
            data = [system.to_dict() for system in self.get_all()]
            cache.set(_LIST_CACHE_KEY, data)
        return data

    @staticmethod
    def clear_cache() -> None:
        """Drop the cached systems list, on every mutation and ``flask clear-cache systems``."""
        cache.delete(_LIST_CACHE_KEY)

    def list_paginated(
        self, page: int = 1, per_page: int = 25, search: str | None = None
    ) -> Pagination:
        """Get a paginated, optionally searched, list of systems.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            search: Optional term matched against system ID and name.

        Returns:
            Pagination result of System instances.
        """
        return self.repo.paginate(page=page, per_page=per_page, search=search)

    def get_by_id(self, id: int) -> System:
        """Get system by ID.

        Args:
            id: System ID.

        Returns:
            System instance.

        Raises:
            NotFoundError: If system does not exist.
        """
        system = self.repo.get_by_id(id)
        if not system:
            raise NotFoundError(
                f"System with id {id} not found",
                resource_type="System",
                resource_id=id,
            )
        return system

    def create(
        self,
        name: str,
        icon: str = None,
        description: str = None,
        reference_url: str = None,
        icon_media_id: int | None = None,
    ) -> System:
        """Create a new game system.

        Args:
            name: System name (must be unique).
            icon: Optional icon path.
            description: Optional Markdown blurb rendered on the system's public page.
            reference_url: Optional canonical external page for the system.
            icon_media_id: Optional icon picked from the media library
                (overrides ``icon`` with its public URL).

        Returns:
            Created System instance.

        Raises:
            ValidationError: If name already exists, reference_url is malformed
                or the icon media is not an image.
        """
        if self.repo.get_by_name(name):
            raise ValidationError("System name already exists.", field="name")
        self._validate_reference_url(reference_url)
        icon_data = {"icon": icon, "icon_media_id": icon_media_id}
        self.media.apply_icon_choice(icon_data)
        system = System(
            name=name, description=description, reference_url=reference_url, **icon_data
        )
        self.repo.add(system)
        db.session.commit()
        self.clear_cache()
        logger.info(f"System {system.id} created: {sanitize_log_value(name)}")
        return system

    def update(self, id: int, data: dict) -> System:
        """Update an existing system.

        Args:
            id: System ID.
            data: Dictionary of fields to update.

        Returns:
            Updated System instance.

        Raises:
            ValidationError: If the new name is taken, reference_url is set and
                malformed, or the icon media is not an image.
        """
        system = self.repo.get_by_id_or_404(id)
        if "name" in data and data["name"] != system.name and self.repo.get_by_name(data["name"]):
            raise ValidationError("System name already exists.", field="name")
        if "reference_url" in data:
            self._validate_reference_url(data["reference_url"])
        self.media.apply_icon_choice(data)
        system.update_from_dict(data)
        db.session.commit()
        self.clear_cache()
        logger.info(f"System {id} updated")
        return system

    def delete(self, id: int) -> None:
        """Delete a system.

        Args:
            id: System ID.

        Raises:
            ResourceInUseError: If a game (draft included) still uses the system.
        """
        system = self.repo.get_by_id_or_404(id)
        if self.repo.is_in_use(id):
            raise ResourceInUseError(
                "System is used by games.", resource_type="System", resource_id=id
            )
        self.repo.delete(system)
        db.session.commit()
        self.clear_cache()
        logger.info(f"System {id} deleted")

    # -------------------------------------------------------------------
    # Public page: matchmaking lists + self-service interest toggle
    # -------------------------------------------------------------------

    def get_run_history(self, system_id: int) -> list[User]:
        """Get GMs who have actually run this system, from game history.

        Args:
            system_id: System ID.

        Returns:
            List of User instances, ordered by name.

        Raises:
            NotFoundError: If the system does not exist.
        """
        self.get_by_id(system_id)
        return self.repo.get_gm_history(system_id)

    def get_gm_stats(self, system_id: int, gm_id: str, exclude_game_id: int | None = None) -> dict:
        """Return a GM's experience with a system: games run and sessions played.

        Args:
            system_id: System ID.
            gm_id: GM user ID.
            exclude_game_id: Game left out of the tally (typically the one being viewed).

        Returns:
            Dict with "oneshots", "campaigns" and "sessions" counts.
        """
        return self.repo.get_gm_stats(gm_id, system_id, exclude_game_id)

    def get_players_stats(
        self, system_id: int, player_ids: list[str], exclude_game_id: int | None = None
    ) -> dict[str, dict]:
        """Return each player's experience with a system: games joined and sessions played.

        Args:
            system_id: System ID.
            player_ids: Player user IDs.
            exclude_game_id: Game left out of the tally (typically the one being viewed).

        Returns:
            Mapping of player ID to a dict with "oneshots", "campaigns" and "sessions" counts.
        """
        return self.repo.get_players_stats(player_ids, system_id, exclude_game_id)

    def get_activity(self, system_id: int, now: datetime | None = None) -> dict:
        """Return how much the club plays a system, per window of ``SYSTEM_ACTIVITY_PERIODS``.

        Counted like the club statistics: non-draft games with a played session
        in the window (the statistics periods' windows, ending now).

        Args:
            system_id: System ID.
            now: Reference time (defaults to now).

        Returns:
            Dict with ``windows`` (per period, in column order: ``period``,
            ``oneshots``, ``campaigns``, ``sessions``, ``players``) and
            ``last_session`` (the latest played session's start, or None).
        """
        now = now or now_utc()
        starts = {key: resolve_period(key, now).start for key in SYSTEM_ACTIVITY_PERIODS}
        return self.repo.get_activity(system_id, now, starts)

    def get_interested(self, system_id: int, role: str) -> list[UserSystemInterest]:
        """Get users who declared interest in a system for a given role.

        Args:
            system_id: System ID.
            role: "player" or "gm".

        Returns:
            List of UserSystemInterest instances, with ``user`` eager-loaded.

        Raises:
            NotFoundError: If the system does not exist.
            ValidationError: If role isn't a recognized interest role.
        """
        self.get_by_id(system_id)
        if role not in SYSTEM_INTEREST_ROLES:
            raise ValidationError("Invalid interest role.", field="role", details={"value": role})
        return self.interest_repo.list_by_system_and_role(system_id, role)

    def get_user_interests(self, system_id: int, user_id: str) -> dict[str, bool]:
        """Return whether the given user has declared interest, per role.

        Args:
            system_id: System ID.
            user_id: User ID.

        Returns:
            Dict keyed by role ("player", "gm"), values True/False.
        """
        return {
            role: self.interest_repo.get(user_id, system_id, role) is not None
            for role in SYSTEM_INTEREST_ROLES
        }

    def get_public_page(self, system_id: int, user_id: str | None = None) -> dict:
        """Assemble everything the system's public detail page needs.

        Validates the system exists once and reuses that check for the
        run-history and interest lists, instead of each one independently
        re-querying to confirm the system is still there.

        Args:
            system_id: System ID.
            user_id: Logged-in user's ID, or None for anonymous visitors.

        Returns:
            Dict with ``system``, ``gm_history``, ``gms_interested``,
            ``players_interested``, ``my_interests`` and ``activity`` (see
            :meth:`get_activity`) keys.

        Raises:
            NotFoundError: If the system does not exist.
        """
        system = self.get_by_id(system_id)
        return {
            "system": system,
            "gm_history": self.repo.get_gm_history(system_id),
            "gms_interested": self.interest_repo.list_by_system_and_role(
                system_id, SYSTEM_INTEREST_ROLE_GM
            ),
            "players_interested": self.interest_repo.list_by_system_and_role(
                system_id, SYSTEM_INTEREST_ROLE_PLAYER
            ),
            "my_interests": self.get_user_interests(system_id, user_id) if user_id else {},
            "activity": self.get_activity(system_id),
        }

    def toggle_interest(
        self, system_id: int, user_id: str, role: str, note: str | None = None
    ) -> bool:
        """Add or remove a user's declared interest in a system for a role.

        Args:
            system_id: System ID.
            user_id: User ID.
            role: "player" or "gm".
            note: Optional free text, only used when adding a new interest.

        Returns:
            True if interest was added, False if an existing one was removed.

        Raises:
            NotFoundError: If the system does not exist.
            ValidationError: If role isn't a recognized interest role.
        """
        self.get_by_id(system_id)
        if role not in SYSTEM_INTEREST_ROLES:
            raise ValidationError("Invalid interest role.", field="role", details={"value": role})

        uid = sanitize_log_value(user_id)
        existing = self.interest_repo.get(user_id, system_id, role)
        if existing:
            self.interest_repo.delete(existing)
            db.session.commit()
            logger.info(f"User {uid} removed {role} interest in system {system_id}")
            return False

        interest = UserSystemInterest(user_id=user_id, system_id=system_id, role=role, note=note)
        self.interest_repo.add(interest)
        db.session.commit()
        logger.info(f"User {uid} declared {role} interest in system {system_id}")
        return True

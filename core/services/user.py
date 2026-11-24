"""User service for user-related business logic."""

import logging
import re
from datetime import datetime, timezone

from config.constants import (
    FORMER_MEMBER_ID,
    ONBOARDING_HINTS,
    USER_ACTIVITY_PRECISION,
    USER_PLACEHOLDER_NAME,
)
from core.exceptions import NotFoundError, ValidationError
from core.extensions import db
from core.models import User
from core.models.user import get_user_profile as _get_user_profile
from core.repositories.base import Pagination
from core.repositories.user import UserRepository
from core.utils.logger import sanitize_log_value
from core.utils.timezone import now_utc

logger = logging.getLogger(__name__)


class UserService:
    """Service layer for User operations.

    Handles user retrieval, creation, and Discord profile management.
    """

    def __init__(self, repository=None):
        self.repo = repository or UserRepository()

    def get_by_id(self, user_id: str) -> User:
        """Get user by ID.

        Args:
            user_id: Discord user ID.

        Returns:
            User instance.

        Raises:
            NotFoundError: If user does not exist.
        """
        user = self.repo.get_by_id(user_id)
        if not user:
            raise NotFoundError(
                f"User with id {user_id} not found",
                resource_type="User",
                resource_id=user_id,
            )
        return user

    def get_for_update(self, user_id: str) -> User:
        """Get user by ID with a pessimistic row lock.

        Serializes concurrent operations that must not interleave for the same
        user (e.g. registering them to two overlapping games at once). Must be
        called within a transaction that will commit or roll back promptly, since
        the lock is held until then.

        Args:
            user_id: Discord user ID.

        Returns:
            Locked User instance.

        Raises:
            NotFoundError: If user does not exist.
        """
        user = self.repo.get_for_update(user_id)
        if not user:
            raise NotFoundError(
                f"User with id {user_id} not found",
                resource_type="User",
                resource_id=user_id,
            )
        return user

    def get_or_create(
        self, user_id: str, name: str = USER_PLACEHOLDER_NAME, username: str | None = None
    ) -> tuple[User, bool]:
        """Get an existing user or create a new one.

        Args:
            user_id: Discord user ID.
            name: Display name for new users. Defaults to USER_PLACEHOLDER_NAME.
            username: Stable Discord username (optional).

        Returns:
            Tuple of (User, created) where created is True if the user was new.
        """
        user = self.repo.get_by_id(user_id)
        if user:
            return user, False
        user = User(id=user_id, name=name, username=username)
        self.repo.add(user)
        db.session.commit()
        user.init_on_load()
        self.sync_profile(user)
        return user, True

    def get_all(self) -> list[User]:
        """Get all users.

        Returns:
            List of all User instances.
        """
        return self.repo.get_all()

    def list_paginated(
        self, page: int = 1, per_page: int = 25, search: str | None = None
    ) -> Pagination:
        """Get a paginated, optionally searched, list of users.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            search: Optional term matched against user ID and name.

        Returns:
            Pagination result of User instances.
        """
        return self.repo.paginate(page=page, per_page=per_page, search=search)

    def search(self, term: str, limit: int = 10) -> list[User]:
        """Return users matching a search term (id, name, or username).

        Args:
            term: Free-text search term (matched case-insensitively).
            limit: Maximum number of results to return.

        Returns:
            List of matching User instances (possibly empty).
        """
        if not term or not term.strip():
            return []
        found = self.repo.paginate(page=1, per_page=limit, search=term.strip()).items
        return [user for user in found if user.id != FORMER_MEMBER_ID]

    def resolve_input(self, value: str) -> User | None:
        """Resolve a Discord ID or a username/display name to a known user.

        A purely numeric value is treated as a Discord ID (created on the fly
        via :meth:`get_or_create`, preserving the existing behaviour). Any other
        value is matched against existing users; it resolves only when exactly
        one user matches.

        Args:
            value: Raw form input (Discord ID, username, or display name).

        Returns:
            The resolved User, or None when no unambiguous match exists.
        """
        value = (value or "").strip().lstrip("@")
        if not value:
            return None
        if re.fullmatch(r"\d{17,21}", value):
            user, _ = self.get_or_create(value)
            return user
        matches = self.repo.paginate(page=1, per_page=2, search=value).items
        return matches[0] if len(matches) == 1 else None

    def get_active_users(self) -> list[User]:
        """Get all users not marked as inactive.

        Returns:
            List of active User instances.
        """
        return self.repo.get_active_users()

    def get_active_user_ids(self) -> list[str]:
        """Get IDs of all users not marked as inactive.

        Lightweight query that avoids loading full ORM objects.

        Returns:
            List of active user ID strings.
        """
        return self.repo.get_active_user_ids()

    def get_inactive_users(self) -> list[User]:
        """Get all users marked as inactive.

        Returns:
            List of inactive User instances.
        """
        return self.repo.get_inactive_users()

    def get_inactive_user_ids(self) -> list[str]:
        """Get IDs of all users marked as inactive.

        Lightweight query that avoids loading full ORM objects.

        Returns:
            List of inactive user ID strings.
        """
        return self.repo.get_inactive_user_ids()

    def get_by_ids(self, ids: list[str]) -> list[User]:
        """Get users by a list of IDs.

        Args:
            ids: List of user ID strings.

        Returns:
            List of User instances matching the given IDs.
        """
        return self.repo.get_by_ids(ids)

    @staticmethod
    def get_user_profile(user_id: str, force_refresh: bool = False) -> dict:
        """Fetch a user's Discord profile.

        Args:
            user_id: Discord user ID.
            force_refresh: If True, bypass cache and fetch from Discord.

        Returns:
            Dict with 'name', 'avatar', and optionally 'not_found' keys.
        """
        return _get_user_profile(user_id, force_refresh=force_refresh)

    def persist_profile(self, user_id: str, profile: dict, reactivate: bool = False) -> None:
        """Persist a freshly fetched Discord profile to the database.

        Writes ``name`` (and ``avatar_url``, ``username`` when present) via a direct column
        update so the change is not silently dropped by the load-time name
        resolution in ``User.init_on_load``.

        Args:
            user_id: Discord user ID.
            profile: Profile dict from ``get_user_profile`` (a successful one,
                i.e. without ``not_found``/``error``).
            reactivate: When True, also clears the inactive flag
                (``not_player_as_of``) — used when an inactive user reappears.
        """
        values: dict = {"name": profile["name"]}
        if profile.get("avatar"):
            values["avatar_url"] = profile["avatar"]
        if profile.get("username"):
            values["username"] = profile["username"]
        if reactivate:
            values["not_player_as_of"] = None
        self.repo.update_fields(user_id, values)
        db.session.commit()

    def sync_profile(self, user: User) -> None:
        """Load a user's Discord profile now and store it (login, new users).

        Requests only read cached profiles (see ``ProfileLookup``): this is the
        one place a request may call Discord, for a single user. Reads Redis
        first; a failed lookup leaves the user as is.

        Args:
            user: The user to refresh, updated in place (name, avatar).
        """
        profile = _get_user_profile(user.id)
        if profile.get("error"):
            return
        self.persist_profile(user.id, profile)  # commits: ``name`` reloads from it
        user.avatar = profile["avatar"]

    def update(self, user_id: str, data: dict) -> User:
        """Update an existing user's editable fields.

        Args:
            user_id: Discord user ID.
            data: Dictionary of fields to update (name, username, not_player_as_of).

        Returns:
            Updated User instance.

        Raises:
            NotFoundError: If user does not exist.
        """
        user = self.get_by_id(user_id)
        user.update_from_dict(data)
        db.session.commit()
        logger.info(
            f"User {sanitize_log_value(user_id)} updated "
            f"(fields: {sanitize_log_value(', '.join(sorted(data)))})"
        )
        return user

    def update_game_defaults(self, user_id: str, data: dict) -> User:
        """Update a user's whitelisted game-form defaults.

        Args:
            user_id: Discord user ID.
            data: Raw mapping of proposed defaults (e.g. submitted form data).
                Only whitelisted fields are persisted; everything else is
                dropped (see ``core.utils.game_form_defaults.
                USER_DEFAULT_FIELDS``). A whitelisted field submitted empty or
                invalid is cleared rather than kept.

        Returns:
            Updated User instance.

        Raises:
            NotFoundError: If user does not exist.
        """
        from core.utils.game_form_defaults import sanitize_user_defaults

        user = self.get_by_id(user_id)
        user.game_defaults = sanitize_user_defaults(data)
        db.session.commit()
        logger.info(f"User {sanitize_log_value(user_id)} updated their game-form defaults")
        return user

    def get_seen_hints(self, user_id: str) -> list[str]:
        """List the guided-tour hints a user has already seen.

        Args:
            user_id: Discord user ID.

        Returns:
            Sorted hint names (a subset of ``ONBOARDING_HINTS``).

        Raises:
            NotFoundError: If user does not exist.
        """
        user = self.get_by_id(user_id)
        return sorted(hint for hint, seen in (user.seen_hints or {}).items() if seen)

    def mark_hint_seen(self, user_id: str, hint: str) -> list[str]:
        """Record that a user has seen a guided-tour hint (idempotent).

        Args:
            user_id: Discord user ID.
            hint: One of ``ONBOARDING_HINTS``.

        Returns:
            The user's seen hints after the change.

        Raises:
            ValidationError: If the hint is unknown.
            NotFoundError: If user does not exist.
        """
        if hint not in ONBOARDING_HINTS:
            raise ValidationError(f"Unknown guided-tour hint: {hint}")
        user = self.get_by_id(user_id)
        if not (user.seen_hints or {}).get(hint):
            user.seen_hints = {**(user.seen_hints or {}), hint: True}
            db.session.commit()
            logger.info(f"User {sanitize_log_value(user_id)} saw the {hint} hint")
        return sorted(hint_name for hint_name, seen in user.seen_hints.items() if seen)

    @staticmethod
    def record_activity(user: User, *, commit: bool = False) -> None:
        """Note that a member is active now (``last_seen_at``), to the hour.

        By default it goes with the caller's transaction.

        Args:
            user: The member acting (never the target of an admin's view-as).
            commit: Commit it, for a caller without a transaction of its own.
        """
        now = now_utc()
        if user.last_seen_at is None or now - user.last_seen_at >= USER_ACTIVITY_PRECISION:
            user.last_seen_at = now
            if commit:
                db.session.commit()

    def mark_inactive(self, user_id: str) -> User:
        """Mark a user as inactive (left the Discord server).

        Args:
            user_id: Discord user ID.

        Returns:
            Updated User instance.

        Raises:
            NotFoundError: If user does not exist.
        """
        user = self.get_by_id(user_id)
        user.not_player_as_of = datetime.now(timezone.utc)
        db.session.commit()
        logger.info(f"User {sanitize_log_value(user_id)} marked inactive")
        return user

    def validate_impersonation_target(self, admin_id: str, target_id: str) -> User:
        """Validate and return the user a superuser admin may impersonate.

        Pure validation: the view-as session itself is
        ``ApiAuthService.start_impersonation``'s.

        Args:
            admin_id: Discord ID of the admin starting the impersonation.
            target_id: Discord ID of the user to impersonate.

        Returns:
            The target User instance.

        Raises:
            ValidationError: If the admin targets themselves.
            NotFoundError: If the target user does not exist.
        """
        if admin_id == target_id:
            raise ValidationError("Cannot impersonate yourself.", field="user_id")
        return self.get_by_id(target_id)

    def clear_inactive(self, user_id: str) -> User:
        """Clear the inactive flag for a user (they have rejoined).

        Args:
            user_id: Discord user ID.

        Returns:
            Updated User instance.

        Raises:
            NotFoundError: If user does not exist.
        """
        user = self.get_by_id(user_id)
        user.not_player_as_of = None
        db.session.commit()
        return user

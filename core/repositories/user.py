"""User repository for user data access."""

from datetime import datetime
from typing import Optional

from sqlalchemy import func

from config.constants import FORMER_MEMBER_ID, GAME_STATUS_DRAFT
from core.models import Game, User
from core.models.game import players_table
from core.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    """Repository for User entities."""

    model_class = User
    search_columns = [User.id, User.name, User.username]

    def base_query(self):
        """Return all users ordered by display name."""
        return self.session.query(User).order_by(User.name)

    def get_for_update(self, user_id: str) -> Optional[User]:
        """Get user with pessimistic lock for updates.

        Uses SELECT FOR UPDATE to serialize concurrent operations that must not
        interleave for the same user (e.g. registering them to two overlapping
        games at once).

        Args:
            user_id: User ID to lock.

        Returns:
            User instance with exclusive lock, or None if not found.
        """
        return self.session.query(User).filter_by(id=user_id).with_for_update().first()

    def get_active_users(self) -> list[User]:
        """Retrieve all users not marked as inactive.

        Returns:
            List of User instances where not_player_as_of is NULL.
        """
        return self.session.query(User).filter(User.not_player_as_of.is_(None)).all()

    def get_active_user_ids(self) -> list[str]:
        """Retrieve IDs of all users not marked as inactive.

        Uses a scalar query to avoid loading full ORM objects
        (and triggering init_on_load).

        Returns:
            List of user ID strings where not_player_as_of is NULL.
        """
        rows = self.session.query(User.id).filter(User.not_player_as_of.is_(None)).all()
        return [row[0] for row in rows]

    def get_stored_name(self, user_id: str) -> str | None:
        """Retrieve the name kept in the database, whatever Discord now says.

        Args:
            user_id: User ID.

        Returns:
            The name, or None (no such user, or no name).
        """
        return self.session.query(User.name).filter(User.id == user_id).scalar()

    def count_by_age_bracket(self) -> dict[str, int]:
        """Count the current members of each known age bracket.

        Returns:
            Members per bracket.
        """
        return self._count_by(User.age_bracket)

    def count_by_gender(self) -> dict[str, int]:
        """Count the current members of each gender given.

        Returns:
            Members per gender.
        """
        return self._count_by(User.gender)

    def count_by_experience(self) -> dict[int, int]:
        """Count the current members of each level of experience given.

        Returns:
            Members per level.
        """
        return self._count_by(User.experience)

    def _count_by(self, column) -> dict:
        rows = (
            self.session.query(column, func.count(User.id))
            .filter(column.isnot(None), User.not_player_as_of.is_(None))
            .group_by(column)
        )
        return dict(rows)

    def find_names_in_age_bracket(self, bracket: str, before: datetime) -> list[str]:
        """Find the current members whose age bracket was last confirmed before an instant.

        Args:
            bracket: The bracket.
            before: The instant.

        Returns:
            Their stored names, the longest unconfirmed first.
        """
        rows = (
            self.session.query(User.name)
            .filter(
                User.age_bracket == bracket,
                User.age_bracket_set_at < before,
                User.not_player_as_of.is_(None),
            )
            .order_by(User.age_bracket_set_at, User.id)
        )
        return [row[0] for row in rows]

    def get_ids_in_live_games(self) -> list[str]:
        """Retrieve IDs of the active GMs and players of the open and closed games.

        Returns:
            List of user ID strings, each once.
        """
        live = Game.status.in_(("open", "closed"))
        gms = self.session.query(Game.gm_id).filter(live)
        players = (
            self.session.query(players_table.c.player_id)
            .join(Game, Game.id == players_table.c.game_id)
            .filter(live)
        )
        rows = self.session.query(User.id).filter(
            User.not_player_as_of.is_(None), User.id.in_(gms.union(players))
        )
        return [row[0] for row in rows]

    def get_inactive_user_ids(self) -> list[str]:
        """Retrieve IDs of all users marked as inactive.

        Uses a scalar query to avoid loading full ORM objects
        (and triggering init_on_load).

        Returns:
            List of user ID strings where not_player_as_of is set.
        """
        rows = self.session.query(User.id).filter(User.not_player_as_of.isnot(None)).all()
        return [row[0] for row in rows if row[0] != FORMER_MEMBER_ID]

    def update_fields(self, user_id: str, values: dict) -> None:
        """Apply a partial column update without loading the ORM object.

        Uses a Core UPDATE so the write is not suppressed by the display-name
        resolution performed in ``User.init_on_load`` (which, in background
        contexts, sets ``name`` at load time and makes an identical ORM
        assignment a no-op).

        Args:
            user_id: Discord user ID.
            values: Mapping of column names to new values.
        """
        if not values:
            return
        self.session.query(User).filter(User.id == user_id).update(
            values, synchronize_session=False
        )

    def get_by_ids(self, ids: list[str]) -> list[User]:
        """Retrieve users by a list of IDs.

        Args:
            ids: List of user ID strings.

        Returns:
            List of User instances matching the given IDs.
        """
        if not ids:
            return []
        return self.session.query(User).filter(User.id.in_(ids)).all()

    def admin_ids(self, ids: list[str]) -> set[str]:
        """Which of some ids are admins, as QuestMaster last saw them (``admin_seen``).

        Args:
            ids: User ids.

        Returns:
            Those of accounts last seen holding the admin role.
        """
        if not ids:
            return set()
        query = self.session.query(User.id).filter(User.id.in_(ids), User.admin_seen.is_(True))
        return {row.id for row in query}

    def find_gms_by_name(self, term: str, limit: int) -> list[User]:
        """The members who ran a published game, whose stored name contains a term.

        Args:
            term: Part of the name (case-insensitive).
            limit: Most users returned.

        Returns:
            Up to ``limit`` users, by name.
        """
        ran_a_game = (
            self.session.query(Game.id)
            .filter(Game.gm_id == User.id, Game.status != GAME_STATUS_DRAFT)
            .exists()
        )
        return (
            self.session.query(User)
            .filter(
                User.id != FORMER_MEMBER_ID,
                User.name.icontains(term, autoescape=True),
                ran_a_game,
            )
            .order_by(User.name)
            .limit(limit)
            .all()
        )

    def find_members_by_name(self, term: str, limit: int) -> list[User]:
        """The current members whose stored name contains a term (their profile is found so).

        Args:
            term: Part of the name (case-insensitive).
            limit: Most users returned.

        Returns:
            Up to ``limit`` users still in the club, by name.
        """
        return (
            self.session.query(User)
            .filter(
                User.id != FORMER_MEMBER_ID,
                User.not_player_as_of.is_(None),
                User.name.icontains(term, autoescape=True),
            )
            .order_by(User.name)
            .limit(limit)
            .all()
        )

    def get_inactive_users(self) -> list[User]:
        """Retrieve all users marked as inactive.

        Returns:
            List of User instances where not_player_as_of is set.
        """
        return self.session.query(User).filter(User.not_player_as_of.isnot(None)).all()

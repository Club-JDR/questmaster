"""System repository for game system data access."""

from datetime import datetime

from sqlalchemy import ColumnElement, and_, distinct, func

from config.constants import (
    FORMER_MEMBER_ID,
    GAME_STATUS_DRAFT,
    GAME_TYPE_CAMPAIGN,
    GAME_TYPE_ONESHOT,
    USER_PLACEHOLDER_NAME,
)
from core.models import Game, GameSession, System, User
from core.models.game import players_table
from core.repositories.base import BaseRepository

_TYPE_KEYS = {GAME_TYPE_ONESHOT: "oneshots", GAME_TYPE_CAMPAIGN: "campaigns"}


class SystemRepository(BaseRepository[System]):
    """Repository for System entities."""

    model_class = System
    search_columns = [System.id, System.name]

    def base_query(self):
        """Return all systems ordered by name."""
        return self.session.query(System).order_by(System.name)

    def get_all_ordered(self) -> list[System]:
        """Retrieve all systems ordered by name.

        Returns:
            List of System instances sorted alphabetically.
        """
        return self.session.query(System).order_by(System.name).all()

    def get_by_name(self, name: str) -> System | None:
        """Find a system by its name.

        Args:
            name: System name to search for.

        Returns:
            System instance if found, None otherwise.
        """
        return self.session.query(System).filter_by(name=name).first()

    def is_in_use(self, system_id: int) -> bool:
        """Whether any game (draft included) uses this system.

        Args:
            system_id: System ID.

        Returns:
            True if at least one game references the system.
        """
        return self.session.query(Game.id).filter(Game.system_id == system_id).first() is not None

    def get_gm_history(self, system_id: int) -> list[User]:
        """Return distinct GMs who have run this system, from actual game history.

        Only non-draft games count, so unpublished announcements never
        contribute to this "who's already run it" signal. Placeholder users
        (unresolved Discord profiles) are excluded since they aren't a real
        person to recommend as a contact.

        Args:
            system_id: System ID.

        Returns:
            List of User instances ordered by name.
        """
        return (
            self.session.query(User)
            .join(Game, Game.gm_id == User.id)
            .filter(
                Game.system_id == system_id,
                Game.status != GAME_STATUS_DRAFT,
                User.name != USER_PLACEHOLDER_NAME,
                User.id != FORMER_MEMBER_ID,
            )
            .distinct()
            .order_by(User.name)
            .all()
        )

    def get_gm_stats(self, gm_id: str, system_id: int, exclude_game_id: int | None = None) -> dict:
        """Return a GM's tally of non-draft games played and played sessions on a system.

        Args:
            gm_id: GM user ID.
            system_id: System ID.
            exclude_game_id: Game left out of the tally (typically the one being viewed).

        Returns:
            Dict with "oneshots", "campaigns" and "sessions" counts.
        """
        return self._tally(Game.gm_id, [gm_id], system_id, exclude_game_id)[gm_id]

    def get_players_stats(
        self, player_ids: list[str], system_id: int, exclude_game_id: int | None = None
    ) -> dict[str, dict]:
        """Return each player's tally of non-draft games played and played sessions on a system.

        Args:
            player_ids: Player user IDs.
            system_id: System ID.
            exclude_game_id: Game left out of the tally (typically the one being viewed).

        Returns:
            Mapping of player ID to a dict with "oneshots", "campaigns" and "sessions" counts.
        """
        return self._tally(players_table.c.player_id, player_ids, system_id, exclude_game_id)

    def _tally(
        self,
        user_col: ColumnElement,
        user_ids: list[str],
        system_id: int,
        exclude_game_id: int | None,
    ) -> dict[str, dict]:
        """Aggregate games by type and played sessions per user, in two grouped queries.

        A game counts once one of its sessions started, as the system's activity counts them
        (``get_activity``): a game still to come is no experience. ``user_col`` is either
        ``Game.gm_id`` or the ``game_players.player_id`` column; the latter pulls the
        association table into the join.
        """
        stats = {uid: {"oneshots": 0, "campaigns": 0, "sessions": 0} for uid in user_ids}
        if not user_ids:
            return stats

        filters = [
            user_col.in_(user_ids),
            Game.system_id == system_id,
            Game.status != GAME_STATUS_DRAFT,
        ]
        if exclude_game_id is not None:
            filters.append(Game.id != exclude_game_id)

        def base(*columns):
            query = self.session.query(*columns).select_from(Game)
            if user_col.table is players_table:
                query = query.join(players_table, players_table.c.game_id == Game.id)
            return query.filter(*filters)

        played = (
            self.session.query(GameSession.id)
            .filter(GameSession.game_id == Game.id, GameSession.start <= func.now())
            .exists()
        )
        by_type = (
            base(user_col, Game.type, func.count(Game.id))
            .filter(played)
            .group_by(user_col, Game.type)
        )
        for user_id, game_type, count in by_type:
            key = _TYPE_KEYS.get(game_type)
            if key:
                stats[user_id][key] = count

        sessions = (
            base(user_col, func.count(GameSession.id))
            .join(GameSession, GameSession.game_id == Game.id)
            .filter(GameSession.start <= func.now())
            .group_by(user_col)
        )
        for user_id, count in sessions:
            stats[user_id]["sessions"] = count
        return stats

    def get_activity(
        self, system_id: int, now: datetime, starts: dict[str, datetime | None]
    ) -> dict:
        """Return how much the club played a system in each window, from its played sessions.

        Only non-draft games and sessions that started by ``now`` count. A game
        counts in a window when one of its sessions started in it, so a campaign
        counts in every window it played in. Players are the registered players
        of those games (the former-member account left out).

        Args:
            system_id: System ID.
            now: Current time: later sessions are not played yet.
            starts: Window key to its inclusive start, None for no bound; the
                windows end at ``now``.

        Returns:
            Dict with ``windows`` (one dict per key of ``starts``, in order:
            ``period``, ``oneshots``, ``campaigns``, ``sessions``, ``players``)
            and ``last_session`` (the latest played session's start, or None).
        """
        played = [
            Game.system_id == system_id,
            Game.status != GAME_STATUS_DRAFT,
            GameSession.start <= now,
        ]
        counts, last_session = self._activity_counts(played, starts)
        players = self._activity_players(played, starts)
        windows = [{"period": key, **counts[key], "players": players[key]} for key in starts]
        return {"windows": windows, "last_session": last_session}

    def _activity_counts(
        self, played: list, starts: dict[str, datetime | None]
    ) -> tuple[dict[str, dict], datetime | None]:
        """Games per type and sessions per window, and the last session, in one query."""
        columns = []
        for start in starts.values():
            window = _since(start)
            for game_type in _TYPE_KEYS:
                columns.append(
                    func.count(distinct(Game.id)).filter(and_(Game.type == game_type, *window))
                )
            sessions = func.count(GameSession.id)
            columns.append(sessions.filter(and_(*window)) if window else sessions)
        columns.append(func.max(GameSession.start))
        row = list(
            self.session.query(*columns)
            .select_from(Game)
            .join(GameSession, GameSession.game_id == Game.id)
            .filter(*played)
            .one()
        )
        counts = {}
        for key in starts:
            counts[key] = {name: row.pop(0) for name in (*_TYPE_KEYS.values(), "sessions")}
        return counts, row[0]

    def _activity_players(
        self, played: list, starts: dict[str, datetime | None]
    ) -> dict[str, int]:
        """Distinct registered players per window, in one query."""
        columns = []
        for start in starts.values():
            window = _since(start)
            players = func.count(distinct(players_table.c.player_id))
            columns.append(players.filter(and_(*window)) if window else players)
        row = (
            self.session.query(*columns)
            .select_from(Game)
            .join(GameSession, GameSession.game_id == Game.id)
            .join(players_table, players_table.c.game_id == Game.id)
            .filter(*played, players_table.c.player_id != FORMER_MEMBER_ID)
            .one()
        )
        return dict(zip(starts, row, strict=True))


def _since(start: datetime | None) -> list:
    """The conditions keeping the sessions started from ``start`` (none when unbounded)."""
    return [] if start is None else [GameSession.start >= start]

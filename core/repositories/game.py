"""Game repository for data access."""

from collections.abc import Collection
from datetime import date, datetime, time, timedelta
from typing import Optional

from sqlalchemy import (
    Integer,
    Interval,
    Time,
    and_,
    case,
    cast,
    exists,
    false,
    func,
    literal,
    or_,
    select,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import aliased, joinedload, selectinload, subqueryload

from config.constants import FORMER_MEMBER_ID, GAME_STATUS_DRAFT, GAME_TYPE_CAMPAIGN
from core.models import Game, GameSession, GameViewer, User
from core.models.game import players_table
from core.repositories.base import BaseRepository, Pagination, paginate_query
from core.repositories.list_filters import Bounds
from core.utils.timezone import APP_TIMEZONE, now_utc


def _card_options() -> tuple:
    """Eager loads for listing games: what a card and ``to_dict()`` read.

    The GM, system, VTT and special event (one row each) are joined; players
    and sessions come in one ``SELECT ... IN`` per page, so a list costs the
    same few queries whatever its length.

    Returns:
        Loader options for ``Query.options()``.
    """
    return (
        joinedload(Game.gm),
        joinedload(Game.system),
        joinedload(Game.vtt),
        joinedload(Game.special_event),
        selectinload(Game.players),
        selectinload(Game.sessions),
    )


def _filter_age(query, moment, days: Bounds):
    """Keep the rows whose ``moment`` is some whole days old.

    Args:
        query: Query to filter.
        moment: Timestamp expression; a row without one is dropped.
        days: Fewest and most days elapsed.

    Returns:
        The filtered query.
    """
    now = now_utc()
    if days.min is not None:
        query = query.filter(moment <= now - timedelta(days=days.min))
    if days.max is not None:
        query = query.filter(moment > now - timedelta(days=days.max + 1))
    return query


class GameRepository(BaseRepository[Game]):
    """Repository for Game entity.

    Provides data access methods for games including queries, filtering, and search.
    All methods return models or None - exceptions for 404s should be raised by services.
    """

    model_class = Game
    search_columns = [Game.name, Game.slug]

    def base_query(self):
        """Return all games ordered by date (most recent first), players and GM loaded.

        Feeds the admin list, whose rows serialise ``player_ids``, the GM and the last session.
        """
        return (
            self.session.query(Game)
            .options(
                selectinload(Game.players), selectinload(Game.gm), selectinload(Game.sessions)
            )
            .order_by(Game.date.desc())
        )

    def paginate_admin(self, page: int = 1, per_page: int = 25, filters: dict | None = None):
        """Return a page of every game (see :meth:`base_query`), filtered, for the admin list.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            filters: Dict containing (each optional; absent = no filter):
                - search: Text the name or the slug contains
                - status: List of statuses, drafts included
                - trophies_awarded: Whether the game's badges were awarded
                - idle_days, paused_days: ``Bounds``, see :meth:`_apply_dormancy`
                - game_type, restriction, system_id, vtt_id, gm_name: As in :meth:`search`

        Returns:
            Pagination of matching games, newest first.
        """
        filters = {"game_type": [], "restriction": [], **(filters or {})}
        query = self.apply_search(self.base_query(), filters.get("search"))
        if filters.get("status"):
            query = query.filter(Game.status.in_(filters["status"]))
        if filters.get("trophies_awarded") is not None:
            query = query.filter(Game.trophies_awarded.is_(filters["trophies_awarded"]))
        query = self._apply_dormancy(query, filters)
        query = self._apply_filters(query, filters)
        return paginate_query(query, page, per_page)

    @staticmethod
    def _apply_dormancy(query, filters: dict):
        """Keep the games left without a session, or paused, for some days.

        Args:
            query: Query over games.
            filters: Dict containing (each a ``Bounds`` in days, optional):
                - idle_days: Since the end of the last session, planned ones included, or
                  the game's date if later; open and closed games that are not paused
                - paused_days: Since the pause began

        Returns:
            The filtered query.
        """
        idle, paused = filters.get("idle_days"), filters.get("paused_days")
        if idle:
            last_end = (
                select(func.max(GameSession.end))
                .where(GameSession.game_id == Game.id)
                .correlate(Game)
                .scalar_subquery()
            )
            query = query.filter(Game.status.in_(("open", "closed")), Game.paused_at.is_(None))
            query = _filter_age(query, func.greatest(Game.date, last_end), idle)
        if paused:
            query = _filter_age(query, Game.paused_at, paused)
        return query

    def find_live_with_channel(self, ids: Collection[int] | None = None) -> list[Game]:
        """Return the open and closed games that have a Discord channel, players loaded.

        Args:
            ids: Only among these games (None: all of them).

        Returns:
            List of Game instances, oldest id first.
        """
        query = (
            self.session.query(Game)
            .options(subqueryload(Game.players))
            .filter(Game.status.in_(("open", "closed")), Game.channel.isnot(None))
        )
        if ids is not None:
            query = query.filter(Game.id.in_(ids))
        return query.order_by(Game.id).all()

    def find_live_by_member(self, user_id: str) -> list[Game]:
        """Return the open and closed games someone runs or plays in.

        Args:
            user_id: Their user ID.

        Returns:
            List of Game instances, by name.
        """
        return (
            self.session.query(Game)
            .filter(
                Game.status.in_(("open", "closed")),
                or_(Game.gm_id == user_id, Game.players.any(User.id == user_id)),
            )
            .order_by(Game.name)
            .all()
        )

    def get_all_ordered(self) -> list[Game]:
        """Retrieve all games ordered by date (most recent first).

        Returns:
            List of Game instances.
        """
        return self.session.query(Game).order_by(Game.date.desc()).all()

    def count_published(self) -> int:
        """Count the games ever published (every status except draft).

        Returns:
            Number of open, closed and archived games.
        """
        return self.session.query(Game).filter(Game.status != GAME_STATUS_DRAFT).count()

    def get_by_slug(self, slug: str) -> Optional[Game]:
        """Get game by slug.

        Args:
            slug: URL-safe game identifier.

        Returns:
            Game instance or None if not found.
        """
        return self.session.query(Game).filter_by(slug=slug).first()

    def get_by_channel(self, channel_id: str) -> Optional[Game]:
        """Get the game whose Discord channel is ``channel_id``.

        Args:
            channel_id: Discord channel ID the command was invoked in.

        Returns:
            The matching Game, or None if the channel isn't a game channel.
        """
        return self.session.query(Game).filter_by(channel=str(channel_id)).first()

    def get_all_slugs(self) -> set[str]:
        """Get all existing game slugs.

        Returns:
            Set of all game slugs.
        """
        return {g.slug for g in self.session.query(Game.slug).all()}

    def find_by_gm(self, gm_id: str) -> list[Game]:
        """Find all games by GM.

        Args:
            gm_id: GM user ID.

        Returns:
            List of games GMed by this user, players loaded.
        """
        return (
            self.session.query(Game)
            .options(selectinload(Game.players))
            .filter_by(gm_id=gm_id)
            .all()
        )

    def find_by_player(self, player_id: str) -> list[Game]:
        """Find all games where user is a player.

        Args:
            player_id: Player user ID.

        Returns:
            List of games where user is registered as player, players loaded.
        """
        return (
            self.session.query(Game)
            .join(Game.players)
            .options(selectinload(Game.players))
            .filter(User.id == player_id)
            .all()
        )

    def find_by_viewer(self, user_id: str) -> list[Game]:
        """Find all games a user follows as a viewer (spectator).

        Args:
            user_id: Viewer's user ID.

        Returns:
            List of games this user follows as a spectator, regardless of status,
            players loaded.
        """
        return (
            self.session.query(Game)
            .join(GameViewer, GameViewer.game_id == Game.id)
            .options(selectinload(Game.players))
            .filter(GameViewer.user_id == user_id)
            .all()
        )

    def find_by_gm_with_relations(self, gm_id: str) -> list[Game]:
        """Return all games GMed by a user, with stats relations eager-loaded.

        Loads system, vtt, sessions and players to avoid N+1 queries when
        aggregating dashboard statistics. Draft games are excluded so unpublished
        announcements never contribute to statistics.

        Args:
            gm_id: GM user ID.

        Returns:
            List of non-draft games GMed by this user.
        """
        return (
            self.session.query(Game)
            .options(
                joinedload(Game.system),
                joinedload(Game.vtt),
                subqueryload(Game.sessions),
                subqueryload(Game.players),
            )
            .filter(Game.gm_id == gm_id, Game.status != GAME_STATUS_DRAFT)
            .all()
        )

    def find_by_player_with_relations(self, player_id: str) -> list[Game]:
        """Return all games a user plays in, with stats relations eager-loaded.

        Loads gm, system, vtt, sessions and players to avoid N+1 queries when
        aggregating dashboard statistics. Draft games are excluded so unpublished
        announcements never contribute to statistics.

        Args:
            player_id: Player user ID.

        Returns:
            List of non-draft games where the user is registered as a player.
        """
        return (
            self.session.query(Game)
            .join(Game.players)
            .options(
                joinedload(Game.gm),
                joinedload(Game.system),
                joinedload(Game.vtt),
                subqueryload(Game.sessions),
                subqueryload(Game.players),
            )
            .filter(User.id == player_id, Game.status != GAME_STATUS_DRAFT)
            .all()
        )

    def find_shared_played(self, user_a: str, user_b: str, before: datetime) -> list[Game]:
        """The non-draft games two members took part in together, with a session before a time.

        Taking part is running the game or being registered on it; the session
        makes it a game they actually played (a sign-up alone is not enough).

        Args:
            user_a: One member's ID.
            user_b: The other's.
            before: A session must have started before this instant.

        Returns:
            Those games, latest first, their sessions loaded.
        """

        def takes_part(user_id: str):
            return or_(Game.gm_id == user_id, Game.players.any(User.id == user_id))

        return (
            self.session.query(Game)
            .options(subqueryload(Game.sessions))
            .filter(
                Game.status != GAME_STATUS_DRAFT,
                takes_part(user_a),
                takes_part(user_b),
                Game.sessions.any(GameSession.start < before),
            )
            .order_by(Game.date.desc())
            .all()
        )

    def find_by_viewer_with_relations(self, user_id: str) -> list[Game]:
        """Return all games a user follows as a viewer, with stats relations eager-loaded.

        Loads gm, system, vtt, sessions and players to avoid N+1 queries when
        aggregating dashboard statistics. Draft games are excluded so unpublished
        announcements never contribute to statistics.

        Args:
            user_id: Viewer's user ID.

        Returns:
            List of non-draft games this user follows as a spectator.
        """
        return (
            self.session.query(Game)
            .join(GameViewer, GameViewer.game_id == Game.id)
            .options(
                joinedload(Game.gm),
                joinedload(Game.system),
                joinedload(Game.vtt),
                subqueryload(Game.sessions),
                subqueryload(Game.players),
            )
            .filter(GameViewer.user_id == user_id, Game.status != GAME_STATUS_DRAFT)
            .all()
        )

    def find_schedule_relevant_games(self, user_id: str) -> list[Game]:
        """Return non-draft games a user is involved in, for schedule-conflict checks.

        Includes games where the user is GM *or* a player. Only eager-loads
        ``sessions`` (needed to compute each game's occupied time windows) —
        unlike ``find_by_gm_with_relations``/``find_by_player_with_relations``,
        it skips ``gm``/``system``/``vtt``/``players``, which schedule-conflict
        checks never read, to keep this query cheap when run under a row lock.

        Args:
            user_id: User ID (GM or player).

        Returns:
            List of matching non-draft games, deduplicated.
        """
        gm_games = (
            self.session.query(Game)
            .options(subqueryload(Game.sessions))
            .filter(Game.gm_id == user_id, Game.status != GAME_STATUS_DRAFT)
            .all()
        )
        player_games = (
            self.session.query(Game)
            .join(Game.players)
            .options(subqueryload(Game.sessions))
            .filter(User.id == user_id, Game.status != GAME_STATUS_DRAFT)
            .all()
        )
        return list({g.id: g for g in (*gm_games, *player_games)}.values())

    def find_all_with_relations(self) -> list[Game]:
        """Return every game with stats relations eager-loaded.

        Loads the GM, system, vtt, sessions and players to avoid N+1 queries
        when aggregating app-wide statistics. Draft games are excluded so unpublished
        announcements never contribute to statistics.

        Returns:
            List of all non-draft games.
        """
        return (
            self.session.query(Game)
            .options(
                joinedload(Game.gm),
                joinedload(Game.system),
                joinedload(Game.vtt),
                subqueryload(Game.sessions),
                subqueryload(Game.players),
            )
            .filter(Game.status != GAME_STATUS_DRAFT)
            .all()
        )

    @staticmethod
    def _participations():
        """Who took part in which non-draft game, current members only, as a subquery.

        One row per (game, member): the GM, then each registered player (a GM
        registered on their own game counts once). Former members (the
        placeholder account, or a member who lost the player role) are left out.

        Returns:
            A subquery with ``game_id``, ``type``, ``gm_id`` and ``user_id``.
        """
        current = (
            Game.status != GAME_STATUS_DRAFT,
            User.id != FORMER_MEMBER_ID,
            User.not_player_as_of.is_(None),
        )
        as_gm = (
            select(Game.id.label("game_id"), Game.type, Game.gm_id, Game.gm_id.label("user_id"))
            .join(User, User.id == Game.gm_id)
            .where(*current)
        )
        as_player = (
            select(Game.id, Game.type, Game.gm_id, players_table.c.player_id)
            .join(players_table, players_table.c.game_id == Game.id)
            .join(User, User.id == players_table.c.player_id)
            .where(*current)
        )
        return as_gm.union(as_player).subquery("part")

    def network_pairs(self) -> list[tuple]:
        """Count, for each pair of current members, the non-draft games they shared.

        Returns:
            Rows ``(a, b, a_ran, b_ran, mates, campaign)``, ``a < b``: games ``a``
            ran with ``b`` as a player, games ``b`` ran with ``a`` as a player,
            games both played in, and whether one of them was a campaign.
        """
        part = self._participations()
        a, b = aliased(part, name="a"), aliased(part, name="b")

        def games_where(condition):
            return func.count().filter(condition)

        query = (
            select(
                a.c.user_id,
                b.c.user_id,
                games_where(a.c.gm_id == a.c.user_id),
                games_where(a.c.gm_id == b.c.user_id),
                games_where(and_(a.c.gm_id != a.c.user_id, a.c.gm_id != b.c.user_id)),
                func.bool_or(a.c.type == GAME_TYPE_CAMPAIGN),
            )
            .join(b, and_(a.c.game_id == b.c.game_id, a.c.user_id < b.c.user_id))
            .group_by(a.c.user_id, b.c.user_id)
        )
        return [tuple(row) for row in self.session.execute(query)]

    def network_members(self) -> list[tuple]:
        """The current members who took part in a non-draft game, with how many.

        Returns:
            Rows ``(id, name, games)``, by name; the stored name, so no Discord
            profile is looked up.
        """
        part = self._participations()
        query = (
            select(User.id, User.name, func.count(part.c.game_id))
            .join(part, part.c.user_id == User.id)
            .group_by(User.id, User.name)
            .order_by(User.name, User.id)
        )
        return [tuple(row) for row in self.session.execute(query)]

    def find_by_special_event(self, event_id: int) -> list[Game]:
        """Find all games for a special event.

        Args:
            event_id: Special event ID.

        Returns:
            List of games linked to this special event, GM loaded.
        """
        return (
            self.session.query(Game)
            .options(joinedload(Game.gm))
            .filter_by(special_event_id=event_id)
            .all()
        )

    def get_player_leaderboard_for_event(
        self, event_id: int, limit: int = 10
    ) -> list[tuple[User, int]]:
        """Get the player leaderboard for a special event.

        Ranks users by how many of the event's games they are registered in as
        a player. Only counts games whose GM actually awarded trophies when
        archiving (``trophies_awarded``) — this implies the game is archived,
        so drafts, open and closed games are excluded too, along with archived
        games the GM chose not to award trophies for.

        Args:
            event_id: Special event ID to scope the leaderboard to.
            limit: Maximum number of entries to return. Defaults to 10.

        Returns:
            List of (User, game_count) tuples ordered by game_count descending.
        """
        return (
            self.session.query(User, func.count(Game.id).label("total"))
            .join(Game.players)
            .filter(
                Game.special_event_id == event_id,
                Game.trophies_awarded.is_(True),
            )
            .group_by(User.id)
            .order_by(func.count(Game.id).desc())
            .limit(limit)
            .all()
        )

    def get_gm_leaderboard_for_event(
        self, event_id: int, limit: int = 10
    ) -> list[tuple[User, int]]:
        """Get the GM leaderboard for a special event.

        Ranks users by how many of the event's games they GMed. Only counts
        games whose trophies were actually awarded — see
        ``get_player_leaderboard_for_event``.

        Args:
            event_id: Special event ID to scope the leaderboard to.
            limit: Maximum number of entries to return. Defaults to 10.

        Returns:
            List of (User, game_count) tuples ordered by game_count descending.
        """
        return (
            self.session.query(User, func.count(Game.id).label("total"))
            .join(Game, Game.gm_id == User.id)
            .filter(
                User.id != FORMER_MEMBER_ID,
                Game.special_event_id == event_id,
                Game.trophies_awarded.is_(True),
            )
            .group_by(User.id)
            .order_by(func.count(Game.id).desc())
            .limit(limit)
            .all()
        )

    def get_for_update(self, game_id: int) -> Optional[Game]:
        """Get game with pessimistic lock for updates.

        Uses SELECT FOR UPDATE to prevent race conditions during registration. What
        was already loaded of the game is read again: it may have changed before the lock.

        Args:
            game_id: Game ID to lock.

        Returns:
            Game instance with exclusive lock, or None if not found.
        """
        game = (
            self.session.query(Game)
            .filter_by(id=game_id)
            .populate_existing()
            .with_for_update()
            .first()
        )
        if game is not None:
            self.session.expire(game, ["players", "sessions"])
        return game

    def delete_by_id(self, game_id: int) -> None:
        """Delete game by ID.

        Args:
            game_id: Game ID to delete.
        """
        self.session.query(Game).filter_by(id=game_id).delete()
        self.session.flush()

    def _build_status_conditions(self, status: list, user_payload: Optional[dict]) -> list:
        """Build filter conditions for the status field, respecting user permissions.

        A draft is only ever listed to its GM, admins included: the others'
        drafts are on the admin's games list, not in a search.

        Args:
            status: List of requested statuses.
            user_payload: Optional auth payload (``user_id``) used to gate draft visibility.

        Returns:
            List of SQLAlchemy filter expressions.
        """
        conditions = []
        for s in status:
            if s != "draft":
                conditions.append(Game.status == s)
            elif user_payload:
                conditions.append(
                    and_(
                        Game.status == "draft",
                        Game.gm_id == user_payload.get("user_id"),
                    )
                )
        return conditions

    @staticmethod
    def _apply_filters(query, filters: dict):
        """Apply :meth:`search`'s filters but the status.

        Args:
            query: Query over games.
            filters: See :meth:`search`.

        Returns:
            The filtered query.
        """
        game_type = filters.get("game_type", ["oneshot", "campaign"])
        if game_type:
            query = query.filter(Game.type.in_(game_type))
        restriction = filters.get("restriction", ["all", "16+", "18+"])
        if restriction:
            query = query.filter(Game.restriction.in_(restriction))
        if filters.get("name"):
            query = query.filter(Game.name.icontains(filters["name"], autoescape=True))
        for column in ("system_id", "vtt_id", "gm_id"):
            if filters.get(column):
                query = query.filter(getattr(Game, column) == filters[column])
        if filters.get("special_event_ids"):
            query = query.filter(Game.special_event_id.in_(filters["special_event_ids"]))
        if filters.get("player_id"):
            query = query.join(Game.players).filter(User.id == filters["player_id"])
        if filters.get("mine"):
            query = query.filter(GameRepository._mine_condition(filters["mine"]))
        if filters.get("gm_name"):
            gm = aliased(User)
            query = query.join(gm, Game.gm).filter(
                gm.name.icontains(filters["gm_name"], autoescape=True)
            )
        if filters.get("frequency"):
            query = query.filter(Game.frequency.in_(filters["frequency"]))
        if filters.get("fit"):
            query = GameRepository._apply_fit(query, filters["fit"])
        if filters.get("has_seats"):
            taken = (
                select(func.count())
                .select_from(players_table)
                .where(players_table.c.game_id == Game.id)
                .scalar_subquery()
            )
            query = query.filter(or_(Game.party_selection.is_(True), Game.party_size > taken))
        return GameRepository._apply_schedule(query, filters)

    @staticmethod
    def _apply_fit(query, fit: dict):
        """Keep the games that fit a member's preferences.

        Args:
            query: Query over games.
            fit: ``user_id``, then any of ``system_ids``, ``vtt_ids``,
                ``ambiences`` (the game has one of them) and ``availability``
                (see :meth:`_fits_availability`).

        Returns:
            The filtered query.
        """
        if fit.get("system_ids"):
            query = query.filter(Game.system_id.in_(fit["system_ids"]))
        if fit.get("vtt_ids"):
            query = query.filter(Game.vtt_id.in_(fit["vtt_ids"]))
        if fit.get("ambiences"):
            wanted = cast(fit["ambiences"], ARRAY(Game.ambience.type.item_type))
            query = query.filter(Game.ambience.overlap(wanted))
        if "availability" in fit:
            query = query.filter(
                GameRepository._fits_availability(fit["user_id"], fit["availability"])
            )
        return query

    @staticmethod
    def _in_window(session, window: dict):
        """Whether a session runs within a window of the member's availability.

        It starts on the window's weekday from its start time and ends by its
        end, both read in Europe/Paris. A window ending at or before its start
        runs past midnight (00:00: midnight itself): a session starting after
        midnight, before its end, fits it too.

        Args:
            session: An alias of ``GameSession``.
            window: ``{"weekday", "start", "end"}``, times as ``HH:MM``.

        Returns:
            A SQLAlchemy condition over the session.
        """
        start = time.fromisoformat(window["start"])
        local_start = func.timezone(APP_TIMEZONE.key, session.start)
        local_end = func.timezone(APP_TIMEZONE.key, session.end)
        weekday = cast(func.extract("isodow", local_start), Integer)
        starts_at = cast(local_start, Time)
        day = func.date_trunc("day", local_start)

        def ends_by(offset: timedelta):
            return local_end <= day + literal(offset, Interval())

        end = time.fromisoformat(window["end"])
        until = timedelta(hours=end.hour, minutes=end.minute)
        if end > start:
            return and_(weekday == window["weekday"], starts_at >= start, ends_by(until))
        next_day = window["weekday"] % 7 + 1
        return or_(
            and_(
                weekday == window["weekday"],
                starts_at >= start,
                ends_by(until + timedelta(days=1)),
            ),
            and_(weekday == next_day, starts_at < end, ends_by(until)),
        )

    @staticmethod
    def _fits_availability(user_id: str, availability: list[dict]):
        """Games none of whose sessions to come is out of the member's windows or clashes.

        A session clashes when it overlaps a session of another game the member
        runs or plays in. Without windows, only the clashes count. Sessions already
        over are ignored: a campaign under way fits on its next sessions.

        Args:
            user_id: The member's Discord ID.
            availability: ``[{"weekday", "start", "end"}]`` (see :meth:`_in_window`).

        Returns:
            A SQLAlchemy condition over games.
        """
        session = aliased(GameSession)
        reasons = [GameRepository._clashes(session, user_id)]
        if availability:
            fits = or_(*(GameRepository._in_window(session, window) for window in availability))
            reasons.append(~fits)
        return ~exists().where(session.game_id == Game.id, session.end > now_utc(), or_(*reasons))

    @staticmethod
    def _clashes(session, user_id: str):
        """Whether a session overlaps one of another game the user runs or plays in."""
        mine = aliased(GameSession)
        game = aliased(Game)  # not the listed game: no correlation with the outer query
        my_games = select(game.id).where(
            or_(
                game.gm_id == user_id,
                game.id.in_(
                    select(players_table.c.game_id).where(players_table.c.player_id == user_id)
                ),
            )
        )
        return exists().where(
            mine.game_id.in_(my_games),
            mine.game_id != session.game_id,
            mine.start < session.end,
            mine.end > session.start,
        )

    @staticmethod
    def _mine_condition(mine: dict):
        """The games a user takes part in, in some roles (either one: ``OR``).

        Args:
            mine: ``user_id`` and ``roles``, a list of ``"gm"`` and/or ``"player"``.

        Returns:
            A SQLAlchemy condition over games.
        """
        user_id = mine["user_id"]
        conditions = []
        if "gm" in mine["roles"]:
            conditions.append(Game.gm_id == user_id)
        if "player" in mine["roles"]:
            conditions.append(Game.players.any(User.id == user_id))
        return or_(*conditions) if conditions else false()

    @staticmethod
    def _apply_schedule(query, filters: dict):
        """Filter on the game's date, read in the club's time zone (Europe/Paris).

        Args:
            query: Query over games.
            filters: ``after`` / ``before`` (dates, both days included),
                ``from_time`` / ``to_time`` (times of day, included) and
                ``weekdays`` (ISO days, 1 = Monday).

        Returns:
            The filtered query.
        """
        if filters.get("after"):
            start = datetime.combine(filters["after"], time.min, tzinfo=APP_TIMEZONE)
            query = query.filter(Game.date >= start)
        if filters.get("before"):
            end = datetime.combine(
                filters["before"] + timedelta(days=1), time.min, tzinfo=APP_TIMEZONE
            )
            query = query.filter(Game.date < end)
        local = func.timezone(APP_TIMEZONE.key, Game.date)
        if filters.get("from_time"):
            query = query.filter(cast(local, Time) >= filters["from_time"])
        if filters.get("to_time"):
            query = query.filter(cast(local, Time) <= filters["to_time"])
        if filters.get("weekdays"):
            query = query.filter(func.extract("isodow", local).in_(filters["weekdays"]))
        return query

    def search(
        self,
        filters: dict,
        page: int = 1,
        per_page: int = 20,
        user_payload: Optional[dict] = None,
    ) -> Pagination[Game]:
        """Search games with complex filters and pagination.

        The single query-building implementation for game search: status
        visibility, filtering, and ordering all live here so views and the API
        can't drift apart (both go through this method — see
        ``core.utils.game_filters`` for the checkbox-args-to-filters
        translation views use).

        Args:
            filters: Dict containing:
                - status: List of statuses (open, closed, archived, draft)
                - game_type: List of types (oneshot, campaign)
                - restriction: List of restrictions (all, 16+, 18+)
                - name: Optional name search string
                - system_id: Optional system ID
                - vtt_id: Optional VTT ID
                - gm_id: Optional GM ID
                - player_id: Optional player ID
                - mine: Optional ``{"user_id", "roles"}``: the games the user runs
                  (``"gm"``) or plays in (``"player"``), either role
                - special_event_ids: Optional list of special event IDs (any of them)
                - gm_name: Optional text the GM's name contains
                - frequency: Optional list of frequencies (weekly, bi-weekly, ...)
                - after / before: Optional dates (Europe/Paris days, included)
                - from_time / to_time: Optional times of day (Europe/Paris)
                - weekdays: Optional list of ISO weekdays (1 = Monday)
                - fit: Optional games fitting a member's preferences (see
                  :meth:`_apply_fit`; ``PlayerPreferenceService.fit_filter``)
                - has_seats: Optional, only the games with a seat left (a
                  game picking its players takes applications past its size)
            page: Page number (1-indexed).
            per_page: Items per page.
            user_payload: Optional user auth payload for permission filtering.

        Returns:
            Pagination of matching games, with what a game card reads loaded.
        """
        now = now_utc()
        query = self.session.query(Game).options(*_card_options())

        # Status filter with permission check. Every requested status the
        # caller isn't allowed to see (e.g. an anonymous visitor requesting
        # "draft") is simply dropped by _build_status_conditions rather than
        # raising, so an empty result here means "nothing requested is
        # visible" and must still filter to zero rows — never skip the
        # filter entirely, or an unauthorized request returns every game
        # regardless of status.
        status = filters.get("status", ["open"])
        if status:
            status_conditions = self._build_status_conditions(status, user_payload)
            query = query.filter(or_(*status_conditions) if status_conditions else false())

        query = self._apply_filters(query, filters)

        # Sorting - same logic as original helpers.py
        status_order = case(
            (Game.status == "draft", 0),
            (Game.status == "open", 1),
            (Game.status == "closed", 2),
            (Game.status == "archived", 3),
        )
        is_future = case((Game.date >= now, 0), else_=1)
        time_distance = func.abs(func.extract("epoch", Game.date - now))

        query = query.order_by(status_order, is_future, time_distance)

        return paginate_query(query, page, per_page)

    def find_pause_ended_slugs(self, today: date) -> list[str]:
        """Find the paused games whose return day has come.

        Args:
            today: The current day in Paris, inclusive.

        Returns:
            Their slugs, the earliest return day first.
        """
        rows = (
            self.session.query(Game.slug)
            .filter(Game.paused_at.isnot(None), Game.paused_until <= today)
            .order_by(Game.paused_until, Game.id)
            .all()
        )
        return [slug for (slug,) in rows]

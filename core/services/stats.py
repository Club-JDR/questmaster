"""Dashboard and club statistics aggregation.

Computes the data behind the dashboard's "Mon agenda" / "Mes statistiques"
panels and the club-wide ``/stats/`` page (also ``GET /api/v1/stats/``), for a
statistics period (see ``core.utils.stats_period``). All public results are
plain, JSON-serialisable dicts (no ORM instances) so they can be safely memoised
in the Redis cache — keyed by user and period, or by period for the club.
"""

from __future__ import annotations

import logging
from collections import Counter
from datetime import datetime

from dateutil.relativedelta import relativedelta

from config.constants import (
    DASHBOARD_AGENDA_PAST,
    DASHBOARD_STATS_CACHE_TIMEOUT,
    DASHBOARD_TOP_SYSTEMS,
    DEFAULT_AVATAR,
    FORMER_MEMBER_ID,
    GAME_TYPE_CAMPAIGN,
    GAME_TYPE_ONESHOT,
    GAME_TYPES,
    PROFILE_NETWORK_LINKS,
    RESTRICTION_LABELS,
    STATS_CLUB_CACHE_TIMEOUT,
    STATS_PERIOD_DEFAULT,
    STATS_PERIODS,
    STATS_TOP_GLOBAL,
)
from core.extensions import cache, db
from core.models import Game, User
from core.repositories.game import GameRepository
from core.repositories.system import SystemRepository
from core.repositories.trophy import TrophyRepository
from core.repositories.user import UserRepository
from core.repositories.vtt import VttRepository
from core.utils.dates import strftime_fr
from core.utils.stats_period import StatsPeriod, resolve_period, validate_period
from core.utils.timezone import now_utc, to_local

logger = logging.getLogger(__name__)

#: Bumped when the shape of a member's memoised stats changes (v2: network ids and
#: links, ``since``; v3: the network's shared games), so entries cached by the
#: previous code are never served.
STATS_CACHE_SHAPE = 3


def _shaped(name: str) -> str:
    """The memoised function's cache name, with the shape of what it returns."""
    return f"{name}.v{STATS_CACHE_SHAPE}"


def _last_date(game: Game) -> datetime:
    """When a game was last played or is next played: its latest session, else its date."""
    return max((s.start for s in game.sessions), default=game.date)


def _last_played(game: Game) -> float:
    """Sort key for :func:`_last_date` (a timestamp, so naive and aware dates compare)."""
    return _last_date(game).timestamp()


ROLE_GM = "MJ"
ROLE_PLAYER = "Joueur·euse"
ROLE_VIEWER = "Spectateur"


class _ScopedGame:
    """A game seen through a statistics period: same attributes, in-window sessions only."""

    __slots__ = ("_game", "sessions")

    def __init__(self, game, sessions):
        self._game = game
        self.sessions = sessions

    def __getattr__(self, name):
        return getattr(self._game, name)


def _scope(games, period: StatsPeriod) -> list:
    """Restrict games to a period: in-window sessions, games without any dropped.

    For the unbounded ``all`` period the games are returned unchanged (games
    with no session at all keep counting, as before periods existed).

    Args:
        games: Games with their sessions loaded.
        period: Resolved statistics period.

    Returns:
        The games (or ``_ScopedGame`` views of them) that belong to the period.
    """
    if not period.bounded:
        return list(games)
    scoped = []
    for game in games:
        sessions = [s for s in game.sessions if period.contains(s.start)]
        if sessions:
            scoped.append(_ScopedGame(game, sessions))
    return scoped


def _period_info(period: StatsPeriod) -> dict:
    """Serialisable description of a period, carried in every stats result."""
    return {
        "key": period.key,
        "description": period.description,
        "bucket": period.bucket,
        "start": period.start.isoformat() if period.bounded else None,
        "end": period.end.isoformat() if period.bounded else None,
    }


class StatsService:
    """Aggregate a user's agenda and play statistics, and the club-wide statistics."""

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}>"

    def __init__(self, repository: GameRepository | None = None):
        self.repo = repository or GameRepository()

    def get_dashboard_stats(
        self, user_id: str, agenda_limit: int, period: str = STATS_PERIOD_DEFAULT
    ) -> dict:
        """Return the agenda and the stats of a period for a user.

        The heavy aggregation is memoised per user and period (independent of
        ``agenda_limit``); only the cheap final slice of the upcoming agenda is
        applied per call. Badges and the "Réseau" figures are always all-time.

        Args:
            user_id: Discord user ID.
            agenda_limit: Maximum number of upcoming sessions to list.
            period: Statistics period key (one of ``STATS_PERIODS``).

        Returns:
            Dict with ``agenda`` (``past`` / ``upcoming`` row lists) and ``stats``
            (period info, headline numbers, ratios, rhythm, top systems and
            network), all as plain serialisable values.

        Raises:
            ValidationError: If ``period`` is not a known period.
        """
        data = self._compute_data(user_id, validate_period(period))
        agenda = data["agenda"]
        return {
            "agenda": {"past": agenda["past"], "upcoming": agenda["upcoming"][:agenda_limit]},
            "stats": data["stats"],
        }

    def get_member_stats(self, user_id: str, period: str = STATS_PERIOD_DEFAULT) -> dict:
        """Return a member's statistics for a period, for their profile (no agenda).

        Shares the dashboard's memoised aggregation: another member's agenda is
        never served, only the statistics.

        Args:
            user_id: Discord user ID.
            period: Statistics period key (one of ``STATS_PERIODS``).

        Returns:
            The dashboard's ``stats`` dict (see :meth:`get_dashboard_stats`).

        Raises:
            ValidationError: If ``period`` is not a known period.
        """
        return self._compute_data(user_id, validate_period(period))["stats"]

    def get_club_stats(
        self,
        period: str = STATS_PERIOD_DEFAULT,
        *,
        year: int | None = None,
        month: int | None = None,
    ) -> dict:
        """Return the club-wide statistics of a period (``/stats/`` and the API).

        Aggregates, over the non-draft games with a session in the period:
        catalogue sizes (games/sessions for the period; members, systems, VTTs
        and awarded badges are always totals), play hours, the type and role
        repartition, the top systems and VTTs, the activity rhythm, the
        age-restriction split, and the breakdown formerly shown per month
        (sessions per type, games per system, GM ranking).

        Args:
            period: Statistics period key (one of ``STATS_PERIODS``).
            year: With ``month`` and ``period="month"``: that calendar month
                instead of the current one (the API's legacy parameters).
            month: See ``year``.

        Returns:
            Dict with ``period``, ``catalogue``, ``play``, ``type``, ``role``,
            ``top_systems``, ``top_vtts``, ``rythme``, ``restriction`` and
            ``breakdown`` entries, all plain serialisable values.

        Raises:
            ValidationError: If the period, year or month is invalid.
        """
        period = validate_period(period)
        if year is not None or month is not None:
            resolve_period(period, year=year, month=month)  # validate before caching
        return self._compute_club(period, year, month)

    def get_club_network(self) -> dict:
        """Return who played with whom across the club, for the relationship graph.

        A node per current member who shared a non-draft game with another one
        (former members and members with no table-mate left out), a link per pair,
        all-time. Memoised with the club statistics and dropped with them.

        Returns:
            Dict with ``members`` (``id``, ``name``, ``games`` taken part in, by
            name) and ``links``: ``[a, b, a_ran, b_ran, mates, campaign]`` rows,
            ``a`` and ``b`` indexes in ``members``, then the games ``a`` ran with
            ``b`` as a player, the games ``b`` ran with ``a``, the games both
            played in, and 1 when one of them was a campaign (else 0).
        """
        return self._compute_network()

    def invalidate(self, user_id: str) -> None:
        """Drop the cached dashboard data for a single user.

        Call after a change that affects the user's sessions, games, registrations
        or trophies so their next dashboard load recomputes fresh data.

        Args:
            user_id: Discord user ID whose cached stats should be invalidated.
        """
        # Invalidation runs after a successful write; never let a cache backend
        # hiccup bubble up and fail the user's action (the entry expires via TTL).
        # delete_memoized matches exact arguments, hence one delete per period.
        try:
            for period in STATS_PERIODS:
                cache.delete_memoized(self._compute_data, user_id, period)
        except Exception as exc:  # noqa: BLE001 - best-effort cache invalidation
            logger.warning("Failed to invalidate dashboard stats for %s: %s", user_id, exc)

    @classmethod
    def invalidate_club(cls) -> None:
        """Drop the cached club statistics (every period at once) and network.

        Called by the same write paths that invalidate a user's dashboard
        stats (sessions, registrations, game lifecycle), and by
        ``flask clear-cache club-stats``.
        """
        try:
            cache.delete_memoized(cls._compute_club)
            cache.delete_memoized(cls._compute_network)
        except Exception as exc:  # noqa: BLE001 - best-effort cache invalidation
            logger.warning("Failed to invalidate club stats: %s", exc)

    def invalidate_for_game(self, game: Game) -> None:
        """Invalidate the cached stats of everyone involved in a game (GM + players).

        Args:
            game: Game whose GM and registered players should be invalidated.
        """
        self.invalidate(game.gm_id)
        for player in game.players:
            self.invalidate(player.id)

    @classmethod
    def invalidate_all(cls) -> None:
        """Drop the cached dashboard data for every user at once.

        Bulk counterpart to :meth:`invalidate`/:meth:`invalidate_for_game`,
        which target a single user's entry after a normal write. This exists
        for out-of-band fixes — e.g. ``flask clear-cache stats`` — where the
        affected users aren't known individually.
        """
        cache.delete_memoized(cls._compute_data)

    @cache.memoize(timeout=DASHBOARD_STATS_CACHE_TIMEOUT, make_name=_shaped)
    def _compute_data(self, user_id: str, period: str) -> dict:
        now = now_utc()
        gm_games = self.repo.find_by_gm_with_relations(user_id)
        # A game the user GMs must count once, under the GM role only. Drop any
        # game already in the GM list so a user registered as a player in their
        # own game isn't double-counted across every headline stat.
        gm_ids = {g.id for g in gm_games}
        player_games = [
            g for g in self.repo.find_by_player_with_relations(user_id) if g.id not in gm_ids
        ]
        # Same precedence rule again: the GM/player roles are participation,
        # following-as-viewer is a lesser, purely informational signal. A
        # viewer follow on a game the user already GMs or plays in (e.g. from
        # before they registered) never shows a redundant "Spectateur" row.
        tracked_ids = gm_ids | {g.id for g in player_games}
        viewer_games = [
            g for g in self.repo.find_by_viewer_with_relations(user_id) if g.id not in tracked_ids
        ]

        return {
            "agenda": self._build_agenda(gm_games, player_games, viewer_games, now),
            "stats": self._build_stats(
                user_id, gm_games, player_games, now, resolve_period(period, now)
            ),
        }

    @cache.memoize(timeout=STATS_CLUB_CACHE_TIMEOUT)
    def _compute_club(self, period: str, year: int | None, month: int | None) -> dict:
        now = now_utc()
        resolved = resolve_period(period, now, year=year, month=month)
        games = _scope(self.repo.find_all_with_relations(), resolved)
        tagged = [(g, None) for g in games]
        return {
            "period": _period_info(resolved),
            "catalogue": self._catalogue(games),
            "play": self._global_play_hours(games, now),
            "type": self._type_ratios(tagged),
            "role": self._global_role_ratios(games),
            "top_systems": self._global_top(games, lambda g: g.system.name if g.system else None),
            "top_vtts": self._global_top(games, lambda g: g.vtt.name if g.vtt else None),
            "rythme": self._rythme(tagged, resolved, now),
            "restriction": self._restriction_split(games),
            # Listing every game only makes sense over a month (the old monthly view).
            "breakdown": self._breakdown(games, with_games=resolved.bucket == "day"),
        }

    @cache.memoize(timeout=STATS_CLUB_CACHE_TIMEOUT)
    def _compute_network(self) -> dict:
        pairs = self.repo.network_pairs()
        linked = {uid for row in pairs for uid in row[:2]}
        members = [
            {"id": uid, "name": name, "games": games}
            for uid, name, games in self.repo.network_members()
            if uid in linked
        ]
        index = {member["id"]: i for i, member in enumerate(members)}
        links = []
        for a, b, a_ran, b_ran, mates, campaign in pairs:
            i, j = index[a], index[b]
            if i > j:  # the pairs come ordered by id, the links by member index
                i, j, a_ran, b_ran = j, i, b_ran, a_ran
            links.append([i, j, a_ran, b_ran, mates, int(campaign)])
        return {"members": members, "links": sorted(links)}

    # ------------------------------------------------------------------ agenda

    def _build_agenda(self, gm_games, player_games, viewer_games, now) -> dict:
        """Build the chronological agenda (recent past + all upcoming sessions).

        The upcoming list is returned in full; the caller slices it to the
        configured display limit so the cache stays limit-independent.
        """
        rows = []
        for game, role in self._iter_with_role(gm_games, player_games, viewer_games):
            for session in game.sessions:
                rows.append((session.start, self._session_row(session, game, role)))

        past = sorted((r for r in rows if r[0] < now), key=lambda r: r[0])
        upcoming = sorted((r for r in rows if r[0] >= now), key=lambda r: r[0])

        return {
            "past": [r[1] for r in past[-DASHBOARD_AGENDA_PAST:]],
            "upcoming": [r[1] for r in upcoming],
        }

    @staticmethod
    def _session_row(session, game, role) -> dict:
        """Serialise a single agenda row."""
        vtt = game.vtt.name if game.vtt else None
        meta = f"{game.system.name} · {vtt}" if vtt else game.system.name
        start = to_local(session.start)
        return {
            "dow": strftime_fr(start, "%a"),
            "day": start.strftime("%d"),
            "month": strftime_fr(start, "%b"),
            "time": start.strftime("%Hh%M"),
            "name": game.name,
            "slug": game.slug,
            "meta": meta,
            "role": role,
            "type": game.type,
        }

    # ------------------------------------------------------------------- stats

    def _build_stats(self, user_id, all_gm_games, all_player_games, now, period) -> dict:
        """Compute the statistics panel for a period (badges and network: all-time)."""
        gm_games = _scope(all_gm_games, period)
        player_games = _scope(all_player_games, period)
        gm_sessions = self._all_sessions(gm_games)
        player_sessions = self._all_sessions(player_games)
        all_games = [(g, ROLE_GM) for g in gm_games] + [(g, ROLE_PLAYER) for g in player_games]

        gm_hours = self._played_hours(gm_sessions, now)
        player_hours = self._played_hours(player_sessions, now)

        return {
            "period": _period_info(period),
            "play_hours_total": round(gm_hours + player_hours),
            "play_hours_gm": round(gm_hours),
            "play_hours_player": round(player_hours),
            "badges": self._badge_count(user_id),
            "games_count": len(gm_games) + len(player_games),
            "sessions_count": len(gm_sessions) + len(player_sessions),
            "role": {
                "sessions": self._pct(len(gm_sessions), len(player_sessions)),
                "parties": self._pct(len(gm_games), len(player_games)),
            },
            "type": self._type_ratios(all_games),
            "rythme": self._rythme(all_games, period, now),
            "top_systems": {
                "player": self._top_systems(player_games),
                "gm": self._top_systems(gm_games),
            },
            "network": self._network(user_id, all_gm_games, all_player_games),
            "since": self._first_session(all_gm_games + all_player_games),
        }

    @staticmethod
    def _first_session(games) -> str | None:
        """When the first session of any of these games started (ISO), or None."""
        starts = [s.start for g in games for s in g.sessions]
        return min(starts).isoformat() if starts else None

    @staticmethod
    def _iter_with_role(gm_games, player_games, viewer_games=()):
        for g in gm_games:
            yield g, ROLE_GM
        for g in player_games:
            yield g, ROLE_PLAYER
        for g in viewer_games:
            yield g, ROLE_VIEWER

    @staticmethod
    def _all_sessions(games) -> list:
        return [s for g in games for s in g.sessions]

    @staticmethod
    def _played_hours(sessions, now) -> float:
        """Sum the duration (hours) of sessions that have already ended."""
        total = 0.0
        for s in sessions:
            if s.end and s.end <= now:
                total += (s.end - s.start).total_seconds() / 3600
        return total

    @staticmethod
    def _pct(a_count: int, b_count: int) -> int:
        """Return ``a`` as a whole-percent share of ``a + b`` (0 when empty)."""
        total = a_count + b_count
        return round(a_count / total * 100) if total else 0

    def _type_ratios(self, all_games) -> dict:
        os_sessions = sum(len(g.sessions) for g, _ in all_games if g.type == "oneshot")
        camp_sessions = sum(len(g.sessions) for g, _ in all_games if g.type == "campaign")
        os_games = sum(1 for g, _ in all_games if g.type == "oneshot")
        camp_games = sum(1 for g, _ in all_games if g.type == "campaign")
        return {
            "sessions": self._pct(os_sessions, camp_sessions),
            "parties": self._pct(os_games, camp_games),
        }

    def _rythme(self, all_games, period: StatsPeriod, now) -> dict:
        """Sessions and distinct games per time bucket of the period.

        Buckets follow the period's granularity: each day of the month for
        ``month``, each of the 3 or 12 months for ``quarter`` and ``year``, each year (from the
        first session's to the current or last one's) for ``all``. Bucketed by
        Europe/Paris calendar date, not the UTC date a session's (aware) start
        happens to fall on — a session just after midnight Paris time can be the
        previous UTC calendar day, which would otherwise misfile it.

        Args:
            all_games: ``(game, role)`` pairs, sessions already scoped to the period.
            period: Resolved statistics period.
            now: Current time (upper bound of the yearly buckets).

        Returns:
            ``labels``, the per-bucket totals ``sessions`` and ``parties``, and
            ``by_type``: the same two series split per game type
            (``{"sessions": {"oneshot": [...], "campaign": [...]}, ...}``),
            drawn as stacked bars matching the "Type" donut.
        """
        buckets, labels, key_of = self._rythme_buckets(all_games, period, now)
        index = {b: i for i, b in enumerate(buckets)}
        size = len(buckets)
        sessions = {t: [0] * size for t in GAME_TYPES}
        games = {t: [set() for _ in range(size)] for t in GAME_TYPES}

        for game, _ in all_games:
            for s in game.sessions:
                i = index.get(key_of(to_local(s.start)))
                if i is not None:
                    sessions[game.type][i] += 1
                    games[game.type][i].add(game.id)

        parties = {t: [len(bucket) for bucket in games[t]] for t in GAME_TYPES}
        return {
            "labels": labels,
            "sessions": [sum(bucket) for bucket in zip(*sessions.values(), strict=True)],
            "parties": [sum(bucket) for bucket in zip(*parties.values(), strict=True)],
            "by_type": {"sessions": sessions, "parties": parties},
        }

    @staticmethod
    def _rythme_buckets(all_games, period: StatsPeriod, now):
        """Ordered bucket keys, their labels and the local-datetime → key function."""
        if period.bucket == "day":
            days = (period.end - period.start).days
            dates = [period.start + relativedelta(days=i) for i in range(days)]
            keys = [(d.year, d.month, d.day) for d in dates]
            return keys, [str(d.day) for d in dates], lambda t: (t.year, t.month, t.day)
        if period.bucket == "month":
            span = relativedelta(period.end, period.start)
            count = span.years * 12 + span.months
            months = [period.start + relativedelta(months=i) for i in range(count)]
            keys = [(d.year, d.month) for d in months]
            labels = [f"{m:02d}/{y % 100:02d}" for y, m in keys]
            return keys, labels, lambda t: (t.year, t.month)
        years = [to_local(s.start).year for g, _ in all_games for s in g.sessions]
        current = to_local(now).year
        first, last = min(years, default=current), max([*years, current])
        keys = list(range(first, last + 1))
        return keys, [str(y) for y in keys], lambda t: t.year

    @staticmethod
    def _top_systems(games) -> dict:
        """Top systems for a set of games, by sessions and by game count."""
        by_sessions: Counter = Counter()
        by_games: Counter = Counter()
        for g in games:
            name = g.system.name
            by_sessions[name] += len(g.sessions)
            by_games[name] += 1
        return {
            "sessions": [
                {"name": n, "n": c} for n, c in by_sessions.most_common(DASHBOARD_TOP_SYSTEMS)
            ],
            "parties": [
                {"name": n, "n": c} for n, c in by_games.most_common(DASHBOARD_TOP_SYSTEMS)
            ],
        }

    # ------------------------------------------------------------ global stats

    @staticmethod
    def _catalogue(games) -> dict:
        """Headline catalogue sizes across the whole platform."""
        return {
            "systems": SystemRepository().count(),
            "vtts": VttRepository().count(),
            "trophies": TrophyRepository().count_awarded(),
            "users": UserRepository().count(),
            "games": len(games),
            "sessions": sum(len(g.sessions) for g in games),
        }

    @staticmethod
    def _global_play_hours(games, now) -> dict:
        """Total elapsed game time across the platform (ended sessions only).

        Sums the real duration of every session that has already happened — the
        actual hours of play that took place at the tables. Counted once per
        session (not per participant), so the figure is wall-clock game time.

        Args:
            games: Games to aggregate (sessions eager-loaded).
            now: Current time; only sessions that have already ended count.

        Returns:
            Dict with the rounded total ``hours`` and the number of ended
            ``sessions`` that contributed to it.
        """
        hours = 0.0
        sessions = 0
        for g in games:
            for s in g.sessions:
                if s.end and s.end <= now:
                    hours += (s.end - s.start).total_seconds() / 3600
                    sessions += 1
        return {"hours": round(hours), "sessions": sessions}

    def _global_role_ratios(self, games) -> dict:
        """GM vs player engagement share across the platform.

        Each game has one GM and several player registrations; the share counts
        engagements (not distinct people): GM slots vs player slots, by sessions
        and by games.
        """
        gm_games = len(games)
        player_games = sum(len(g.players) for g in games)
        gm_sessions = sum(len(g.sessions) for g in games)
        player_sessions = sum(len(g.sessions) * len(g.players) for g in games)
        return {
            "sessions": self._pct(gm_sessions, player_sessions),
            "parties": self._pct(gm_games, player_games),
        }

    def _global_top(self, games, key) -> dict:
        """Top ``STATS_TOP_GLOBAL`` entries by game count, split by game type.

        The ranking is independent of the sessions/annonces toggle (it always
        ranks by number of games); the breakdown lets the UI switch between all
        games, one-shots only and campaigns only.

        Args:
            games: Games to rank.
            key: Callable mapping a game to its grouping name (``None`` skips it).

        Returns:
            Dict with ``all``, ``oneshot`` and ``campaign`` ranked-list values,
            each a list of ``{"name", "n"}`` dicts.
        """
        return {
            "all": self._top_ranked(games, key),
            "oneshot": self._top_ranked([g for g in games if g.type == GAME_TYPE_ONESHOT], key),
            "campaign": self._top_ranked([g for g in games if g.type == GAME_TYPE_CAMPAIGN], key),
        }

    @staticmethod
    def _top_ranked(games, key) -> list[dict]:
        """Return the top ``STATS_TOP_GLOBAL`` groups by game count.

        Args:
            games: Games to rank.
            key: Callable mapping a game to its grouping name (``None`` skips it).

        Returns:
            Ranked list of ``{"name", "n"}`` dicts (most games first).
        """
        by_games: Counter = Counter()
        for g in games:
            name = key(g)
            if name:
                by_games[name] += 1
        return [{"name": n, "n": c} for n, c in by_games.most_common(STATS_TOP_GLOBAL)]

    @staticmethod
    def _restriction_split(games) -> dict:
        """Age-restriction repartition (Tout public / 16+ / 18+) over all games."""
        counter = Counter(g.restriction for g in games)
        total = len(games)
        rows = [
            {
                "value": value,
                "label": label,
                "n": counter.get(value, 0),
                "pct": round(counter.get(value, 0) / total * 100) if total else 0,
            }
            for value, label in RESTRICTION_LABELS.items()
        ]
        return {"rows": rows, "total": total}

    @staticmethod
    def _breakdown(games, *, with_games: bool) -> dict:
        """Sessions per game type, games per system and the GM ranking.

        The figures of the former "Détail mensuel" tab, for any period.

        Args:
            games: Games scoped to the period.
            with_games: Also list every game per system (month periods only;
                over a year or all-time the lists would run to thousands of rows).

        Returns:
            Dict with ``counts`` (``oneshot``/``campaign``/``total`` sessions),
            ``oneshot_games``/``campaign_games`` (``{system: {slug: {name, gm,
            count}}}``, or None without ``with_games``) and ``gm_leaderboard``
            (``[{"name", "count"}]`` by sessions run, most first).
        """
        counts = {GAME_TYPE_ONESHOT: 0, GAME_TYPE_CAMPAIGN: 0}
        by_type: dict[str, dict] = {GAME_TYPE_ONESHOT: {}, GAME_TYPE_CAMPAIGN: {}}
        gm_sessions: Counter = Counter()  # by id: two GMs may share a name
        gm_names: dict[str, str] = {}
        for g in games:
            n = len(g.sessions)
            counts[g.type] = counts.get(g.type, 0) + n
            if g.gm and n and g.gm_id != FORMER_MEMBER_ID:
                gm_sessions[g.gm_id] += n
                gm_names[g.gm_id] = g.gm.name
            if with_games and n:
                system = g.system.name if g.system else "—"
                by_type.setdefault(g.type, {}).setdefault(system, {})[g.slug] = {
                    "name": g.name,
                    "gm": g.gm.name if g.gm else "—",
                    "count": n,
                }
        return {
            "counts": {
                "oneshot": counts[GAME_TYPE_ONESHOT],
                "campaign": counts[GAME_TYPE_CAMPAIGN],
                "total": sum(counts.values()),
            },
            "oneshot_games": by_type[GAME_TYPE_ONESHOT] if with_games else None,
            "campaign_games": by_type[GAME_TYPE_CAMPAIGN] if with_games else None,
            "gm_leaderboard": [
                {"name": gm_names[gm_id], "count": count}
                for gm_id, count in gm_sessions.most_common()
            ],
        }

    def _network(self, user_id, gm_games, player_games) -> dict:
        """Distinct GMs played with and distinct table-mates met, with the games shared.

        Each person lists the slugs of the games behind their count, latest first;
        ``games`` describes each of those games once, for the profile's detail of a count.
        """
        gm_shared: dict[str, list] = {}
        gm_meta = {}
        for g in player_games:
            if g.gm and g.gm_id != FORMER_MEMBER_ID:
                gm_shared.setdefault(g.gm.id, []).append(g)
                gm_meta[g.gm.id] = g.gm

        mate_shared: dict[str, list] = {}
        mate_meta = {}
        for g, _ in self._iter_with_role(gm_games, player_games):
            for p in g.players:
                if p.id != user_id:
                    mate_shared.setdefault(p.id, []).append(g)
                    mate_meta[p.id] = p

        shared = {g.id: g for games in (*gm_shared.values(), *mate_shared.values()) for g in games}
        return {
            "gm_count": len(gm_shared),
            "player_count": len(mate_shared),
            "gms": self._people(gm_shared, gm_meta),
            "players": self._people(mate_shared, mate_meta),
            "games": [
                self._shared_game(g)
                for g in sorted(shared.values(), key=_last_played, reverse=True)
            ],
            "links": self._links(user_id, gm_games, player_games),
        }

    @staticmethod
    def _shared_game(game) -> dict:
        """A game behind a network count: what the profile's detail of that count shows."""
        return {
            "slug": game.slug,
            "name": game.name,
            "type": game.type,
            "gm": {"id": game.gm.id, "name": game.gm.name} if game.gm else None,
            "date": _last_date(game).isoformat(),
        }

    @classmethod
    def _links(cls, user_id, gm_games, player_games) -> list[dict]:
        """The member's strongest ties, each by kind, for the profile's network graph.

        ``gm``: games this person ran with the member as a player; ``mine``: games
        the member ran with them as a player; ``mate``: games they both played in.
        Former members (the placeholder account, or a member who lost the player
        role) are left out, as in the club's network.
        """
        counts: dict[str, Counter] = {}
        meta = {}

        def tie(person, kind):
            if person is None or person.id in (user_id, FORMER_MEMBER_ID):
                return
            if person.not_player_as_of is not None:
                return
            counts.setdefault(person.id, Counter())[kind] += 1
            meta[person.id] = person

        for g in gm_games:
            for p in g.players:
                tie(p, "mine")
        for g in player_games:
            tie(g.gm, "gm")
            for p in g.players:
                tie(p, "mate")
        strongest = sorted(counts, key=lambda uid: (-sum(counts[uid].values()), meta[uid].name))
        return [
            {
                **cls._person(meta[uid]),
                "gm": counts[uid]["gm"],
                "mine": counts[uid]["mine"],
                "mate": counts[uid]["mate"],
            }
            for uid in strongest[:PROFILE_NETWORK_LINKS]
        ]

    @staticmethod
    def _person(user) -> dict:
        return {
            "id": user.id,
            "name": user.name,
            "avatar": getattr(user, "avatar", DEFAULT_AVATAR),
        }

    @staticmethod
    def _people(shared, meta) -> list[dict]:
        """The people met, most games shared first, each with those games' slugs."""
        ranked = sorted(shared, key=lambda uid: -len(shared[uid]))
        return [
            {
                "id": uid,
                "name": meta[uid].name,
                "avatar": getattr(meta[uid], "avatar", DEFAULT_AVATAR),
                "n": len(shared[uid]),
                "games": [g.slug for g in sorted(shared[uid], key=_last_played, reverse=True)],
            }
            for uid in ranked
        ]

    @staticmethod
    def _badge_count(user_id) -> int:
        user = db.session.get(User, user_id)
        if not user:
            return 0
        return sum(ut.quantity for ut in user.trophies)

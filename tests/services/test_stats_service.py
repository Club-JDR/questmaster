"""Tests for StatsService (per-user dashboard agenda + statistics)."""

from datetime import datetime, timezone
from unittest.mock import call, patch

import pytest

from config.constants import BADGE_CAMPAIGN_ID, BADGE_OS_ID, RESTRICTION_LABELS, STATS_PERIODS
from core.exceptions import ValidationError
from core.models import Game, GameViewer
from core.services.stats import ROLE_GM, ROLE_PLAYER, ROLE_VIEWER, StatsService
from tests.factories import (
    GameFactory,
    GameSessionFactory,
    SystemFactory,
    UserFactory,
    UserTrophyFactory,
    VttFactory,
)

PAST = (datetime(2026, 1, 10, 20, 0), datetime(2026, 1, 10, 23, 0))
FUTURE = (datetime(2030, 1, 10, 20, 0), datetime(2030, 1, 10, 23, 0))
# "Now" for period tests: January 2026, after the PAST sessions.
JAN_2026 = datetime(2026, 1, 20, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _fresh_club_cache(test_app):
    """Club stats are cached per period in the shared Redis: start each test clean."""
    StatsService.invalidate_club()
    yield
    StatsService.invalidate_club()


def _build_scenario(db_session, default_system):
    """User U is GM of a campaign and a player in a one-shot run by another GM."""
    user = UserFactory(db_session)
    other_gm = UserFactory(db_session)
    mate = UserFactory(db_session)

    gm_game = GameFactory(
        db_session, type="campaign", status="open", gm_id=user.id, system_id=default_system.id
    )
    gm_game.players.append(mate)
    GameSessionFactory(db_session, game_id=gm_game.id, start=PAST[0], end=PAST[1])
    GameSessionFactory(db_session, game_id=gm_game.id, start=FUTURE[0], end=FUTURE[1])

    player_game = GameFactory(
        db_session, type="oneshot", status="open", gm_id=other_gm.id, system_id=default_system.id
    )
    player_game.players.append(user)
    player_game.players.append(mate)
    GameSessionFactory(db_session, game_id=player_game.id, start=PAST[0], end=PAST[1])
    GameSessionFactory(db_session, game_id=player_game.id, start=FUTURE[0], end=FUTURE[1])
    GameSessionFactory(db_session, game_id=player_game.id, start=FUTURE[0], end=FUTURE[1])
    db_session.flush()

    return user, other_gm, mate


class TestStatsService:
    def test_counts(self, db_session, default_system):
        user, *_ = _build_scenario(db_session, default_system)
        stats = StatsService().get_dashboard_stats(user.id, 10)["stats"]

        assert stats["games_count"] == 2
        assert stats["sessions_count"] == 5  # 2 (GM) + 3 (player)

    def test_gm_also_player_of_own_game_is_not_double_counted(self, db_session, default_system):
        """A game the user GMs must count once (as GM), even if also registered as a player."""
        user, *_ = _build_scenario(db_session, default_system)
        # gm_game has 2 sessions; registering the GM as a player in their own
        # game must not inflate any headline stat.
        gm_game = GameFactory(
            db_session, type="oneshot", status="open", gm_id=user.id, system_id=default_system.id
        )
        gm_game.players.append(user)
        GameSessionFactory(db_session, game_id=gm_game.id, start=PAST[0], end=PAST[1])
        db_session.flush()

        stats = StatsService().get_dashboard_stats(user.id, 10)["stats"]
        # 2 GM games + 1 player game + the new GM game (counted once) == 3.
        assert stats["games_count"] == 3
        # 2 (campaign GM) + 3 (player OS) + 1 (new GM game) == 6, no double count.
        assert stats["sessions_count"] == 6
        # The user must not appear as one of the GMs they "played with".
        assert stats["network"]["gm_count"] == 1

    def test_draft_games_are_excluded(self, db_session, default_system):
        """Unpublished (draft) games must not contribute to a user's stats."""
        user, *_ = _build_scenario(db_session, default_system)
        draft = GameFactory(
            db_session, type="oneshot", status="draft", gm_id=user.id, system_id=default_system.id
        )
        GameSessionFactory(db_session, game_id=draft.id, start=PAST[0], end=PAST[1])
        db_session.flush()

        stats = StatsService().get_dashboard_stats(user.id, 10)["stats"]
        assert stats["games_count"] == 2  # unchanged: the draft is ignored
        assert stats["sessions_count"] == 5  # the draft's session is ignored

    def test_role_and_type_ratios(self, db_session, default_system):
        user, *_ = _build_scenario(db_session, default_system)
        stats = StatsService().get_dashboard_stats(user.id, 10)["stats"]

        # Role: GM sessions 2 vs player sessions 3 -> 40% MJ; games 1 vs 1 -> 50%.
        assert stats["role"]["sessions"] == 40
        assert stats["role"]["parties"] == 50
        # Type: OS sessions 3 vs campaign 2 -> 60% OS; games 1 vs 1 -> 50%.
        assert stats["type"]["sessions"] == 60
        assert stats["type"]["parties"] == 50

    def test_agenda_split_roles_and_order(self, db_session, default_system):
        user, *_ = _build_scenario(db_session, default_system)
        agenda = StatsService().get_dashboard_stats(user.id, 10)["agenda"]

        assert len(agenda["past"]) == 2  # one per game, capped by DASHBOARD_AGENDA_PAST(3)
        assert len(agenda["upcoming"]) == 3  # 1 (GM) + 2 (player)
        roles = {row["role"] for row in agenda["upcoming"]}
        assert roles == {ROLE_GM, ROLE_PLAYER}

    def test_agenda_limit_caps_upcoming(self, db_session, default_system):
        user, *_ = _build_scenario(db_session, default_system)
        agenda = StatsService().get_dashboard_stats(user.id, 1)["agenda"]
        assert len(agenda["upcoming"]) == 1

    def test_network(self, db_session, default_system):
        user, other_gm, mate = _build_scenario(db_session, default_system)
        network = StatsService().get_dashboard_stats(user.id, 10)["stats"]["network"]

        assert network["gm_count"] == 1  # only the other GM (of the game U plays in)
        assert network["player_count"] == 1  # only the table-mate (U excluded)
        assert network["players"][0]["name"] == mate.name

    def test_network_lists_the_games_behind_each_count(self, db_session, default_system):
        """Each count names its games, latest first, each described once with its GM."""
        user, other_gm, mate = _build_scenario(db_session, default_system)
        gm_game = db_session.query(Game).filter_by(gm_id=user.id).one()
        player_game = db_session.query(Game).filter_by(gm_id=other_gm.id).one()
        player_game.sessions[0].start = datetime(
            2031, 1, 1, 20, 0, tzinfo=timezone.utc
        )  # played after the GM's game
        db_session.flush()

        network = StatsService().get_dashboard_stats(user.id, 10)["stats"]["network"]

        assert network["gms"][0]["games"] == [player_game.slug]
        assert network["players"][0]["n"] == 2
        assert network["players"][0]["games"] == [player_game.slug, gm_game.slug]
        games = {g["slug"]: g for g in network["games"]}
        assert [g["slug"] for g in network["games"]] == [player_game.slug, gm_game.slug]
        assert games[player_game.slug]["gm"] == {"id": other_gm.id, "name": other_gm.name}
        assert games[gm_game.slug]["gm"]["id"] == user.id
        assert games[gm_game.slug]["type"] == "campaign"
        assert games[player_game.slug]["date"].startswith("2031-01-01")

    def test_network_links_leave_out_former_members(self, db_session, default_system):
        """As in the club's network: a member who lost the player role is no tie."""
        user, other_gm, mate = _build_scenario(db_session, default_system)
        mate.not_player_as_of = datetime(2026, 1, 1)
        db_session.flush()

        links = StatsService().get_dashboard_stats(user.id, 10)["stats"]["network"]["links"]

        assert [link["id"] for link in links] == [other_gm.id]

    def test_rythme_shape(self, db_session, default_system):
        user, *_ = _build_scenario(db_session, default_system)
        rythme = StatsService().get_dashboard_stats(user.id, 10, "year")["stats"]["rythme"]

        assert len(rythme["labels"]) == 12
        assert len(rythme["sessions"]) == 12
        assert len(rythme["parties"]) == 12

    def test_rythme_buckets_follow_the_period(self, db_session, default_system):
        """Days for a month, years (first session's to the last one's) for all-time."""
        user, *_ = _build_scenario(db_session, default_system)
        with patch("core.services.stats.now_utc", return_value=JAN_2026):
            month = StatsService().get_dashboard_stats(user.id, 10, "month")["stats"]
            everything = StatsService().get_dashboard_stats(user.id, 10, "all")["stats"]

        assert month["rythme"]["labels"] == [str(d) for d in range(1, 32)]
        assert month["rythme"]["sessions"][9] == 2  # 10 January: both PAST sessions
        assert everything["rythme"]["labels"] == ["2026", "2027", "2028", "2029", "2030"]
        assert everything["rythme"]["sessions"] == [2, 0, 0, 0, 3]

    def test_quarter_rythme_is_its_3_months(self, db_session, default_system):
        """The 3-month period draws one bar per month, the current one last."""
        user, *_ = _build_scenario(db_session, default_system)
        with patch(
            "core.services.stats.now_utc",
            return_value=datetime(2026, 2, 15, tzinfo=timezone.utc),
        ):
            stats = StatsService().get_dashboard_stats(user.id, 10, "quarter")["stats"]

        assert stats["period"]["key"] == "quarter"
        assert stats["rythme"]["labels"] == ["12/25", "01/26", "02/26"]
        assert stats["rythme"]["sessions"] == [0, 2, 0]  # both PAST sessions, 10 January

    def test_rythme_split_by_type(self, db_session, default_system):
        """Each month's total is the sum of its one-shot and campaign parts."""
        user, *_ = _build_scenario(db_session, default_system)
        # Pin "now" so the PAST sessions (Jan 2026) stay inside the 12-month window.
        with patch(
            "core.services.stats.now_utc",
            return_value=datetime(2026, 6, 1, tzinfo=timezone.utc),
        ):
            rythme = StatsService().get_dashboard_stats(user.id, 10, "year")["stats"]["rythme"]

        for series in ("sessions", "parties"):
            split = rythme["by_type"][series]
            assert set(split) == {"oneshot", "campaign"}
            totals = [os + camp for os, camp in zip(split["oneshot"], split["campaign"])]
            assert totals == rythme[series]
        # Scenario: one past session in the campaign (GM) and one in the one-shot (player).
        assert sum(rythme["by_type"]["sessions"]["campaign"]) == 1
        assert sum(rythme["by_type"]["sessions"]["oneshot"]) == 1

    def test_badge_count(self, db_session, default_system):
        user, *_ = _build_scenario(db_session, default_system)
        # Use a seeded trophy id to avoid trophy-sequence collisions in the shared DB.
        UserTrophyFactory(db_session, user_id=user.id, trophy_id=BADGE_OS_ID, quantity=3)
        db_session.flush()

        stats = StatsService().get_dashboard_stats(user.id, 10)["stats"]
        assert stats["badges"] == 3

    def test_empty_user(self, db_session):
        user = UserFactory(db_session)
        data = StatsService().get_dashboard_stats(user.id, 10)

        assert data["agenda"]["upcoming"] == []
        assert data["stats"]["games_count"] == 0
        assert data["stats"]["role"]["sessions"] == 0

    def test_viewer_games_appear_in_agenda_as_spectateur(self, db_session, default_system):
        viewer = UserFactory(db_session)
        gm = UserFactory(db_session)
        watched_game = GameFactory(
            db_session,
            type="oneshot",
            status="open",
            gm_id=gm.id,
            system_id=default_system.id,
            open_to_viewers=True,
        )
        GameSessionFactory(db_session, game_id=watched_game.id, start=FUTURE[0], end=FUTURE[1])
        db_session.add(GameViewer(game_id=watched_game.id, user_id=viewer.id))
        db_session.flush()

        agenda = StatsService().get_dashboard_stats(viewer.id, 10)["agenda"]

        assert len(agenda["upcoming"]) == 1
        assert agenda["upcoming"][0]["role"] == ROLE_VIEWER

    def test_viewer_role_deduped_against_gm_and_player(self, db_session, default_system):
        """Following a game the user already GMs/plays never adds a redundant row."""
        user, *_ = _build_scenario(db_session, default_system)
        gm_game = GameFactory(
            db_session,
            type="oneshot",
            status="open",
            gm_id=user.id,
            system_id=default_system.id,
            open_to_viewers=True,
        )
        db_session.add(GameViewer(game_id=gm_game.id, user_id=user.id))
        db_session.flush()

        agenda = StatsService().get_dashboard_stats(user.id, 10)["agenda"]
        roles = {row["role"] for row in agenda["upcoming"]}

        assert ROLE_VIEWER not in roles

    def test_invalidate_drops_every_period_of_the_user(self, db_session):
        """delete_memoized is exact-key: one delete per period."""
        with patch("core.services.stats.cache.delete_memoized") as mock_delete:
            service = StatsService()
            service.invalidate("u1")
        assert mock_delete.call_args_list == [
            call(service._compute_data, "u1", period) for period in STATS_PERIODS
        ]

    def test_invalidate_all_busts_every_user_at_once(self, db_session):
        """Bulk counterpart to `invalidate`: resets `_compute_data` for all users."""
        with patch("core.services.stats.cache.delete_memoized") as mock_delete:
            StatsService.invalidate_all()
        mock_delete.assert_called_once_with(StatsService._compute_data)


def _game_with(
    db_session,
    system,
    *,
    type="oneshot",
    restriction="all",
    vtt=None,
    players=0,
    sessions=0,
    status="open",
):
    """Build a published game with N players and N sessions, returning the flushed game.

    Defaults to a non-draft status so the game is counted by the statistics
    aggregation (drafts are excluded).
    """
    gm = UserFactory(db_session)
    game = GameFactory(
        db_session,
        type=type,
        restriction=restriction,
        status=status,
        gm_id=gm.id,
        system_id=system.id,
        vtt_id=vtt.id if vtt else None,
    )
    for _ in range(players):
        game.players.append(UserFactory(db_session))
    for _ in range(sessions):
        GameSessionFactory(db_session, game_id=game.id, start=PAST[0], end=PAST[1])
    db_session.flush()
    db_session.refresh(game)
    return game


class TestDashboardPeriods:
    """Scenario sessions: 2 on 10 Jan 2026 (GM + player), 3 in 2030; "now" is 20 Jan 2026."""

    def _stats(self, user, period):
        with patch("core.services.stats.now_utc", return_value=JAN_2026):
            return StatsService().get_dashboard_stats(user.id, 10, period)["stats"]

    def test_all_time_counts_everything(self, db_session, default_system):
        user, *_ = _build_scenario(db_session, default_system)
        stats = self._stats(user, "all")

        assert (stats["games_count"], stats["sessions_count"]) == (2, 5)
        assert stats["period"]["key"] == "all"

    @pytest.mark.parametrize("period", ["month", "year"])
    def test_windows_keep_only_their_sessions(self, db_session, default_system, period):
        user, *_ = _build_scenario(db_session, default_system)
        stats = self._stats(user, period)

        assert (stats["games_count"], stats["sessions_count"]) == (2, 2)
        assert stats["play_hours_total"] == 6  # two ended 3 h sessions
        assert stats["period"]["key"] == period

    def test_games_without_a_session_in_the_window_drop_out(self, db_session, default_system):
        user, *_ = _build_scenario(db_session, default_system)
        with patch(
            "core.services.stats.now_utc", return_value=datetime(2029, 6, 1, tzinfo=timezone.utc)
        ):
            stats = StatsService().get_dashboard_stats(user.id, 10, "month")["stats"]

        assert (stats["games_count"], stats["sessions_count"]) == (0, 0)

    def test_badges_and_network_stay_all_time(self, db_session, default_system):
        user, other_gm, _ = _build_scenario(db_session, default_system)
        with patch(
            "core.services.stats.now_utc", return_value=datetime(2029, 6, 1, tzinfo=timezone.utc)
        ):
            stats = StatsService().get_dashboard_stats(user.id, 10, "month")["stats"]

        assert stats["network"]["gm_count"] == 1
        assert stats["network"]["gms"][0]["name"] == other_gm.name

    def test_session_counts_in_the_period_of_its_start(self, db_session, default_system):
        """A session starting 31 Jan 23:30 (Paris) and ending in February is January's."""
        user = UserFactory(db_session)
        game = GameFactory(db_session, status="open", gm_id=user.id, system_id=default_system.id)
        GameSessionFactory(
            db_session,
            game_id=game.id,
            start=datetime(2026, 1, 31, 22, 30, tzinfo=timezone.utc),
            end=datetime(2026, 2, 1, 1, 30, tzinfo=timezone.utc),
        )
        db_session.flush()
        service = StatsService()

        with patch("core.services.stats.now_utc", return_value=JAN_2026):
            january = service.get_dashboard_stats(user.id, 10, "month")["stats"]
        service.invalidate(user.id)
        with patch(
            "core.services.stats.now_utc",
            return_value=datetime(2026, 2, 10, tzinfo=timezone.utc),
        ):
            february = service.get_dashboard_stats(user.id, 10, "month")["stats"]

        assert january["sessions_count"] == 1
        assert february["sessions_count"] == 0

    def test_unknown_period_is_rejected(self, db_session):
        with pytest.raises(ValidationError):
            StatsService().get_dashboard_stats("u1", 10, "week")


class TestGlobalStats:
    """Pure aggregation helpers run on a controlled game list (DB-independent)."""

    def test_role_ratios_count_engagements(self, db_session, default_system):
        # 1 GM slot + 2 player slots -> GM share 33%; sessions 2 GM vs 2*2 player -> 33%.
        game = _game_with(db_session, default_system, players=2, sessions=2)
        role = StatsService()._global_role_ratios([game])
        assert role["parties"] == 33
        assert role["sessions"] == 33

    def test_global_top_ranks_by_games_split_by_type(self, db_session, default_system):
        popular = SystemFactory(db_session)
        niche = SystemFactory(db_session)
        games = [
            _game_with(db_session, popular, type="oneshot"),
            _game_with(db_session, popular, type="oneshot"),
            _game_with(db_session, popular, type="campaign"),
            _game_with(db_session, niche, type="oneshot"),
        ]
        top = StatsService()._global_top(games, lambda g: g.system.name)

        assert top["all"][0] == {"name": popular.name, "n": 3}
        assert {r["name"]: r["n"] for r in top["all"]} == {popular.name: 3, niche.name: 1}
        assert {r["name"]: r["n"] for r in top["oneshot"]} == {popular.name: 2, niche.name: 1}
        assert top["campaign"] == [{"name": popular.name, "n": 1}]

    def test_global_top_skips_missing_key(self, db_session, default_system):
        vtt = VttFactory(db_session)
        games = [
            _game_with(db_session, default_system, vtt=vtt),
            _game_with(db_session, default_system, vtt=None),  # no VTT
        ]
        top = StatsService()._global_top(games, lambda g: g.vtt.name if g.vtt else None)
        assert top["all"] == [{"name": vtt.name, "n": 1}]

    def test_play_hours_sum_ended_sessions(self, db_session, default_system):
        game = _game_with(db_session, default_system, sessions=2)  # two ended 3h sessions
        play = StatsService()._global_play_hours([game], datetime(2027, 1, 1, tzinfo=timezone.utc))
        assert play == {"hours": 6, "sessions": 2}

    def test_restriction_split(self, db_session, default_system):
        games = [
            _game_with(db_session, default_system, restriction="all"),
            _game_with(db_session, default_system, restriction="all"),
            _game_with(db_session, default_system, restriction="18+"),
        ]
        split = StatsService()._restriction_split(games)
        rows = {r["label"]: r for r in split["rows"]}

        assert split["total"] == 3
        assert len(split["rows"]) == len(RESTRICTION_LABELS)
        assert rows["Tout public"]["n"] == 2
        assert rows["Tout public"]["pct"] == 67
        assert rows["18 ans et +"]["n"] == 1

    def test_catalogue_trophies_counts_awarded_not_types(self, db_session, default_system):
        """The catalogue trophy tile counts trophies granted to players, not definitions."""
        user = UserFactory(db_session)
        # 3 of one badge + 2 of another == 5 awarded, across 2 trophy *types*.
        UserTrophyFactory(db_session, user_id=user.id, trophy_id=BADGE_OS_ID, quantity=3)
        UserTrophyFactory(db_session, user_id=user.id, trophy_id=BADGE_CAMPAIGN_ID, quantity=2)
        db_session.flush()

        catalogue = StatsService().get_club_stats()["catalogue"]
        assert catalogue["trophies"] >= 5  # awarded quantities, not the ~2 types

    def test_global_stats_exclude_draft_games(self, db_session, default_system):
        """Draft games must not appear in the app-wide statistics aggregation."""
        from core.repositories.game import GameRepository

        published = _game_with(db_session, default_system, sessions=1, status="open")
        draft = _game_with(db_session, default_system, sessions=1, status="draft")
        db_session.flush()

        ids = {g.id for g in GameRepository().find_all_with_relations()}
        assert published.id in ids
        assert draft.id not in ids

    def test_get_club_stats_shape(self, db_session, default_system):
        _game_with(db_session, default_system, players=2, sessions=2)
        data = StatsService().get_club_stats("year")

        assert set(data) == {
            "period",
            "catalogue",
            "play",
            "type",
            "role",
            "top_systems",
            "top_vtts",
            "rythme",
            "restriction",
            "breakdown",
        }
        assert data["period"]["key"] == "year"
        assert len(data["rythme"]["labels"]) == 12
        assert len(data["restriction"]["rows"]) == len(RESTRICTION_LABELS)
        assert set(data["top_systems"]) == {"all", "oneshot", "campaign"}
        assert len(data["top_systems"]["all"]) <= 10
        assert set(data["play"]) == {"hours", "sessions"}
        # Catalogue values are integers reflecting at least the rows we created.
        assert data["catalogue"]["games"] >= 1
        assert data["catalogue"]["systems"] >= 1
        assert all(isinstance(v, int) for v in data["catalogue"].values())


class TestClubStats:
    """Period scoping and the breakdown (former monthly detail) of the club stats.

    Uses a month in 2029 that no real data reaches (the dev DB is shared), via the
    legacy explicit year/month, so exact counts are safe.
    """

    def _april_2029_game(self, db_session, system, *, type="oneshot", status="open", sessions=1):
        gm = UserFactory(db_session)
        game = GameFactory(db_session, type=type, status=status, gm_id=gm.id, system_id=system.id)
        for day in range(sessions):
            GameSessionFactory(
                db_session,
                game_id=game.id,
                start=datetime(2029, 4, 10 + day, 18, 0, tzinfo=timezone.utc),
                end=datetime(2029, 4, 10 + day, 21, 0, tzinfo=timezone.utc),
            )
        db_session.flush()
        return game, gm

    def test_month_breakdown_lists_games_per_system(self, db_session, default_system):
        oneshot, gm = self._april_2029_game(db_session, default_system, sessions=2)
        campaign, _ = self._april_2029_game(db_session, default_system, type="campaign")

        data = StatsService().get_club_stats("month", year=2029, month=4)
        breakdown = data["breakdown"]

        assert breakdown["counts"] == {"oneshot": 2, "campaign": 1, "total": 3}
        assert breakdown["oneshot_games"][default_system.name][oneshot.slug] == {
            "name": oneshot.name,
            "gm": gm.name,
            "count": 2,
        }
        assert campaign.slug in breakdown["campaign_games"][default_system.name]
        assert breakdown["gm_leaderboard"][0] == {"name": gm.name, "count": 2}
        assert data["catalogue"]["games"] == 2
        assert data["catalogue"]["sessions"] == 3
        assert data["rythme"]["labels"] == [str(d) for d in range(1, 31)]

    def test_draft_games_are_excluded(self, db_session, default_system):
        self._april_2029_game(db_session, default_system, status="draft")

        breakdown = StatsService().get_club_stats("month", year=2029, month=4)["breakdown"]

        assert breakdown["counts"]["total"] == 0
        assert breakdown["oneshot_games"] == {}
        assert breakdown["gm_leaderboard"] == []

    def test_gms_sharing_a_name_are_ranked_apart(self, db_session, default_system):
        _, first = self._april_2029_game(db_session, default_system, sessions=2)
        _, second = self._april_2029_game(db_session, default_system, sessions=1)
        first.name = second.name = "Alex"
        db_session.flush()

        breakdown = StatsService().get_club_stats("month", year=2029, month=4)["breakdown"]

        assert breakdown["gm_leaderboard"] == [
            {"name": "Alex", "count": 2},
            {"name": "Alex", "count": 1},
        ]

    @pytest.mark.parametrize("period", ["year", "all"])
    def test_game_lists_only_for_a_month(self, db_session, default_system, period):
        breakdown = StatsService().get_club_stats(period)["breakdown"]

        assert breakdown["oneshot_games"] is None
        assert breakdown["campaign_games"] is None
        assert isinstance(breakdown["gm_leaderboard"], list)

    def test_all_time_rythme_is_yearly(self, db_session, default_system):
        self._april_2029_game(db_session, default_system)

        rythme = StatsService().get_club_stats("all")["rythme"]

        assert "2029" in rythme["labels"]
        assert rythme["labels"] == sorted(rythme["labels"])

    @pytest.mark.parametrize(
        ("period", "year", "month"),
        [("week", None, None), ("year", 2029, 4), ("month", 2029, None)],
    )
    def test_invalid_period_is_rejected(self, db_session, period, year, month):
        with pytest.raises(ValidationError):
            StatsService().get_club_stats(period, year=year, month=month)

    def test_invalidate_club_drops_every_period_and_the_network(self, db_session):
        with patch("core.services.stats.cache.delete_memoized") as mock_delete:
            StatsService.invalidate_club()
        assert mock_delete.call_args_list == [
            call(StatsService._compute_club),
            call(StatsService._compute_network),
        ]

    def test_session_change_invalidates_the_club_stats(self, db_session, default_system):
        """A new session shows up immediately, not after the cache TTL."""
        from core.services.game_session import GameSessionService

        game, _ = self._april_2029_game(db_session, default_system)
        service = StatsService()
        assert (
            service.get_club_stats("month", year=2029, month=4)["breakdown"]["counts"]["total"]
            == 1
        )

        GameSessionService().create(
            game,
            datetime(2029, 4, 20, 18, 0, tzinfo=timezone.utc),
            datetime(2029, 4, 20, 21, 0, tzinfo=timezone.utc),
        )

        assert (
            service.get_club_stats("month", year=2029, month=4)["breakdown"]["counts"]["total"]
            == 2
        )

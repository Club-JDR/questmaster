"""Tests for GameRepository."""

from datetime import date, datetime, time

import pytest

from core.repositories.game import GameRepository
from core.utils.timezone import APP_TIMEZONE
from tests.constants import TEST_SPECIAL_EVENT_ID
from tests.factories import (
    GameFactory,
    GameSessionFactory,
    SpecialEventFactory,
    SystemFactory,
    UserFactory,
    VttFactory,
)


class TestGameRepository:
    def test_get_by_id(self, db_session, sample_game):
        repo = GameRepository()
        game = repo.get_by_id(sample_game.id)
        assert game is not None
        assert game.id == sample_game.id
        assert game.slug == sample_game.slug

    def test_get_by_id_not_found(self, db_session):
        repo = GameRepository()
        game = repo.get_by_id(999999)
        assert game is None

    def test_get_by_slug(self, db_session, sample_game):
        repo = GameRepository()
        game = repo.get_by_slug(sample_game.slug)
        assert game is not None
        assert game.slug == sample_game.slug
        assert game.name == sample_game.name

    def test_get_by_slug_not_found(self, db_session):
        repo = GameRepository()
        game = repo.get_by_slug("nonexistent-slug")
        assert game is None

    def test_get_all_slugs(self, db_session, sample_game, published_game):
        repo = GameRepository()
        slugs = repo.get_all_slugs()
        assert isinstance(slugs, set)
        assert sample_game.slug in slugs
        assert published_game.slug in slugs

    def test_find_by_gm(self, db_session, sample_game, published_game, admin_user):
        repo = GameRepository()
        games = repo.find_by_gm(admin_user.id)
        assert len(games) >= 2
        assert all(g.gm_id == admin_user.id for g in games)

    def test_find_by_player(self, db_session, sample_game, regular_user):
        sample_game.players.append(regular_user)
        db_session.flush()

        repo = GameRepository()
        games = repo.find_by_player(regular_user.id)
        assert len(games) >= 1
        assert any(g.id == sample_game.id for g in games)

    def test_get_by_channel(self, db_session, admin_user, default_system):
        game = GameFactory(
            db_session,
            gm_id=admin_user.id,
            system_id=default_system.id,
            status="open",
            channel="123456700000000001",
        )
        repo = GameRepository()
        found = repo.get_by_channel("123456700000000001")
        assert found is not None
        assert found.id == game.id
        # Integer channel IDs are coerced to strings before querying
        assert repo.get_by_channel(123456700000000001).id == game.id

    def test_get_by_channel_not_found(self, db_session):
        repo = GameRepository()
        assert repo.get_by_channel("999999999999999999") is None

    def test_find_by_special_event(self, db_session, admin_user, default_system):
        event_game = GameFactory(
            db_session,
            gm_id=admin_user.id,
            system_id=default_system.id,
            special_event_id=TEST_SPECIAL_EVENT_ID,
        )

        repo = GameRepository()
        games = repo.find_by_special_event(TEST_SPECIAL_EVENT_ID)
        assert len(games) >= 1
        assert any(g.id == event_game.id for g in games)

    def test_get_player_leaderboard_for_event(
        self, db_session, admin_user, regular_user, default_system
    ):
        event = SpecialEventFactory(db_session)
        game = GameFactory(
            db_session,
            gm_id=admin_user.id,
            system_id=default_system.id,
            special_event_id=event.id,
            status="archived",
            trophies_awarded=True,
        )
        game.players.append(regular_user)
        db_session.flush()

        repo = GameRepository()
        leaderboard = repo.get_player_leaderboard_for_event(event.id)
        assert leaderboard == [(regular_user, 1)]

    def test_get_player_leaderboard_for_event_ignores_other_events(
        self, db_session, admin_user, regular_user, default_system
    ):
        event = SpecialEventFactory(db_session)
        other_event = SpecialEventFactory(db_session)
        other_game = GameFactory(
            db_session,
            gm_id=admin_user.id,
            system_id=default_system.id,
            special_event_id=other_event.id,
            status="archived",
            trophies_awarded=True,
        )
        other_game.players.append(regular_user)
        db_session.flush()

        repo = GameRepository()
        assert repo.get_player_leaderboard_for_event(event.id) == []

    def test_get_player_leaderboard_for_event_excludes_drafts(
        self, db_session, admin_user, regular_user, default_system
    ):
        """Unpublished draft games never contribute to the leaderboard."""
        event = SpecialEventFactory(db_session)
        draft_game = GameFactory(
            db_session,
            gm_id=admin_user.id,
            system_id=default_system.id,
            special_event_id=event.id,
            status="draft",
        )
        draft_game.players.append(regular_user)
        db_session.flush()

        repo = GameRepository()
        assert repo.get_player_leaderboard_for_event(event.id) == []

    def test_get_player_leaderboard_for_event_excludes_games_without_trophies(
        self, db_session, admin_user, regular_user, default_system
    ):
        """An archived game where the GM opted out of awarding trophies doesn't count."""
        event = SpecialEventFactory(db_session)
        game = GameFactory(
            db_session,
            gm_id=admin_user.id,
            system_id=default_system.id,
            special_event_id=event.id,
            status="archived",
            trophies_awarded=False,
        )
        game.players.append(regular_user)
        db_session.flush()

        repo = GameRepository()
        assert repo.get_player_leaderboard_for_event(event.id) == []

    def test_get_gm_leaderboard_for_event(self, db_session, admin_user, default_system):
        event = SpecialEventFactory(db_session)
        GameFactory(
            db_session,
            gm_id=admin_user.id,
            system_id=default_system.id,
            special_event_id=event.id,
            status="archived",
            trophies_awarded=True,
        )

        repo = GameRepository()
        leaderboard = repo.get_gm_leaderboard_for_event(event.id)
        assert leaderboard == [(admin_user, 1)]

    def test_get_gm_leaderboard_for_event_excludes_drafts(
        self, db_session, admin_user, default_system
    ):
        """Unpublished draft games never contribute to the GM leaderboard."""
        event = SpecialEventFactory(db_session)
        GameFactory(
            db_session,
            gm_id=admin_user.id,
            system_id=default_system.id,
            special_event_id=event.id,
            status="draft",
        )

        repo = GameRepository()
        assert repo.get_gm_leaderboard_for_event(event.id) == []

    def test_get_gm_leaderboard_for_event_excludes_games_without_trophies(
        self, db_session, admin_user, default_system
    ):
        """An archived game where the GM opted out of awarding trophies doesn't count."""
        event = SpecialEventFactory(db_session)
        GameFactory(
            db_session,
            gm_id=admin_user.id,
            system_id=default_system.id,
            special_event_id=event.id,
            status="archived",
            trophies_awarded=False,
        )

        repo = GameRepository()
        assert repo.get_gm_leaderboard_for_event(event.id) == []

    def test_get_for_update(self, db_session, sample_game):
        repo = GameRepository()
        game = repo.get_for_update(sample_game.id)
        assert game is not None
        assert game.id == sample_game.id

    def test_delete_by_id(self, db_session, sample_game):
        repo = GameRepository()
        game_id = sample_game.id
        repo.delete_by_id(game_id)
        db_session.commit()

        assert repo.get_by_id(game_id) is None

    def test_search_basic(self, db_session, sample_game, published_game):
        repo = GameRepository()
        result = repo.search(
            filters={"status": ["open"], "game_type": ["oneshot", "campaign"]},
            page=1,
            per_page=20,
        )
        assert result.total >= 1
        assert len(result.items) >= 1

    def test_search_by_status(self, db_session, sample_game, published_game):
        repo = GameRepository()
        user_payload = {"user_id": sample_game.gm_id, "is_admin": True}
        result = repo.search(
            filters={"status": ["draft"]},
            page=1,
            per_page=20,
            user_payload=user_payload,
        )
        assert any(g.status == "draft" for g in result.items)

    def test_search_never_lists_someone_elses_draft(self, db_session, admin_user, gm_user):
        """Not even to an admin: a draft is listed to its GM only."""
        mine = GameFactory(db_session, gm_id=admin_user.id, status="draft")
        theirs = GameFactory(db_session, gm_id=gm_user.id, status="draft")

        result = GameRepository().search(
            {"status": ["draft"], "name": "Test Game"},
            per_page=100,
            user_payload={"user_id": admin_user.id, "is_admin": True},
        )

        assert mine in result.items
        assert theirs not in result.items

    def test_search_mine_takes_either_role(self, db_session, gm_user, regular_user):
        """``mine`` lists the games one runs or plays in, as asked, either role."""
        run = GameFactory(db_session, gm_id=gm_user.id, status="open")
        played = GameFactory(db_session, gm_id=regular_user.id, status="open")
        played.players.append(gm_user)
        other = GameFactory(db_session, gm_id=regular_user.id, status="open")
        db_session.flush()
        repo = GameRepository()

        def found(roles):
            filters = {"status": ["open"], "mine": {"user_id": gm_user.id, "roles": roles}}
            ids = {game.id for game in repo.search(filters, per_page=100).items}
            return {game.id for game in (run, played, other)} & ids

        assert found(["gm"]) == {run.id}
        assert found(["player"]) == {played.id}
        assert found(["gm", "player"]) == {run.id, played.id}

    def test_search_by_several_events(self, db_session, admin_user):
        """``special_event_ids`` lists the games of any of them."""
        first, second, third = (SpecialEventFactory(db_session) for _ in range(3))
        games = [
            GameFactory(db_session, gm_id=admin_user.id, status="open", special_event_id=e.id)
            for e in (first, second, third)
        ]

        result = GameRepository().search(
            {"status": ["open"], "special_event_ids": [first.id, second.id]}, per_page=100
        )

        assert {game.id for game in result.items} == {game.id for game in games[:2]}

    def test_search_draft_status_anonymous_sees_nothing(
        self, db_session, sample_game, published_game
    ):
        """An unauthenticated request for drafts must return zero rows.

        Regression test: when none of the requested statuses are visible to
        the caller, ``_build_status_conditions`` returns an empty condition
        list. That must still filter the query down to zero rows — not skip
        the status filter altogether, which would leak every game
        (including other GMs' drafts) to an anonymous visitor.
        """
        repo = GameRepository()
        result = repo.search(
            filters={"status": ["draft"]},
            page=1,
            per_page=20,
            user_payload=None,
        )
        assert result.total == 0
        assert result.items == []

    def test_search_by_type(self, db_session, published_game):
        repo = GameRepository()
        result = repo.search(
            filters={"game_type": ["campaign"], "status": ["open"]},
            page=1,
            per_page=20,
        )
        assert all(g.type == "campaign" for g in result.items)

    def test_search_by_name(self, db_session, published_game):
        repo = GameRepository()
        result = repo.search(
            filters={"name": "Published"},
            page=1,
            per_page=20,
        )
        assert any(g.slug == published_game.slug for g in result.items)

    def test_search_by_system(self, db_session, sample_game, default_system):
        repo = GameRepository()
        result = repo.search(
            filters={"system_id": default_system.id},
            page=1,
            per_page=20,
        )
        assert all(g.system_id == default_system.id for g in result.items)

    def test_search_by_gm(self, db_session, sample_game, admin_user):
        repo = GameRepository()
        result = repo.search(
            filters={"gm_id": admin_user.id},
            page=1,
            per_page=20,
        )
        assert all(g.gm_id == admin_user.id for g in result.items)

    def test_search_pagination(self, db_session, admin_user, default_system):
        for i in range(5):
            GameFactory(
                db_session,
                gm_id=admin_user.id,
                system_id=default_system.id,
                name=f"Paginated Game {i}",
                status="open",
            )

        repo = GameRepository()
        result_p1 = repo.search(
            filters={"status": ["open"]},
            page=1,
            per_page=3,
        )
        assert len(result_p1.items) <= 3
        assert result_p1.total >= 5

        result_p2 = repo.search(
            filters={"status": ["open"]},
            page=2,
            per_page=3,
        )
        assert len(result_p2.items) >= 1

    def test_add_and_commit(self, db_session, admin_user, default_system):
        repo = GameRepository()
        game = GameFactory(
            db_session,
            gm_id=admin_user.id,
            system_id=default_system.id,
            name="New Repo Game",
        )

        found = repo.get_by_slug(game.slug)
        assert found is not None
        assert found.name == "New Repo Game"

    def test_count(self, db_session, sample_game, published_game):
        repo = GameRepository()
        count = repo.count()
        assert count >= 2

    def test_find_by_viewer(self, db_session, sample_game, admin_user, default_system):
        from core.models import GameViewer
        from tests.factories import UserFactory

        repo = GameRepository()
        viewer = UserFactory(db_session)
        other_game = GameFactory(
            db_session, gm_id=admin_user.id, system_id=default_system.id, status="draft"
        )
        db_session.add(GameViewer(game_id=sample_game.id, user_id=viewer.id))
        db_session.flush()

        games = repo.find_by_viewer(viewer.id)

        assert sample_game in games
        assert other_game not in games

    def test_find_by_viewer_with_relations_excludes_drafts(
        self, db_session, admin_user, default_system
    ):
        from core.models import GameViewer
        from tests.factories import UserFactory

        repo = GameRepository()
        viewer = UserFactory(db_session)
        draft = GameFactory(
            db_session,
            gm_id=admin_user.id,
            system_id=default_system.id,
            status="draft",
            open_to_viewers=True,
        )
        db_session.add(GameViewer(game_id=draft.id, user_id=viewer.id))
        db_session.flush()

        games = repo.find_by_viewer_with_relations(viewer.id)

        assert draft not in games


class TestGameSearchSchedule:
    """The list's GM-name, frequency and Paris-time schedule filters."""

    @pytest.fixture
    def saturday_game(self, db_session, published_game):
        """The published game on Saturday 5 Dec 2026, 20:30 Paris (19:30 UTC), weekly."""
        published_game.date = datetime(2026, 12, 5, 20, 30, tzinfo=APP_TIMEZONE)
        published_game.frequency = "weekly"
        db_session.flush()
        return published_game

    @staticmethod
    def slugs(filters: dict) -> set[str]:
        result = GameRepository().search({"status": ["open"], **filters}, 1, 100)
        return {game.slug for game in result.items}

    @pytest.mark.parametrize(
        ("filters", "found"),
        [
            ({"after": date(2026, 12, 5)}, True),
            ({"after": date(2026, 12, 6)}, False),
            ({"before": date(2026, 12, 5)}, True),
            ({"before": date(2026, 12, 4)}, False),
            ({"from_time": time(19, 0)}, True),
            ({"from_time": time(21, 0)}, False),
            ({"to_time": time(20, 30)}, True),
            ({"to_time": time(20, 0)}, False),
            ({"weekdays": [6]}, True),
            ({"weekdays": [1, 2, 3]}, False),
            ({"frequency": ["weekly"]}, True),
            ({"frequency": ["monthly"]}, False),
        ],
    )
    def test_filters_on_the_paris_schedule(self, saturday_game, filters, found):
        """Days, times and weekdays read the date in Europe/Paris, not UTC."""
        assert (saturday_game.slug in self.slugs(filters)) is found

    def test_filters_on_part_of_the_gm_name(self, saturday_game, admin_user):
        """``gm_name`` matches part of the GM's name, case ignored."""
        part = admin_user.name[1:4].upper()
        assert saturday_game.slug in self.slugs({"gm_name": part})
        assert saturday_game.slug not in self.slugs({"gm_name": "zz-nobody-zz"})


def paris(day: int, hour: int) -> datetime:
    """A time in January 2030, Paris (the 5th is a Saturday, the 8th a Tuesday)."""
    return datetime(2030, 1, day, hour, 0, tzinfo=APP_TIMEZONE)


class TestGameSearchFit:
    """``fit``: the games fitting a member's preferences."""

    @pytest.fixture
    def member(self, db_session):
        return UserFactory(db_session)

    @pytest.fixture
    def saturday_evening(self, db_session):
        """An open game whose only session is Saturday 5 Jan 2030, 20 h–23 h Paris."""
        game = GameFactory(
            db_session, status="open", date=paris(5, 20), ambience=["chill", "epic"]
        )
        GameSessionFactory(db_session, game_id=game.id, start=paris(5, 20), end=paris(5, 23))
        return game

    @staticmethod
    def found(game, fit: dict) -> bool:
        result = GameRepository().search({"status": ["open"], "fit": fit}, 1, 500)
        return game in result.items

    def test_systems_and_vtts(self, db_session, member, saturday_evening):
        other_system, vtt = SystemFactory(db_session), VttFactory(db_session)
        saturday_evening.vtt_id = vtt.id
        db_session.flush()
        base = {"user_id": member.id}

        assert self.found(saturday_evening, {**base, "system_ids": [saturday_evening.system_id]})
        assert not self.found(saturday_evening, {**base, "system_ids": [other_system.id]})
        assert self.found(saturday_evening, {**base, "vtt_ids": [vtt.id]})
        assert not self.found(saturday_evening, {**base, "vtt_ids": [vtt.id + 1]})

    @pytest.mark.parametrize(
        ("ambiences", "found"),
        [(["epic"], True), (["comic", "chill"], True), (["serious", "comic"], False)],
    )
    def test_ambiences_overlap(self, member, saturday_evening, ambiences, found):
        fit = {"user_id": member.id, "ambiences": ambiences}
        assert self.found(saturday_evening, fit) is found

    @pytest.mark.parametrize(
        ("windows", "found"),
        [
            ([], True),
            ([{"weekday": 6, "start": "20:00", "end": "23:00"}], True),
            (
                [
                    {"weekday": 6, "start": "14:00", "end": "18:00"},
                    {"weekday": 6, "start": "19:30", "end": "23:30"},
                ],
                True,
            ),
            (
                [{"weekday": 6, "start": "20:30", "end": "23:30"}],
                False,
            ),  # starts before the window
            ([{"weekday": 6, "start": "19:00", "end": "22:30"}], False),  # ends after it
            (
                [
                    {"weekday": 5, "start": "20:00", "end": "23:00"},
                    {"weekday": 7, "start": "20:00", "end": "23:00"},
                ],
                False,
            ),
            ([{"weekday": 6, "start": "19:00", "end": "01:00"}], True),  # past midnight
            ([{"weekday": 6, "start": "19:00", "end": "00:00"}], True),  # until midnight
            ([{"weekday": 6, "start": "19:00", "end": "22:00"}], False),
        ],
    )
    def test_every_session_to_come_within_a_window(self, member, saturday_evening, windows, found):
        """Start and end are read in Paris (19 h UTC is Saturday 20 h)."""
        fit = {"user_id": member.id, "availability": windows}
        assert self.found(saturday_evening, fit) is found

    def test_one_session_out_of_the_windows_is_enough(self, db_session, member, saturday_evening):
        GameSessionFactory(
            db_session, game_id=saturday_evening.id, start=paris(8, 14), end=paris(8, 17)
        )
        fit = {
            "user_id": member.id,
            "availability": [{"weekday": 6, "start": "20:00", "end": "23:00"}],
        }

        assert not self.found(saturday_evening, fit)
        fit["availability"].append({"weekday": 2, "start": "13:30", "end": "17:00"})
        assert self.found(saturday_evening, fit)

    def test_past_sessions_do_not_count(self, db_session, member, saturday_evening):
        past = datetime(2020, 1, 7, 14, 0, tzinfo=APP_TIMEZONE)  # a Tuesday afternoon
        GameSessionFactory(
            db_session, game_id=saturday_evening.id, start=past, end=past.replace(hour=17)
        )
        fit = {
            "user_id": member.id,
            "availability": [{"weekday": 6, "start": "20:00", "end": "23:00"}],
        }
        assert self.found(saturday_evening, fit)

    def test_a_session_after_midnight_fits_the_evening_before(self, db_session, member):
        """A Friday window until 2 h takes a session starting Saturday 0 h 30."""
        game = GameFactory(db_session, status="open", date=paris(5, 0))
        GameSessionFactory(
            db_session,
            game_id=game.id,
            start=paris(5, 0).replace(minute=30),
            end=paris(5, 2),
        )
        late = {
            "user_id": member.id,
            "availability": [{"weekday": 5, "start": "21:00", "end": "02:00"}],
        }
        early = {
            "user_id": member.id,
            "availability": [{"weekday": 5, "start": "21:00", "end": "01:30"}],
        }

        assert self.found(game, late)
        assert not self.found(game, early)

    @pytest.mark.parametrize("role", ["player", "gm"])
    def test_clashing_with_ones_own_sessions(self, db_session, member, saturday_evening, role):
        """A session overlapping one of a game the member plays in or runs rules it out."""
        mine = GameFactory(db_session, status="closed", date=paris(5, 22))
        if role == "gm":
            mine.gm_id = member.id
        else:
            mine.players.append(member)
        GameSessionFactory(db_session, game_id=mine.id, start=paris(5, 22), end=paris(6, 1))
        fit = {"user_id": member.id, "availability": []}

        assert not self.found(saturday_evening, fit)

    def test_back_to_back_is_no_clash(self, db_session, member, saturday_evening):
        mine = GameFactory(db_session, status="closed", date=paris(5, 23))
        mine.players.append(member)
        GameSessionFactory(db_session, game_id=mine.id, start=paris(5, 23), end=paris(6, 2))

        assert self.found(saturday_evening, {"user_id": member.id, "availability": []})

    def test_ones_own_game_does_not_clash_with_itself(self, db_session, member, saturday_evening):
        saturday_evening.players.append(member)
        db_session.flush()

        assert self.found(saturday_evening, {"user_id": member.id, "availability": []})

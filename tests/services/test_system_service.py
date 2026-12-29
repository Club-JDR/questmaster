from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from core.exceptions import NotFoundError, ResourceInUseError, ValidationError
from core.models import System
from core.services.system import SystemService
from tests.factories import GameFactory, GameSessionFactory, SystemFactory, UserFactory

# 15 Feb 2027: the 3 months start on 1 Dec 2026, the 12 months on 1 Mar 2026.
NOW = datetime(2027, 2, 15, 12, 0, tzinfo=timezone.utc)


def _played(session, system, type_, *starts, status="open"):
    """A game of the system with a session at each start (naive Paris times)."""
    game = GameFactory(session, system_id=system.id, type=type_, status=status)
    for start in starts:
        GameSessionFactory(
            session, game_id=game.id, start=start, end=start.replace(hour=23, minute=0)
        )
    return game


def _windows(activity):
    """The activity windows by period key."""
    return {w["period"]: w for w in activity["windows"]}


class TestSystemService:
    def test_get_all(self, db_session):
        service = SystemService()
        systems = service.get_all()
        assert len(systems) >= 1
        names = [s.name for s in systems]
        assert names == sorted(names)

    def test_get_by_id(self, db_session):
        service = SystemService()
        system = System.query.first()
        found = service.get_by_id(system.id)
        assert found.id == system.id
        assert found.name == system.name

    def test_get_by_id_not_found(self, db_session):
        service = SystemService()
        with pytest.raises(NotFoundError):
            service.get_by_id(-999)

    def test_create(self, db_session):
        service = SystemService()
        system = service.create(
            name="NewTestSystem",
            icon="new.png",
            description="Un jeu de test.",
            reference_url="https://legrog.org/jeux/new-test-system",
        )
        assert system.id is not None
        assert system.name == "NewTestSystem"
        assert system.icon == "new.png"
        assert system.description == "Un jeu de test."
        assert system.reference_url == "https://legrog.org/jeux/new-test-system"

    def test_create_duplicate_name(self, db_session):
        service = SystemService()
        with pytest.raises(ValidationError) as exc_info:
            service.create(name="Appel de Cthulhu v7")
        assert exc_info.value.field == "name"

    def test_create_rejects_malformed_reference_url(self, db_session):
        service = SystemService()
        with pytest.raises(ValidationError) as exc_info:
            service.create(name="BadUrlSystem", reference_url="not-a-url")
        assert exc_info.value.field == "reference_url"

    def test_update(self, db_session):
        service = SystemService()
        system = service.create(name="ToUpdate", icon="old.png")
        updated = service.update(
            system.id,
            {"name": "Updated", "icon": "new.png", "description": "Nouvelle description."},
        )
        assert updated.name == "Updated"
        assert updated.icon == "new.png"
        assert updated.description == "Nouvelle description."

    def test_update_rejects_malformed_reference_url(self, db_session):
        service = SystemService()
        system = service.create(name="ToUpdateBadUrl")
        with pytest.raises(ValidationError) as exc_info:
            service.update(system.id, {"reference_url": "ftp://not-http"})
        assert exc_info.value.field == "reference_url"

    def test_update_allows_clearing_reference_url(self, db_session):
        service = SystemService()
        system = service.create(name="ToClearUrl", reference_url="https://example.com")
        updated = service.update(system.id, {"reference_url": None})
        assert updated.reference_url is None

    def test_delete(self, db_session):
        service = SystemService()
        system = service.create(name="ToDeleteService", icon="del.png")
        system_id = system.id
        service.delete(system_id)
        assert db_session.get(System, system_id) is None

    def test_update_rejects_taken_name(self, db_session):
        """Renaming onto another system's name is a validation error, not an IntegrityError."""
        service = SystemService()
        service.create(name="TakenSystemName")
        system = service.create(name="RenamedSystem")
        with pytest.raises(ValidationError) as exc_info:
            service.update(system.id, {"name": "TakenSystemName"})
        assert exc_info.value.field == "name"

    def test_update_keeps_own_name(self, db_session):
        service = SystemService()
        system = service.create(name="KeepsItsName")
        assert service.update(system.id, {"name": "KeepsItsName"}).name == "KeepsItsName"

    def test_delete_refuses_system_in_use(self, db_session):
        """A system a game uses cannot be deleted (games.system_id is NOT NULL)."""
        service = SystemService()
        system = SystemFactory(db_session)
        gm = UserFactory(db_session)
        GameFactory(db_session, system_id=system.id, gm_id=gm.id, status="draft")
        with pytest.raises(ResourceInUseError):
            service.delete(system.id)
        assert db_session.get(System, system.id) is not None

    def test_the_cached_list_holds_dicts_and_follows_writes(self, db_session):
        service = SystemService()
        service.clear_cache()
        created = service.create(name="Cached list")
        first = service.get_all_data()
        assert all(type(item) is dict for item in first)
        assert created.to_dict() in first

        with patch.object(service, "get_all") as query:
            assert service.get_all_data() == first
        query.assert_not_called()

        SystemService().update(created.id, {"name": "Renamed list"})
        assert "Renamed list" in [item["name"] for item in service.get_all_data()]
        service.delete(created.id)
        assert "Renamed list" not in [item["name"] for item in service.get_all_data()]
        service.clear_cache()


class TestSystemRunHistory:
    def test_get_run_history_returns_gms(self, db_session):
        service = SystemService()
        system = SystemFactory(db_session)
        gm = UserFactory(db_session)
        GameFactory(db_session, system_id=system.id, gm_id=gm.id, status="open")

        history = service.get_run_history(system.id)

        assert [u.id for u in history] == [gm.id]

    def test_get_run_history_not_found(self, db_session):
        service = SystemService()
        with pytest.raises(NotFoundError):
            service.get_run_history(-999)

    def test_get_gm_stats_counts_games_and_sessions(self, db_session):
        service = SystemService()
        system = SystemFactory(db_session)
        gm = UserFactory(db_session)
        game = GameFactory(
            db_session, system_id=system.id, gm_id=gm.id, type="oneshot", status="open"
        )
        GameSessionFactory(
            db_session,
            game_id=game.id,
            start=datetime(2025, 9, 1, 20, 0),
            end=datetime(2025, 9, 1, 23, 0),
        )

        stats = service.get_gm_stats(system.id, gm.id)

        assert stats == {"oneshots": 1, "campaigns": 0, "sessions": 1}

    def test_get_gm_stats_no_history_returns_zeros(self, db_session):
        service = SystemService()
        system = SystemFactory(db_session)
        gm = UserFactory(db_session)

        assert service.get_gm_stats(system.id, gm.id) == {
            "oneshots": 0,
            "campaigns": 0,
            "sessions": 0,
        }

    def test_get_gm_stats_excludes_given_game(self, db_session):
        service = SystemService()
        system = SystemFactory(db_session)
        gm = UserFactory(db_session)
        game = GameFactory(db_session, system_id=system.id, gm_id=gm.id, status="open")

        stats = service.get_gm_stats(system.id, gm.id, exclude_game_id=game.id)

        assert stats == {"oneshots": 0, "campaigns": 0, "sessions": 0}

    def test_get_players_stats_counts_games(self, db_session):
        service = SystemService()
        system = SystemFactory(db_session)
        gm = UserFactory(db_session)
        player = UserFactory(db_session)
        game = GameFactory(
            db_session, system_id=system.id, gm_id=gm.id, type="campaign", status="open"
        )
        game.players.append(player)
        GameSessionFactory(
            db_session,
            game_id=game.id,
            start=datetime(2025, 9, 1, 20, 0),
            end=datetime(2025, 9, 1, 23, 0),
        )
        db_session.flush()

        stats = service.get_players_stats(system.id, [player.id])

        assert stats == {player.id: {"oneshots": 0, "campaigns": 1, "sessions": 1}}


class TestSystemActivity:
    def test_no_game_gives_zeros(self, db_session):
        system = SystemFactory(db_session)

        activity = SystemService().get_activity(system.id, now=NOW)

        assert [w["period"] for w in activity["windows"]] == ["quarter", "year", "all"]
        assert all(
            (w["oneshots"], w["campaigns"], w["sessions"], w["players"]) == (0, 0, 0, 0)
            for w in activity["windows"]
        )
        assert activity["last_session"] is None

    def test_games_count_in_the_windows_they_played_in(self, db_session):
        system = SystemFactory(db_session)
        _played(db_session, system, "oneshot", datetime(2027, 1, 10, 20))
        _played(db_session, system, "oneshot", datetime(2026, 6, 10, 20))
        _played(db_session, system, "oneshot", datetime(2025, 6, 10, 20))
        # A campaign played in both windows counts in each.
        _played(
            db_session, system, "campaign", datetime(2026, 5, 2, 20), datetime(2026, 12, 5, 20)
        )

        windows = _windows(SystemService().get_activity(system.id, now=NOW))

        assert (windows["quarter"]["oneshots"], windows["quarter"]["campaigns"]) == (1, 1)
        assert windows["quarter"]["sessions"] == 2
        assert (windows["year"]["oneshots"], windows["year"]["campaigns"]) == (2, 1)
        assert windows["year"]["sessions"] == 4
        assert (windows["all"]["oneshots"], windows["all"]["campaigns"]) == (3, 1)
        assert windows["all"]["sessions"] == 5

    def test_window_starts_on_the_first_of_the_month_paris_time(self, db_session):
        system = SystemFactory(db_session)
        _played(db_session, system, "oneshot", datetime(2026, 11, 30, 20))
        _played(db_session, system, "oneshot", datetime(2026, 12, 1, 0, 30))

        windows = _windows(SystemService().get_activity(system.id, now=NOW))

        assert windows["quarter"]["oneshots"] == 1
        assert windows["year"]["oneshots"] == 2

    def test_drafts_upcoming_sessions_and_other_systems_do_not_count(self, db_session):
        system = SystemFactory(db_session)
        other = SystemFactory(db_session)
        _played(db_session, system, "oneshot", datetime(2027, 1, 10, 20), status="draft")
        _played(db_session, system, "oneshot", datetime(2027, 2, 20, 20))
        _played(db_session, other, "oneshot", datetime(2027, 1, 10, 20))

        activity = SystemService().get_activity(system.id, now=NOW)

        assert _windows(activity)["all"]["oneshots"] == 0
        assert _windows(activity)["all"]["sessions"] == 0
        assert activity["last_session"] is None

    def test_last_session_is_the_latest_played(self, db_session):
        system = SystemFactory(db_session)
        _played(db_session, system, "campaign", datetime(2026, 3, 1, 20), datetime(2027, 2, 1, 20))
        _played(db_session, system, "oneshot", datetime(2027, 3, 1, 20))  # upcoming

        last = SystemService().get_activity(system.id, now=NOW)["last_session"]

        assert last.astimezone(timezone.utc) == datetime(2027, 2, 1, 19, tzinfo=timezone.utc)

    def test_players_are_distinct_registered_players(self, db_session):
        system = SystemFactory(db_session)
        alice, bob = UserFactory(db_session), UserFactory(db_session)
        recent = _played(db_session, system, "oneshot", datetime(2027, 1, 10, 20))
        older = _played(db_session, system, "campaign", datetime(2026, 4, 10, 20))
        recent.players.extend([alice, bob])
        older.players.append(alice)
        db_session.flush()

        windows = _windows(SystemService().get_activity(system.id, now=NOW))

        assert windows["quarter"]["players"] == 2
        assert windows["year"]["players"] == 2
        # Players never multiply the session count.
        assert windows["year"]["sessions"] == 2

    def test_the_public_page_carries_the_activity(self, db_session):
        system = SystemFactory(db_session)

        page = SystemService().get_public_page(system.id)

        assert [w["period"] for w in page["activity"]["windows"]] == ["quarter", "year", "all"]


class TestSystemInterests:
    def test_get_interested_empty_by_default(self, db_session):
        service = SystemService()
        system = SystemFactory(db_session)
        assert service.get_interested(system.id, "player") == []

    def test_get_interested_invalid_role(self, db_session):
        service = SystemService()
        system = SystemFactory(db_session)
        with pytest.raises(ValidationError) as exc_info:
            service.get_interested(system.id, "spectator")
        assert exc_info.value.field == "role"

    def test_get_user_interests_defaults_false(self, db_session):
        service = SystemService()
        system = SystemFactory(db_session)
        user = UserFactory(db_session)
        assert service.get_user_interests(system.id, user.id) == {"player": False, "gm": False}

    def test_toggle_interest_adds_then_removes(self, db_session):
        service = SystemService()
        system = SystemFactory(db_session)
        user = UserFactory(db_session)

        added = service.toggle_interest(system.id, user.id, "player", note="Dispo le soir")
        assert added is True
        assert service.get_user_interests(system.id, user.id)["player"] is True
        assert [i.user_id for i in service.get_interested(system.id, "player")] == [user.id]

        removed = service.toggle_interest(system.id, user.id, "player")
        assert removed is False
        assert service.get_user_interests(system.id, user.id)["player"] is False
        assert service.get_interested(system.id, "player") == []

    def test_toggle_interest_roles_are_independent(self, db_session):
        service = SystemService()
        system = SystemFactory(db_session)
        user = UserFactory(db_session)

        service.toggle_interest(system.id, user.id, "player")
        service.toggle_interest(system.id, user.id, "gm")

        interests = service.get_user_interests(system.id, user.id)
        assert interests == {"player": True, "gm": True}

    def test_toggle_interest_invalid_role(self, db_session):
        service = SystemService()
        system = SystemFactory(db_session)
        user = UserFactory(db_session)
        with pytest.raises(ValidationError):
            service.toggle_interest(system.id, user.id, "spectator")

    def test_toggle_interest_not_found(self, db_session):
        service = SystemService()
        user = UserFactory(db_session)
        with pytest.raises(NotFoundError):
            service.toggle_interest(-999, user.id, "player")

from datetime import datetime

from core.repositories.system import SystemRepository
from tests.factories import GameFactory, GameSessionFactory, SystemFactory, UserFactory


class TestSystemRepository:
    def test_get_all_ordered(self, db_session):
        repo = SystemRepository()
        systems = repo.get_all_ordered()
        assert len(systems) >= 1
        names = [s.name for s in systems]
        assert names == sorted(names)

    def test_get_by_name(self, db_session):
        repo = SystemRepository()
        system = repo.get_by_name("Appel de Cthulhu v7")
        assert system is not None
        assert system.name == "Appel de Cthulhu v7"

    def test_get_by_name_not_found(self, db_session):
        repo = SystemRepository()
        assert repo.get_by_name("nonexistent") is None

    def test_get_gm_history_returns_gms_of_non_draft_games(self, db_session):
        repo = SystemRepository()
        system = SystemFactory(db_session)
        gm = UserFactory(db_session, name="AAA GM With History")
        GameFactory(db_session, system_id=system.id, gm_id=gm.id, status="open")

        history = repo.get_gm_history(system.id)

        assert [u.id for u in history] == [gm.id]

    def test_get_gm_history_excludes_drafts(self, db_session):
        repo = SystemRepository()
        system = SystemFactory(db_session)
        gm = UserFactory(db_session)
        GameFactory(db_session, system_id=system.id, gm_id=gm.id, status="draft")

        assert repo.get_gm_history(system.id) == []

    def test_get_gm_history_deduplicates_and_orders_by_name(self, db_session):
        repo = SystemRepository()
        system = SystemFactory(db_session)
        gm = UserFactory(db_session, name="ZZZ Repeat GM")
        other_gm = UserFactory(db_session, name="AAA Other GM")
        GameFactory(db_session, system_id=system.id, gm_id=gm.id, status="open")
        GameFactory(db_session, system_id=system.id, gm_id=gm.id, status="closed")
        GameFactory(db_session, system_id=system.id, gm_id=other_gm.id, status="archived")

        history = repo.get_gm_history(system.id)

        assert [u.id for u in history] == [other_gm.id, gm.id]

    def test_get_gm_history_empty_for_unrelated_system(self, db_session):
        repo = SystemRepository()
        system = SystemFactory(db_session)
        other_system = SystemFactory(db_session)
        gm = UserFactory(db_session)
        GameFactory(db_session, system_id=other_system.id, gm_id=gm.id, status="open")

        assert repo.get_gm_history(system.id) == []

    def test_get_gm_history_excludes_placeholder_user(self, db_session):
        repo = SystemRepository()
        system = SystemFactory(db_session)
        gm = UserFactory(db_session, name="AAA Real GM")
        placeholder = UserFactory(db_session, name="Inconnu")
        GameFactory(db_session, system_id=system.id, gm_id=gm.id, status="open")
        GameFactory(db_session, system_id=system.id, gm_id=placeholder.id, status="open")

        history = repo.get_gm_history(system.id)

        assert [u.id for u in history] == [gm.id]

    def test_get_gm_stats_tallies_by_type_and_sessions(self, db_session):
        repo = SystemRepository()
        system = SystemFactory(db_session)
        gm = UserFactory(db_session)
        os_game = GameFactory(
            db_session, system_id=system.id, gm_id=gm.id, type="oneshot", status="open"
        )
        campaign_game = GameFactory(
            db_session, system_id=system.id, gm_id=gm.id, type="campaign", status="closed"
        )
        GameSessionFactory(
            db_session,
            game_id=os_game.id,
            start=datetime(2025, 9, 1, 20, 0),
            end=datetime(2025, 9, 1, 23, 0),
        )
        GameSessionFactory(
            db_session,
            game_id=campaign_game.id,
            start=datetime(2025, 9, 8, 20, 0),
            end=datetime(2025, 9, 8, 23, 0),
        )
        GameSessionFactory(
            db_session,
            game_id=campaign_game.id,
            start=datetime(2025, 9, 15, 20, 0),
            end=datetime(2025, 9, 15, 23, 0),
        )

        stats = repo.get_gm_stats(gm.id, system.id)

        assert stats == {"oneshots": 1, "campaigns": 1, "sessions": 3}

    def test_get_gm_stats_excludes_drafts_and_other_systems(self, db_session):
        repo = SystemRepository()
        system = SystemFactory(db_session)
        other_system = SystemFactory(db_session)
        gm = UserFactory(db_session)
        GameFactory(db_session, system_id=system.id, gm_id=gm.id, status="draft")
        GameFactory(db_session, system_id=other_system.id, gm_id=gm.id, status="open")

        stats = repo.get_gm_stats(gm.id, system.id)

        assert stats == {"oneshots": 0, "campaigns": 0, "sessions": 0}

    def test_get_gm_stats_no_history_returns_zeros(self, db_session):
        repo = SystemRepository()
        system = SystemFactory(db_session)
        gm = UserFactory(db_session)

        assert repo.get_gm_stats(gm.id, system.id) == {
            "oneshots": 0,
            "campaigns": 0,
            "sessions": 0,
        }

    def test_a_game_counts_once_a_session_was_played(self, db_session):
        repo = SystemRepository()
        system = SystemFactory(db_session)
        gm = UserFactory(db_session)
        GameFactory(db_session, system_id=system.id, gm_id=gm.id, type="oneshot", status="open")
        later = GameFactory(
            db_session, system_id=system.id, gm_id=gm.id, type="campaign", status="open"
        )
        GameSessionFactory(
            db_session,
            game_id=later.id,
            start=datetime(2099, 9, 1, 20, 0),
            end=datetime(2099, 9, 1, 23, 0),
        )

        assert repo.get_gm_stats(gm.id, system.id) == {
            "oneshots": 0,
            "campaigns": 0,
            "sessions": 0,
        }

    def test_get_gm_stats_counts_played_sessions_only(self, db_session):
        repo = SystemRepository()
        system = SystemFactory(db_session)
        gm = UserFactory(db_session)
        game = GameFactory(
            db_session, system_id=system.id, gm_id=gm.id, type="campaign", status="open"
        )
        GameSessionFactory(
            db_session,
            game_id=game.id,
            start=datetime(2025, 9, 1, 20, 0),
            end=datetime(2025, 9, 1, 23, 0),
        )
        GameSessionFactory(
            db_session,
            game_id=game.id,
            start=datetime(2099, 9, 1, 20, 0),
            end=datetime(2099, 9, 1, 23, 0),
        )

        assert repo.get_gm_stats(gm.id, system.id)["sessions"] == 1

    def test_get_gm_stats_excludes_given_game(self, db_session):
        repo = SystemRepository()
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

        stats = repo.get_gm_stats(gm.id, system.id, exclude_game_id=game.id)

        assert stats == {"oneshots": 0, "campaigns": 0, "sessions": 0}

    def test_get_players_stats_tallies_each_player(self, db_session):
        repo = SystemRepository()
        system = SystemFactory(db_session)
        veteran = UserFactory(db_session)
        newcomer = UserFactory(db_session)
        gm = UserFactory(db_session)
        oneshot = GameFactory(
            db_session, system_id=system.id, gm_id=gm.id, type="oneshot", status="open"
        )
        campaign = GameFactory(
            db_session, system_id=system.id, gm_id=gm.id, type="campaign", status="closed"
        )
        oneshot.players.append(veteran)
        campaign.players.append(veteran)
        db_session.flush()
        GameSessionFactory(
            db_session,
            game_id=campaign.id,
            start=datetime(2025, 9, 1, 20, 0),
            end=datetime(2025, 9, 1, 23, 0),
        )

        stats = repo.get_players_stats([veteran.id, newcomer.id], system.id)

        # The one-shot has no session played yet: no experience.
        assert stats == {
            veteran.id: {"oneshots": 0, "campaigns": 1, "sessions": 1},
            newcomer.id: {"oneshots": 0, "campaigns": 0, "sessions": 0},
        }

    def test_get_players_stats_excludes_drafts_other_systems_and_given_game(self, db_session):
        repo = SystemRepository()
        system = SystemFactory(db_session)
        other_system = SystemFactory(db_session)
        player = UserFactory(db_session)
        gm = UserFactory(db_session)
        draft_game = GameFactory(db_session, system_id=system.id, gm_id=gm.id, status="draft")
        other_game = GameFactory(db_session, system_id=other_system.id, gm_id=gm.id, status="open")
        current = GameFactory(db_session, system_id=system.id, gm_id=gm.id, status="open")
        for game in (draft_game, other_game, current):
            game.players.append(player)
        db_session.flush()

        stats = repo.get_players_stats([player.id], system.id, exclude_game_id=current.id)

        assert stats == {player.id: {"oneshots": 0, "campaigns": 0, "sessions": 0}}

    def test_get_players_stats_empty_list(self, db_session):
        repo = SystemRepository()
        system = SystemFactory(db_session)

        assert repo.get_players_stats([], system.id) == {}

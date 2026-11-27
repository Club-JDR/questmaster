"""Tests for ProfileService: a member's profile as another member sees it."""

from datetime import datetime, timedelta

import pytest

from core.exceptions import NotFoundError
from core.extensions import cache
from core.models import UserSystemInterest
from core.services.profile import ProfileService
from tests.factories import GameFactory, GameSessionFactory, UserFactory

PAST = datetime(2025, 9, 1, 20, 0)


@pytest.fixture(autouse=True)
def _fresh_stats():
    cache.clear()


def _played(db_session, gm, *players, status="open"):
    game = GameFactory(db_session, gm_id=gm.id, status=status)
    game.players.extend(players)
    GameSessionFactory(db_session, game_id=game.id, start=PAST, end=PAST + timedelta(hours=3))
    db_session.flush()
    return game


class TestProfile:
    def test_current_games_by_role_and_no_draft(self, db_session, default_system):
        gm, alice = UserFactory(db_session), UserFactory(db_session)
        current = _played(db_session, gm, alice)
        _played(db_session, gm, alice, status="archived")
        GameFactory(db_session, gm_id=gm.id, status="draft")

        profile = ProfileService().get(gm.id, alice.id, "all")

        assert [g.id for g in profile["games"]["gm"]] == [current.id]
        assert profile["games"]["player"] == []
        played = ProfileService().get(alice.id, gm.id, "all")
        assert [g.id for g in played["games"]["player"]] == [current.id]

    def test_availability_is_the_members_own(self, db_session, default_system):
        member, other = UserFactory(db_session), UserFactory(db_session)
        member.player_preferences = {
            "ambiences": ["epic"],
            "availability": [{"weekday": 2, "start": "20:30", "end": "00:00"}],
        }
        db_session.add(
            UserSystemInterest(
                user_id=member.id, system_id=default_system.id, role="gm", note="Envie"
            )
        )
        db_session.flush()

        seen = ProfileService().get(member.id, other.id, "all")["interests"]
        own = ProfileService().get(member.id, member.id, "all")["interests"]

        assert seen["availability"] is None
        assert own["availability"] == [{"weekday": 2, "start": "20:30", "end": "00:00"}]
        assert seen["ambiences"] == ["epic"]
        assert seen["systems"]["gm"] == [
            {"id": default_system.id, "name": default_system.name, "note": "Envie"}
        ]

    def test_what_the_viewer_shares_with_the_member(self, db_session, default_system):
        gm, alice, stranger = (UserFactory(db_session) for _ in range(3))
        game = _played(db_session, gm, alice)

        together = ProfileService().get(gm.id, alice.id, "all")["together"]

        assert together["games"] == 1 and together["sessions"] == 1
        assert [g.id for g in together["shared_games"]] == [game.id]
        assert ProfileService().get(gm.id, stranger.id, "all")["together"]["games"] == 0
        assert ProfileService().get(gm.id, gm.id, "all")["together"] is None

    def test_network_links_by_kind(self, db_session, default_system):
        gm, alice, bob = (UserFactory(db_session, name=n) for n in ("Gaby", "Alice", "Bob"))
        _played(db_session, gm, alice, bob)

        links = ProfileService().get(alice.id, bob.id, "all")["stats"]["network"]["links"]

        by_id = {link["id"]: link for link in links}
        assert by_id[gm.id] | {"name": "Gaby"} == by_id[gm.id]
        assert (by_id[gm.id]["gm"], by_id[gm.id]["mine"], by_id[gm.id]["mate"]) == (1, 0, 0)
        assert (by_id[bob.id]["gm"], by_id[bob.id]["mate"]) == (0, 1)
        gm_links = ProfileService().get(gm.id, bob.id, "all")["stats"]["network"]["links"]
        assert {link["id"]: link["mine"] for link in gm_links} == {alice.id: 1, bob.id: 1}

    def test_an_unknown_member(self, db_session, regular_user):
        with pytest.raises(NotFoundError):
            ProfileService().get("99999999999999999", regular_user.id, "all")

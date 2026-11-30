"""Tests for the club's relationship graph (StatsService.get_club_network)."""

from datetime import datetime

import pytest

from config.constants import FORMER_MEMBER_ID
from core.models import User
from core.services.stats import StatsService
from tests.factories import GameFactory, UserFactory


@pytest.fixture(autouse=True)
def _fresh_club_cache(test_app):
    """The graph is cached with the club stats in the shared Redis: start each test clean."""
    StatsService.invalidate_club()
    yield
    StatsService.invalidate_club()


def _game(db_session, system, gm, players, *, type="oneshot", status="open"):
    game = GameFactory(db_session, type=type, status=status, gm_id=gm.id, system_id=system.id)
    game.players.extend(players)
    db_session.flush()
    return game


def _graph(*users) -> tuple[dict, dict]:
    """The graph restricted to some users: their nodes by id, and links by id pair.

    The test database holds other games, so only the test's own members are looked at.
    """
    graph = StatsService().get_club_network()
    ids = {user.id for user in users}
    members = graph["members"]
    nodes = {m["id"]: m for m in members if m["id"] in ids}
    links = {}
    for a, b, a_ran, b_ran, mates, campaign in graph["links"]:
        pair = (members[a]["id"], members[b]["id"])
        if set(pair) <= ids:
            links[pair] = (a_ran, b_ran, mates, campaign)
    return nodes, links


def _tie(links: dict, one: User, other: User) -> tuple | None:
    """A pair's counts from ``one``'s side: (one ran, other ran, mates, campaign)."""
    if (one.id, other.id) in links:
        return links[(one.id, other.id)]
    if (other.id, one.id) in links:
        a_ran, b_ran, mates, campaign = links[(other.id, one.id)]
        return b_ran, a_ran, mates, campaign
    return None


class TestClubNetwork:
    def test_counts_gm_and_table_mate_ties(self, db_session, default_system):
        gm, ann, bob = (UserFactory(db_session) for _ in range(3))
        _game(db_session, default_system, gm, [ann, bob])
        _game(db_session, default_system, gm, [ann], type="campaign")
        _game(db_session, default_system, ann, [bob])

        nodes, links = _graph(gm, ann, bob)

        assert _tie(links, gm, ann) == (2, 0, 0, 1)
        assert _tie(links, gm, bob) == (1, 0, 0, 0)
        assert _tie(links, ann, bob) == (1, 0, 1, 0)
        assert {uid: n["games"] for uid, n in nodes.items()} == {gm.id: 2, ann.id: 3, bob.id: 2}

    def test_links_point_at_members_in_order(self, db_session, default_system):
        gm, ann = UserFactory(db_session), UserFactory(db_session)
        _game(db_session, default_system, gm, [ann])

        graph = StatsService().get_club_network()

        names = [m["name"] for m in graph["members"]]
        assert names == sorted(names)
        assert all(a < b < len(graph["members"]) for a, b, *_ in graph["links"])

    def test_drafts_count_for_nothing(self, db_session, default_system):
        gm, ann = UserFactory(db_session), UserFactory(db_session)
        _game(db_session, default_system, gm, [ann], status="draft")

        nodes, links = _graph(gm, ann)

        assert nodes == {} and links == {}

    def test_former_members_are_left_out(self, db_session, default_system):
        gm, ann, gone = (UserFactory(db_session) for _ in range(3))
        gone.not_player_as_of = datetime(2026, 1, 1)
        _game(db_session, default_system, gm, [ann, gone])

        nodes, links = _graph(gm, ann, gone)

        assert set(nodes) == {gm.id, ann.id}
        # A link's pair comes in member order (by name), not by id: compare unordered.
        assert {frozenset(pair) for pair in links} == {frozenset((gm.id, ann.id))}
        assert all(
            m["id"] != FORMER_MEMBER_ID for m in StatsService().get_club_network()["members"]
        )

    def test_a_gm_registered_on_their_own_game_counts_once(self, db_session, default_system):
        gm, ann = UserFactory(db_session), UserFactory(db_session)
        _game(db_session, default_system, gm, [gm, ann])

        nodes, links = _graph(gm, ann)

        assert _tie(links, gm, ann) == (1, 0, 0, 0)
        assert nodes[gm.id]["games"] == 1

    def test_a_game_with_no_table_mate_makes_no_node(self, db_session, default_system):
        alone = UserFactory(db_session)
        _game(db_session, default_system, alone, [])

        nodes, _ = _graph(alone)

        assert nodes == {}

    def test_cached_until_the_club_stats_are_dropped(self, db_session, default_system):
        gm, ann, bob = (UserFactory(db_session) for _ in range(3))
        game = _game(db_session, default_system, gm, [ann])
        _graph(gm, ann, bob)

        game.players.append(bob)
        db_session.flush()
        assert _tie(_graph(gm, ann, bob)[1], gm, bob) is None

        StatsService.invalidate_club()
        assert _tie(_graph(gm, ann, bob)[1], gm, bob) == (1, 0, 0, 0)

    def test_two_queries_whatever_the_size(self, db_session, default_system, count_queries):
        gm = UserFactory(db_session)
        for _ in range(3):
            _game(db_session, default_system, gm, [UserFactory(db_session) for _ in range(4)])

        with count_queries() as statements:
            StatsService().get_club_network()

        assert len(statements) == 2

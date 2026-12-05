"""N+1 guards: a list endpoint costs the same queries for 1 game as for 5.

Each game gets its own GM, system, VTT, players, session and history entry, so
a relation read per game (lazy load) shows up as extra queries.
"""

from datetime import datetime
from unittest.mock import patch
from uuid import uuid4

import pytest

from core.models import User
from core.models.user import ProfileLookup, restore_profile_lookups, set_profile_lookup
from core.services.stats import StatsService
from tests.constants import TEST_ADMIN_USER_ID
from tests.factories import (
    GameEventFactory,
    GameFactory,
    GameSessionFactory,
    SystemFactory,
    UserFactory,
    VttFactory,
)

# Far in the future, so the calendar range only holds the games made here.
_FIRST_DAY = datetime(2041, 3, 1, 20, 0)


def _add_games(db_session, tag: str, count: int, *, gm_id: str | None = None) -> None:
    """Add ``count`` games named after ``tag``, each with its own relations.

    Profile lookups are off meanwhile: loading the caller outside a request would
    otherwise call Discord whenever an earlier test cleared its profile from Redis.
    """
    lookups = set_profile_lookup(ProfileLookup.OFF)
    try:
        _add_games_with_lookups_off(db_session, tag, count, gm_id=gm_id)
    finally:
        restore_profile_lookups(lookups)


def _add_games_with_lookups_off(db_session, tag: str, count: int, *, gm_id: str | None) -> None:
    """Add the games of ``_add_games``."""
    for _ in range(count):
        game = GameFactory(
            db_session,
            name=f"{tag} {uuid4().hex[:6]}",
            gm_id=gm_id or UserFactory(db_session).id,
            system_id=SystemFactory(db_session).id,
            vtt_id=VttFactory(db_session).id,
            status="open",
            date=_FIRST_DAY,
        )
        game.players.extend([UserFactory(db_session), UserFactory(db_session)])
        if gm_id is None:
            # The caller plays in it too, for "/users/me/games/".
            game.players.append(db_session.get(User, TEST_ADMIN_USER_ID))
        GameSessionFactory(
            db_session, game_id=game.id, start=_FIRST_DAY, end=_FIRST_DAY.replace(hour=23)
        )
        GameEventFactory(db_session, game_id=game.id, user_id=game.gm_id)
    db_session.commit()


def _query_count(client, count_queries, url: str, headers: dict) -> int:
    """Count the queries of a request, after a first one warmed the caches.

    The warm-up absorbs what does not depend on the games listed: role and
    setting lookups, and the reload of the caller after the test's commit.
    """
    assert client.get(url, headers=headers).status_code == 200
    with count_queries() as statements:
        response = client.get(url, headers=headers)
    assert response.status_code == 200, response.get_data(as_text=True)
    return len(statements)


@pytest.mark.parametrize(
    ("url", "as_gm"),
    [
        ("/api/v1/games/?name={tag}", False),
        ("/api/v1/users/me/games/?per_page=100", False),
        ("/api/v1/users/me/games/gm/?per_page=100&status=open", True),
        ("/api/v1/admin/games/?search={tag}", False),
        (f"/api/v1/users/{TEST_ADMIN_USER_ID}/games/", True),
        ("/api/v1/calendar/events/?start=2041-03-01&end=2041-03-02", False),
        ("/api/v1/dashboard/open-games/", False),
    ],
)
def test_list_queries_do_not_grow_with_games(admin_api, db_session, count_queries, url, as_gm):
    """Five games cost the same queries as one: relations are eager-loaded."""
    client, headers = admin_api
    tag = f"Queries {uuid4().hex[:8]}"
    url = url.format(tag=tag)
    gm_id = TEST_ADMIN_USER_ID if as_gm else None

    _add_games(db_session, tag, 1, gm_id=gm_id)
    with_one = _query_count(client, count_queries, url, headers)

    _add_games(db_session, tag, 4, gm_id=gm_id)
    with_five = _query_count(client, count_queries, url, headers)

    assert with_five == with_one


def _club_stats_query_count(client, count_queries, db_session) -> int:
    """Count the queries of an uncached club stats request with freshly loaded users."""
    assert client.get("/api/v1/stats/").status_code == 200  # warms settings lookups
    StatsService.invalidate_club()
    # Evicted, so the request loads every player again (``User.init_on_load``).
    db_session.expunge_all()
    with count_queries() as statements:
        response = client.get("/api/v1/stats/")
    assert response.status_code == 200, response.get_data(as_text=True)
    return len(statements)


def test_club_stats_never_call_discord_and_do_not_grow_with_players(
    api_client, db_session, count_queries
):
    """The stats load every player: none may cost a Discord call or a query of its own."""
    tag = f"Stats {uuid4().hex[:8]}"
    with patch("core.models.user.get_bot") as mock_get_bot:
        _add_games(db_session, tag, 1)
        with_one = _club_stats_query_count(api_client, count_queries, db_session)

        _add_games(db_session, tag, 4)
        with_five = _club_stats_query_count(api_client, count_queries, db_session)

    assert with_five == with_one
    mock_get_bot.return_value.get_user.assert_not_called()

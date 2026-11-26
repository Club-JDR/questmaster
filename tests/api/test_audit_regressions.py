"""Findings of the pre-2.0 audit, at the HTTP level."""

import pytest

from qm.api.auth import _safe_next
from tests.api.conftest import make_jwt_token
from tests.constants import TEST_GM_USER_ID, TEST_REGULAR_USER_ID
from tests.factories import GameEventFactory, GameFactory


@pytest.fixture
def draft(db_session, mock_discord_lookups):
    game = GameFactory(db_session, status="draft", gm_id=TEST_GM_USER_ID, open_to_viewers=True)
    db_session.commit()
    return game


@pytest.fixture
def gm(test_app):
    return {"Authorization": f"Bearer {make_jwt_token(test_app, TEST_GM_USER_ID, is_gm=True)}"}


@pytest.mark.parametrize(
    "target", ["//evil.com", "/\\evil.com", "/\t/evil.com", "/\n/evil.com", "https://evil.com", ""]
)
def test_the_login_only_leads_back_to_the_app(target):
    assert _safe_next(target) == "/"


def test_the_login_keeps_a_local_page():
    assert _safe_next("/annonces/?name=été") == "/annonces/?name=été"


@pytest.mark.parametrize(
    ("method", "path"),
    [("get", ""), ("get", "sessions/"), ("post", "follow/"), ("post", "unfollow/")],
)
def test_a_draft_is_its_gm_s(api_client, draft, gm, auth_headers_user, method, path):
    url = f"/api/v1/games/{draft.slug}/{path}"
    assert getattr(api_client, method)(url, headers=auth_headers_user).status_code == 404
    assert getattr(api_client, method)(url, headers=gm).status_code != 404


@pytest.mark.parametrize("path", ["/api/v1/games/", "/api/v1/users/me/games/"])
def test_drafts_are_listed_by_live_roles_not_the_token_s(api_client, test_app, draft, path):
    stale = make_jwt_token(test_app, TEST_REGULAR_USER_ID, is_admin=True)
    response = api_client.get(f"{path}?status=draft", headers={"Authorization": f"Bearer {stale}"})
    assert response.get_json()["items"] == []


@pytest.mark.parametrize(
    "query",
    [
        "status=bogus",
        "type=bogus",
        "page=999999999999999999999",
        "system_id=99999999999999",
        "name=%00",
    ],
)
def test_a_value_the_database_refuses_is_a_400(api_client, db_session, query):
    assert api_client.get(f"/api/v1/games/?{query}").status_code == 400


def test_an_unknown_system_is_a_409(api_client, draft, gm):
    response = api_client.patch(
        f"/api/v1/games/{draft.slug}/", json={"system_id": 99999999}, headers=gm
    )
    assert (response.status_code, response.get_json()["code"]) == (409, "CONFLICT")


def test_a_draft_with_players_can_be_deleted(api_client, db_session, draft, gm, regular_user):
    draft.players.append(regular_user)
    db_session.commit()
    url = f"/api/v1/games/{draft.slug}/"
    assert api_client.delete(url, headers=gm).status_code == 204


@pytest.mark.parametrize("status", ["open", "closed", "archived"])
def test_only_a_draft_can_be_deleted(api_client, db_session, draft, gm, status):
    draft.status = status
    db_session.commit()
    response = api_client.delete(f"/api/v1/games/{draft.slug}/", headers=gm)
    assert (response.status_code, response.get_json()["code"]) == (400, "INVALID_STATUS")


@pytest.mark.parametrize(
    "path",
    [
        "stats/?year=0&month=1",
        "stats/?year=-5&month=1",
        "stats/?year=1&month=1",
        "stats/?year=99999&month=1",
        "stats/?year=9999&month=12",
        "calendar/events/?start=99999999999999999999&end=2026-01-01",
        "calendar/events/?start=2026-01-01&end=9999-12-31T23:00:00-05:00",
        "calendar/events/?start=0001-01-01T00:00:00%2B05:00&end=2026-01-01",
    ],
)
def test_an_out_of_range_date_is_a_400(api_client, db_session, path):
    assert api_client.get(f"/api/v1/{path}").status_code == 400


@pytest.mark.parametrize(
    "body",
    [
        {"party_size": 100},
        {"party_size": 2_000_000_000},
        {"session_length": 0},
        {"session_length": 0.04},
        {"session_length": 24.5},
    ],
)
@pytest.mark.parametrize("admin", [False, True])
def test_seats_and_hours_are_bounded(api_client, draft, gm, auth_headers_admin, body, admin):
    path = f"admin/games/{draft.id}/" if admin else f"games/{draft.slug}/"
    headers = auth_headers_admin if admin else gm
    response = api_client.patch(f"/api/v1/{path}", json=body, headers=headers)
    assert response.status_code == 400
    assert list(body)[0] in response.get_data(as_text=True)


@pytest.mark.parametrize("hours", [0.5, 10, 24])
def test_every_accepted_session_length_is_stored(api_client, db_session, draft, gm, hours):
    response = api_client.patch(
        f"/api/v1/games/{draft.slug}/", json={"session_length": hours}, headers=gm
    )
    assert response.status_code == 200
    db_session.refresh(draft)
    assert float(draft.session_length) == hours


def test_a_game_s_activity_is_only_its_gm_s(
    api_client, db_session, regular_user, player_headers, gm
):
    """A report stays between the reporter and the admins: no member reads the log."""
    game = GameFactory(db_session, status="open", gm_id=TEST_GM_USER_ID)
    game.players.append(regular_user)
    GameEventFactory(db_session, game_id=game.id, action="alert", description="Un signalement")
    db_session.commit()

    detail = api_client.get(f"/api/v1/games/{game.slug}/", headers=player_headers).get_json()
    mine = api_client.get("/api/v1/users/me/games/", headers=player_headers).get_json()
    assert "events" not in detail
    assert all("events" not in item for item in mine["items"])
    events = api_client.get(f"/api/v1/games/{game.slug}/events/", headers=player_headers)
    assert events.status_code == 403
    gm_events = api_client.get(f"/api/v1/games/{game.slug}/events/", headers=gm)
    assert [e["action"] for e in gm_events.get_json()] == ["alert"]


PUBLIC_USER = {"id", "name", "avatar"}
DISCORD_IDS = ("channel", "msg_id", "role")


@pytest.fixture
def published(db_session, regular_user, mock_discord_lookups):
    """An open game with its Discord resources, the regular user among its players."""
    game = GameFactory(
        db_session,
        status="open",
        gm_id=TEST_GM_USER_ID,
        channel="1180000000000000001",
        msg_id="1180000000000000002",
        role="1180000000000000003",
    )
    game.players.append(regular_user)
    db_session.commit()
    return game


def test_a_game_s_discord_ids_are_its_gm_s(api_client, published, player_headers, gm):
    """Anonymous visitors and players get no Discord ids: players get the channel's link."""
    slug = published.slug
    anonymous = api_client.get(f"/api/v1/games/{slug}/page/").get_json()
    player_page = api_client.get(f"/api/v1/games/{slug}/page/", headers=player_headers).get_json()
    player_detail = api_client.get(f"/api/v1/games/{slug}/", headers=player_headers).get_json()
    cards = api_client.get("/api/v1/games/?status=open", headers=gm).get_json()["items"]
    mine = api_client.get("/api/v1/users/me/games/", headers=player_headers).get_json()["items"]

    for data in (anonymous, player_page, player_detail, *cards, *mine):
        assert [data[key] for key in DISCORD_IDS] == [None, None, None]
    assert player_page["channel_url"].endswith("/1180000000000000001")
    gm_page = api_client.get(f"/api/v1/games/{slug}/page/", headers=gm).get_json()
    gm_detail = api_client.get(f"/api/v1/games/{slug}/", headers=gm).get_json()
    assert gm_page["channel"] == gm_detail["channel"] == "1180000000000000001"


def test_members_see_each_other_s_public_fields(api_client, published, player_headers, admin_api):
    """Posting right, inactivity date and username stay with the user and the admins."""
    detail = api_client.get(f"/api/v1/games/{published.slug}/", headers=player_headers).get_json()
    assert set(detail["gm"]) == PUBLIC_USER
    assert all(set(player) == PUBLIC_USER for player in detail["players"])

    other = api_client.get(f"/api/v1/users/{TEST_GM_USER_ID}/", headers=player_headers)
    themselves = api_client.get(f"/api/v1/users/{TEST_REGULAR_USER_ID}/", headers=player_headers)
    assert set(other.get_json()) == PUBLIC_USER
    assert "can_post_games" in themselves.get_json()

    client, headers = admin_api
    edited = client.get(f"/api/v1/admin/games/{published.id}/", headers=headers).get_json()
    assert "username" in edited["gm"]
    assert all("can_post_games" in player for player in edited["players"])

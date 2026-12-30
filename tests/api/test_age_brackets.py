"""API tests of the age brackets: one's own, the staff's, and the profile's."""

import pytest

from core.permissions import MEMBER_WELCOME
from core.services.permission import PermissionService
from tests.factories import UserFactory

MINE = "/api/v1/users/me/age-bracket/"


@pytest.fixture
def ada(db_session):
    user = UserFactory(db_session, name="Ada")
    db_session.commit()
    return user


def _url(user, page="age-bracket"):
    return f"/api/v1/users/{user.id}/{page}/"


def test_anonymous_is_refused(api_client, ada):
    assert api_client.get(MINE).status_code == 403
    assert api_client.put(_url(ada), json={"bracket": "18+"}).status_code == 403


def test_a_member_gives_and_shows_their_own(api_client, player_headers):
    body = {"bracket": "25-34", "shown": True}
    response = api_client.put(MINE, json=body, headers=player_headers)

    assert response.status_code == 200
    assert response.get_json()["bracket"] == "25-34"
    assert api_client.get(MINE, headers=player_headers).get_json()["shown"] is True


def test_saying_one_is_a_minor_waits_for_the_admins(api_client, player_headers):
    body = {"bracket": "15-17", "shown": False}
    answer = api_client.put(MINE, json=body, headers=player_headers).get_json()
    assert (answer["bracket"], answer["pending"]) == (None, True)

    again = api_client.put(MINE, json=body, headers=player_headers)
    assert again.status_code == 403
    assert again.get_json()["code"] == "AGE_BRACKET_PENDING"


def test_a_bracket_is_given_by_the_staff_only(api_client, player_headers, ada):
    assert api_client.get(_url(ada), headers=player_headers).status_code == 403
    response = api_client.put(_url(ada), json={"bracket": "18+"}, headers=player_headers)
    assert response.status_code == 403


def test_a_host_gives_one(api_client, player_headers, regular_user, ada):
    PermissionService().grant(MEMBER_WELCOME, "user", regular_user.id)

    response = api_client.put(_url(ada), json={"bracket": "15-17"}, headers=player_headers)
    assert response.status_code == 200
    assert response.get_json()["bracket"] == "15-17"
    refused = api_client.put(_url(ada), json={"bracket": "12-14"}, headers=player_headers)
    assert refused.status_code == 400
    own = api_client.put(_url(regular_user), json={"bracket": "18+"}, headers=player_headers)
    assert own.get_json()["code"] == "OWN_AGE_BRACKET"


def test_the_profile_keeps_it_private(api_client, player_headers, ada, db_session):
    ada.age_bracket = "35-44"
    db_session.commit()
    profile = _url(ada, "profile")
    assert api_client.get(profile, headers=player_headers).get_json()["age"] is None

    ada.age_bracket_shown = True
    db_session.commit()
    age = api_client.get(profile, headers=player_headers).get_json()["age"]
    assert age["bracket"] == "35-44"


def test_an_admin_sees_a_private_one(admin_api, api_client, auth_headers_admin, ada, db_session):
    ada.age_bracket = "15-17"
    db_session.commit()
    profile = api_client.get(_url(ada, "profile"), headers=auth_headers_admin).get_json()
    assert profile["age"] == {"bracket": "15-17", "shown": False, "set_at": None, "pending": False}


def test_the_club_stats_leave_them_out(api_client):
    overview = api_client.get("/api/v1/stats/").get_json()["overview"]
    assert not {"ages", "genders", "experiences"} & set(overview)

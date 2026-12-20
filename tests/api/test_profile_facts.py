"""API tests of the gender and experience a member gives on their profile."""

from tests.factories import UserFactory

MINE = "/api/v1/users/me/profile-facts/"
BODY = {"gender": "woman", "gender_shown": False, "experience": 3, "experience_shown": True}


def test_anonymous_is_refused(api_client):
    assert api_client.get(MINE).status_code == 403
    assert api_client.put(MINE, json=BODY).status_code == 403


def test_a_member_gives_theirs(api_client, player_headers):
    response = api_client.put(MINE, json=BODY, headers=player_headers)
    assert (response.status_code, response.get_json()) == (200, BODY)
    assert api_client.get(MINE, headers=player_headers).get_json() == BODY


def test_an_unknown_answer_is_refused(api_client, player_headers):
    for wrong in ({"gender": "x"}, {"experience": 9}, {"experience": "3"}, {"gender_shown": None}):
        response = api_client.put(MINE, json={**BODY, **wrong}, headers=player_headers)
        assert response.status_code == 400


def test_the_profile_gives_the_shown_ones_only_even_to_an_admin(
    admin_api, api_client, auth_headers_admin, db_session
):
    ada = UserFactory(db_session, name="Ada")
    ada.gender, ada.experience, ada.experience_shown = "woman", 3, True
    db_session.commit()

    profile = api_client.get(f"/api/v1/users/{ada.id}/profile/", headers=auth_headers_admin)
    assert profile.get_json()["facts"] == {**BODY, "gender": None}

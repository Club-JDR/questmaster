"""Admin view-as on the API's browser sessions (``/auth/view-as/``)."""

from unittest.mock import patch

import pytest

from core.exceptions import DiscordAPIError
from core.models import ApiRefreshToken
from core.services.api_auth import ApiAuthService, hash_token
from qm.api.auth import decode_token, refresh_cookie_name
from tests.api.conftest import make_jwt_token
from tests.constants import TEST_ADMIN_USER_ID, TEST_REGULAR_USER_ID

START_PATH = f"/api/v1/auth/view-as/{TEST_REGULAR_USER_ID}/"
STOP_PATH = "/api/v1/auth/view-as/stop/"
REFRESH_PATH = "/api/v1/auth/refresh/"


@pytest.fixture
def origin(test_app):
    return {"Origin": test_app.config["API_TRUSTED_ORIGINS"][0]}


@pytest.fixture
def cookie_name(test_app):
    with test_app.test_request_context():
        return refresh_cookie_name()


@pytest.fixture
def admin_session(test_app, api_client, db_session, mock_discord_lookups, admin_user, cookie_name):
    """The admin's browser session: refresh cookie set, and access token headers."""
    issued = ApiAuthService().open_session_for(admin_user)
    api_client.set_cookie(cookie_name, issued.token, path="/api/v1/auth/")
    headers = {"Authorization": f"Bearer {make_jwt_token(test_app, TEST_ADMIN_USER_ID)}"}
    return issued, headers


def _cookie_value(response, name):
    for header in response.headers.getlist("Set-Cookie"):
        if header.startswith(f"{name}="):
            return header.split(";", 1)[0].split("=", 1)[1]
    return None


def _claims(test_app, response):
    with test_app.app_context():
        return decode_token(response.get_json()["access_token"])


def _start(api_client, admin_session, origin, cookie_name):
    _issued, headers = admin_session
    response = api_client.post(START_PATH, headers={**headers, **origin})
    assert response.status_code == 200, response.get_json()
    api_client.set_cookie(cookie_name, _cookie_value(response, cookie_name), path="/api/v1/auth/")
    return response


def test_users_me_outside_a_view_as(api_client, auth_headers_user, mock_discord_lookups):
    body = api_client.get("/api/v1/users/me/", headers=auth_headers_user).get_json()
    assert body["impersonator"] is None


class TestStart:
    def test_opens_a_session_as_the_member_naming_the_admin(
        self, test_app, api_client, admin_session, origin, cookie_name, db_session
    ):
        issued, _headers = admin_session
        response = _start(api_client, admin_session, origin, cookie_name)

        claims = _claims(test_app, response)
        assert claims["sub"] == TEST_REGULAR_USER_ID
        assert claims["is_admin"] is False
        assert claims["act"]["sub"] == TEST_ADMIN_USER_ID
        # The admin's own session is over.
        old = (
            db_session.query(ApiRefreshToken).filter_by(token_hash=hash_token(issued.token)).one()
        )
        assert old.revoked_at is not None
        new = (
            db_session.query(ApiRefreshToken)
            .filter_by(token_hash=hash_token(_cookie_value(response, cookie_name)))
            .one()
        )
        assert (new.user_id, new.impersonator_id) == (TEST_REGULAR_USER_ID, TEST_ADMIN_USER_ID)

    def test_users_me_names_the_admin(
        self, test_app, api_client, admin_session, origin, cookie_name
    ):
        token = _start(api_client, admin_session, origin, cookie_name).get_json()["access_token"]
        me = api_client.get("/api/v1/users/me/", headers={"Authorization": f"Bearer {token}"})
        body = me.get_json()
        assert body["id"] == TEST_REGULAR_USER_ID
        assert body["impersonator"]["id"] == TEST_ADMIN_USER_ID
        assert body["impersonator"]["name"]

    def test_refresh_keeps_the_view_as(
        self, test_app, api_client, admin_session, origin, cookie_name
    ):
        _start(api_client, admin_session, origin, cookie_name)
        response = api_client.post(REFRESH_PATH, headers=origin)
        assert response.status_code == 200
        assert _claims(test_app, response)["act"]["sub"] == TEST_ADMIN_USER_ID

    def test_refresh_ends_it_once_the_admin_loses_the_role(
        self, test_app, api_client, admin_session, origin, cookie_name, mock_discord_lookups
    ):
        _start(api_client, admin_session, origin, cookie_name)
        mock_discord_lookups[TEST_ADMIN_USER_ID] = [test_app.config["DISCORD_PLAYER_ROLE_ID"]]
        response = api_client.post(REFRESH_PATH, headers=origin)
        assert response.status_code == 403
        assert response.get_json()["code"] == "NOT_AN_ADMIN"

    def test_nested_view_as_is_refused(
        self, test_app, api_client, admin_session, origin, cookie_name
    ):
        _start(api_client, admin_session, origin, cookie_name)
        # Even holding an admin access token, the cookie is a view-as session.
        _issued, headers = admin_session
        response = api_client.post(START_PATH, headers={**headers, **origin})
        assert response.status_code == 403  # the cookie is the member's, not the admin's

    def test_self_is_refused(self, api_client, admin_session, origin):
        _issued, headers = admin_session
        response = api_client.post(
            f"/api/v1/auth/view-as/{TEST_ADMIN_USER_ID}/", headers={**headers, **origin}
        )
        assert response.status_code == 400

    def test_unknown_member(self, api_client, admin_session, origin):
        _issued, headers = admin_session
        response = api_client.post(
            "/api/v1/auth/view-as/000000000000000000/", headers={**headers, **origin}
        )
        assert response.status_code == 404

    def test_admins_only(self, api_client, player_headers, origin):
        response = api_client.post(START_PATH, headers={**player_headers, **origin})
        assert response.status_code == 403
        assert response.get_json()["code"] == "ADMIN_REQUIRED"

    def test_needs_the_admins_own_cookie(self, api_client, admin_session, origin, cookie_name):
        _issued, headers = admin_session
        api_client.delete_cookie(cookie_name, path="/api/v1/auth/")
        response = api_client.post(START_PATH, headers={**headers, **origin})
        assert response.status_code == 403
        assert response.get_json()["code"] == "INVALID_REFRESH_TOKEN"

    def test_untrusted_origin(self, api_client, admin_session):
        _issued, headers = admin_session
        response = api_client.post(START_PATH, headers={**headers, "Origin": "https://evil.test"})
        assert response.status_code == 403


class TestStop:
    def test_gives_the_admin_a_session_back(
        self, test_app, api_client, admin_session, origin, cookie_name, db_session
    ):
        started = _start(api_client, admin_session, origin, cookie_name)
        view_as_cookie = _cookie_value(started, cookie_name)

        response = api_client.post(STOP_PATH, headers=origin)

        assert response.status_code == 200
        claims = _claims(test_app, response)
        assert claims["sub"] == TEST_ADMIN_USER_ID and "act" not in claims
        row = (
            db_session.query(ApiRefreshToken)
            .filter_by(token_hash=hash_token(view_as_cookie))
            .one()
        )
        assert row.revoked_at is not None

    def test_outside_a_view_as_is_refused(self, api_client, admin_session, origin):
        response = api_client.post(STOP_PATH, headers=origin)
        assert response.status_code == 403
        assert response.get_json()["code"] == "INVALID_REFRESH_TOKEN"

    def test_without_cookie(self, api_client, origin):
        assert api_client.post(STOP_PATH, headers=origin).status_code == 403


@pytest.mark.parametrize("path", [REFRESH_PATH, STOP_PATH])
def test_discord_outage_keeps_the_view_as_session(
    api_client, admin_session, origin, cookie_name, path
):
    _start(api_client, admin_session, origin, cookie_name)

    with patch("core.models.user.get_user_roles", side_effect=DiscordAPIError("down", 503)):
        response = api_client.post(path, headers=origin)
    assert response.status_code == 502
    assert _cookie_value(response, cookie_name) is None

    assert api_client.post(path, headers=origin).status_code == 200

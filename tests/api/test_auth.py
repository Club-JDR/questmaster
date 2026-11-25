"""Tests for the API auth endpoints and JWT decorators."""

import json
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, unquote, urlparse

import pytest
import requests

from core.exceptions import DiscordAPIError, UnauthorizedError, ValidationError
from core.models import ApiRefreshToken
from core.services.api_auth import hash_token
from tests.api.conftest import make_jwt_token
from tests.constants import TEST_REGULAR_USER_ID

DISCORD_USER = {"id": TEST_REGULAR_USER_ID, "username": "testuser", "global_name": "Test User"}
REFRESH_PATH = "/api/v1/auth/refresh/"
LOGOUT_PATH = "/api/v1/auth/logout/"


@pytest.fixture
def roles(test_app):
    """Patch Discord role/profile lookups: every user is a plain player."""
    player_role = test_app.config["DISCORD_PLAYER_ROLE_ID"]
    with (
        patch("core.models.user.get_user_roles", return_value=[player_role]),
        patch(
            "core.models.user.get_user_profile",
            return_value={"name": "Test User", "avatar": "/a.webp", "username": "testuser"},
        ),
    ):
        yield


@pytest.fixture
def origin(test_app):
    """Headers carrying QuestMaster's own (trusted) Origin."""
    return {"Origin": test_app.config["API_TRUSTED_ORIGINS"][0]}


@pytest.fixture
def cookie_name(test_app):
    from qm.api.auth import refresh_cookie_name

    with test_app.test_request_context():
        return refresh_cookie_name()


def _set_cookie(response, name):
    """The ``Set-Cookie`` header setting ``name``, or None."""
    for header in response.headers.getlist("Set-Cookie"):
        if header.startswith(f"{name}="):
            return header
    return None


def _cookie_value(response, name):
    header = _set_cookie(response, name)
    return header.split(";", 1)[0].split("=", 1)[1] if header else None


@pytest.fixture
def session_token(db_session, roles):
    """A live refresh token (a logged-in browser session)."""
    from core.services.api_auth import ApiAuthService

    _, issued = ApiAuthService().open_session(DISCORD_USER)
    return issued.token


def _with_cookie(client, name, value):
    client.set_cookie(name, value, path="/api/v1/auth/")
    return client


class TestExchangeToken:
    """Tests for POST /api/v1/auth/token/ (non-browser clients)."""

    def test_missing_body_returns_400(self, api_client):
        response = api_client.post("/api/v1/auth/token", content_type="application/json")
        assert response.status_code == 400

    def test_missing_discord_token_returns_400(self, api_client):
        response = api_client.post("/api/v1/auth/token", json={})
        assert response.status_code == 400
        assert "discord_access_token" in response.get_json().get("error", "")

    @patch("core.client.discord_oauth.fetch_current_user", return_value=DISCORD_USER)
    def test_successful_exchange(self, _fetch, api_client, db_session, roles):
        response = api_client.post(
            "/api/v1/auth/token", json={"discord_access_token": "valid_discord_token"}
        )

        assert response.status_code == 200
        data = response.get_json()
        assert "access_token" in data
        assert data["expires_in"] == 900
        assert response.headers["Cache-Control"] == "no-store"
        assert not response.headers.getlist("Set-Cookie")  # no browser session

    @patch(
        "core.client.discord_oauth.fetch_current_user",
        side_effect=ValidationError("Invalid Discord access token", field="discord_access_token"),
    )
    def test_invalid_discord_token_returns_400(self, _fetch, api_client):
        response = api_client.post(
            "/api/v1/auth/token", json={"discord_access_token": "bad_token"}
        )
        assert response.status_code == 400


class TestDiscordLogin:
    """Tests for GET /api/v1/auth/discord/login/."""

    def test_redirects_to_discord_with_state(self, api_client, test_app):
        response = api_client.get("/api/v1/auth/discord/login/?next=/annonces/x/")

        assert response.status_code == 302
        target = urlparse(response.headers["Location"])
        assert target.netloc == "discord.com"
        query = parse_qs(target.query)
        assert query["response_type"] == ["code"]
        assert query["scope"] == ["identify"]
        assert query["redirect_uri"] == [test_app.config["DISCORD_API_REDIRECT_URI"]]
        assert query["state"][0]
        cookie = _set_cookie(response, "qm_login_state")
        assert "HttpOnly" in cookie
        assert "SameSite=Lax" in cookie
        assert "Path=/api/v1/auth/discord/" in cookie


def _login(api_client, next_url="/annonces/x/"):
    """Run the login step and return the state Discord would echo back."""
    response = api_client.get(f"/api/v1/auth/discord/login/?next={next_url}")
    return parse_qs(urlparse(response.headers["Location"]).query)["state"][0]


class TestDiscordCallback:
    """Tests for GET /api/v1/auth/discord/callback/."""

    @patch("core.client.discord_oauth.fetch_current_user", return_value=DISCORD_USER)
    @patch("core.client.discord_oauth.exchange_code", return_value="discord-token")
    def test_success_sets_the_refresh_cookie(
        self, exchange, _fetch, api_client, db_session, roles, cookie_name
    ):
        state = _login(api_client)

        response = api_client.get(f"/api/v1/auth/discord/callback/?code=abc&state={state}")

        assert response.status_code == 302
        assert response.headers["Location"] == "/annonces/x/"
        assert exchange.call_args.args[1] == "abc"
        cookie = _set_cookie(response, cookie_name)
        for attribute in ("HttpOnly", "SameSite=Strict", "Path=/api/v1/auth/", "Max-Age="):
            assert attribute in cookie
        raw = _cookie_value(response, cookie_name)
        assert db_session.query(ApiRefreshToken).filter_by(token_hash=hash_token(raw)).one()
        assert _set_cookie(response, "qm_login_state")  # state cookie cleared

    def test_state_mismatch_is_refused(self, api_client):
        _login(api_client)
        response = api_client.get("/api/v1/auth/discord/callback/?code=abc&state=forged")
        assert response.headers["Location"] == "/annonces/x/?auth_error=invalid_state"

    @pytest.mark.parametrize("state", ["%C3%A9", "%ED%A0%80", "%FF"])
    def test_non_ascii_state_is_refused(self, api_client, state):
        _login(api_client)
        response = api_client.get(f"/api/v1/auth/discord/callback/?code=abc&state={state}")
        assert response.headers["Location"] == "/annonces/x/?auth_error=invalid_state"

    def test_callback_without_login_step_is_refused(self, api_client):
        response = api_client.get("/api/v1/auth/discord/callback/?code=abc&state=x")
        assert response.headers["Location"] == "/?auth_error=invalid_state"

    def test_missing_code_is_refused(self, api_client):
        state = _login(api_client)
        response = api_client.get(f"/api/v1/auth/discord/callback/?state={state}")
        assert response.headers["Location"].endswith("auth_error=invalid_state")

    def test_user_cancelled(self, api_client):
        state = _login(api_client)
        response = api_client.get(
            f"/api/v1/auth/discord/callback/?error=access_denied&state={state}"
        )
        assert response.headers["Location"] == "/annonces/x/?auth_error=access_denied"

    @patch(
        "core.services.api_auth.ApiAuthService.login_with_discord_code",
        side_effect=UnauthorizedError("no", code="NOT_A_PLAYER"),
    )
    def test_non_player_is_refused(self, _login_code, api_client, cookie_name):
        state = _login(api_client, next_url="/annonces/?page=2")
        response = api_client.get(f"/api/v1/auth/discord/callback/?code=abc&state={state}")
        assert response.headers["Location"] == "/annonces/?page=2&auth_error=NOT_A_PLAYER"
        assert _set_cookie(response, cookie_name) is None

    @patch(
        "core.services.showcase.ShowcaseService.get_discord_url",
        return_value="https://discord.gg/abc",
    )
    @patch("core.client.discord_oauth.exchange_code", return_value="discord-token")
    def test_non_player_is_told_which_account(
        self, _exchange, _invite, api_client, db_session, cookie_name
    ):
        discord_user = {**DISCORD_USER, "username": "zoe", "global_name": "Zoé; 🎲"}
        profile = {"name": "Inconnu", "avatar": "/a.webp", "username": None, "not_found": True}
        state = _login(api_client)
        with (
            patch("core.client.discord_oauth.fetch_current_user", return_value=discord_user),
            patch("core.models.user.get_user_roles", return_value=[]),
            patch("core.models.user.get_user_profile", return_value=profile),
            patch("core.services.user._get_user_profile", return_value=profile),
        ):
            response = api_client.get(f"/api/v1/auth/discord/callback/?code=abc&state={state}")

        assert response.headers["Location"] == "/annonces/x/?auth_error=NOT_A_PLAYER"
        assert _set_cookie(response, cookie_name) is None
        cookie = _set_cookie(response, "qm_login_refused")
        for attribute in ("Max-Age=60", "Path=/", "SameSite=Lax"):
            assert attribute in cookie
        assert "HttpOnly" not in cookie  # the front reads it
        assert json.loads(unquote(_cookie_value(response, "qm_login_refused"))) == {
            "name": "Zoé; 🎲",
            "username": "zoe",
            "discord_url": "https://discord.gg/abc",
        }

    @pytest.mark.parametrize(
        "discord",
        [
            {"side_effect": requests.Timeout("slow")},
            {"side_effect": requests.ConnectionError("down")},
            {"return_value": Mock(status_code=503)},
            {"return_value": Mock(status_code=429)},
        ],
    )
    def test_discord_unavailable_comes_back_to_the_front(self, discord, api_client, cookie_name):
        state = _login(api_client)
        with patch("core.client.discord_oauth.requests.request", **discord):
            response = api_client.get(f"/api/v1/auth/discord/callback/?code=abc&state={state}")
        assert response.status_code == 302
        assert response.headers["Location"] == "/annonces/x/?auth_error=DISCORD_UNAVAILABLE"
        assert _set_cookie(response, cookie_name) is None

    def test_rejected_code_is_not_an_outage(self, api_client):
        state = _login(api_client)
        with patch(
            "core.client.discord_oauth.requests.request", return_value=Mock(status_code=400)
        ):
            response = api_client.get(f"/api/v1/auth/discord/callback/?code=abc&state={state}")
        assert response.headers["Location"].endswith("auth_error=DISCORD_CODE_REJECTED")

    @pytest.mark.parametrize(
        "next_url", ["https://evil.example/", "//evil.example/", "/\\evil.example", ""]
    )
    def test_foreign_next_falls_back_to_root(self, api_client, next_url):
        _login(api_client, next_url=next_url)
        response = api_client.get("/api/v1/auth/discord/callback/?error=access_denied&state=x")
        assert response.headers["Location"].startswith("/?auth_error=")


class TestRefresh:
    """Tests for POST /api/v1/auth/refresh/ (refresh cookie)."""

    def test_rotates_the_cookie_and_mints_an_access_token(
        self, test_app, api_client, origin, cookie_name, session_token
    ):
        _with_cookie(api_client, cookie_name, session_token)

        response = api_client.post(REFRESH_PATH, headers=origin)

        assert response.status_code == 200
        data = response.get_json()
        assert data["expires_in"] == 900
        from qm.api.auth import decode_token

        with test_app.app_context():
            assert decode_token(data["access_token"])["sub"] == TEST_REGULAR_USER_ID
        new_token = _cookie_value(response, cookie_name)
        assert new_token and new_token != session_token
        assert response.headers["Cache-Control"] == "no-store"

    def test_rotated_cookie_keeps_working(self, api_client, origin, cookie_name, session_token):
        _with_cookie(api_client, cookie_name, session_token)
        first = api_client.post(REFRESH_PATH, headers=origin)
        _with_cookie(api_client, cookie_name, _cookie_value(first, cookie_name))

        assert api_client.post(REFRESH_PATH, headers=origin).status_code == 200

    def test_missing_cookie_is_refused_and_cleared(self, api_client, origin, cookie_name):
        response = api_client.post(REFRESH_PATH, headers=origin)
        assert response.status_code == 403
        assert response.get_json()["code"] == "INVALID_REFRESH_TOKEN"
        assert "Max-Age=0" in _set_cookie(response, cookie_name)

    def test_lost_answer_can_be_repeated(self, api_client, origin, cookie_name, session_token):
        _with_cookie(api_client, cookie_name, session_token)
        lost = api_client.post(REFRESH_PATH, headers=origin)
        _with_cookie(api_client, cookie_name, session_token)  # its Set-Cookie never arrived

        response = api_client.post(REFRESH_PATH, headers=origin)

        assert response.status_code == 200
        assert _cookie_value(response, cookie_name) not in (
            None,
            session_token,
            _cookie_value(lost, cookie_name),
        )

    def test_discord_outage_keeps_the_session(
        self, test_app, api_client, origin, cookie_name, session_token
    ):
        _with_cookie(api_client, cookie_name, session_token)
        with patch("core.models.user.get_user_roles", side_effect=DiscordAPIError("down", 503)):
            response = api_client.post(REFRESH_PATH, headers=origin)

        assert response.status_code == 200
        from qm.api.auth import decode_token

        with test_app.app_context():
            assert decode_token(response.get_json()["access_token"])["is_player"] is False
        _with_cookie(api_client, cookie_name, _cookie_value(response, cookie_name))
        assert api_client.post(REFRESH_PATH, headers=origin).status_code == 200

    @pytest.mark.parametrize("headers", [{}, {"Origin": "https://old.club-jdr.fr"}])
    def test_untrusted_origin_is_refused(self, api_client, cookie_name, session_token, headers):
        _with_cookie(api_client, cookie_name, session_token)
        response = api_client.post(REFRESH_PATH, headers=headers)
        assert response.status_code == 403
        assert response.get_json()["code"] == "BAD_ORIGIN"

    def test_bearer_token_alone_no_longer_refreshes(self, test_app, api_client, origin):
        """The former re-mint-from-an-expired-JWT flow is gone."""
        token = make_jwt_token(test_app, TEST_REGULAR_USER_ID, expired=True)
        response = api_client.post(
            REFRESH_PATH, headers={**origin, "Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 403


class TestLogout:
    """Tests for POST /api/v1/auth/logout/."""

    def test_revokes_the_session_and_clears_the_cookie(
        self, api_client, origin, cookie_name, session_token
    ):
        _with_cookie(api_client, cookie_name, session_token)

        response = api_client.post(LOGOUT_PATH, headers=origin)

        assert response.status_code == 204
        assert "Max-Age=0" in _set_cookie(response, cookie_name)
        _with_cookie(api_client, cookie_name, session_token)
        assert api_client.post(REFRESH_PATH, headers=origin).status_code == 403

    def test_without_cookie_still_succeeds(self, api_client, origin, db_session):
        assert api_client.post(LOGOUT_PATH, headers=origin).status_code == 204

    def test_untrusted_origin_is_refused(self, api_client, cookie_name, session_token):
        _with_cookie(api_client, cookie_name, session_token)
        response = api_client.post(LOGOUT_PATH, headers={"Origin": "https://evil.example"})
        assert response.status_code == 403


class TestRefreshCookieName:
    def test_secure_cookie_gets_the_secure_prefix(self, test_app):
        from qm.api.auth import refresh_cookie_name

        with test_app.test_request_context():
            secure = test_app.config["API_REFRESH_COOKIE_SECURE"]
            try:
                test_app.config["API_REFRESH_COOKIE_SECURE"] = True
                assert refresh_cookie_name() == "__Secure-qm_refresh"
                test_app.config["API_REFRESH_COOKIE_SECURE"] = False
                assert refresh_cookie_name() == "qm_refresh"
            finally:
                test_app.config["API_REFRESH_COOKIE_SECURE"] = secure


class TestApiLoginRequired:
    """Tests for the JWT decoding behind @api_login_required."""

    def test_expired_token_is_refused(self, test_app, api_client):
        token = make_jwt_token(test_app, TEST_REGULAR_USER_ID, expired=True)
        response = api_client.get(
            "/api/v1/users/me/", headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 403
        assert "expired" in response.get_json()["error"]

    def test_tampered_token_is_refused(self, test_app, api_client):
        token = make_jwt_token(test_app, TEST_REGULAR_USER_ID)
        response = api_client.get(
            "/api/v1/users/me/", headers={"Authorization": f"Bearer {token}x"}
        )
        assert response.status_code == 403
        assert "Invalid token" in response.get_json()["error"]

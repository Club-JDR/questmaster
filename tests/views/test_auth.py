from unittest.mock import MagicMock, patch

import pytest

from config.constants import API_REFRESH_COOKIE_PATH
from core.exceptions import UnauthorizedError
from core.services.api_auth import ApiAuthService
from core.web.refresh_cookie import refresh_cookie_name
from qm.views.auth import admin_only, require_permission, who


def _dummy_view(**kwargs):
    return "ok"


def test_require_permission_anonymous_redirects(test_app):
    with test_app.test_request_context():
        with patch("qm.views.auth.session", {}):
            resp = require_permission("vtt.manage")(_dummy_view)()
            assert resp.status_code in (302, 303)


def test_require_permission_missing_raises(test_app):
    with test_app.test_request_context():
        with patch(
            "qm.views.auth.session",
            {"user_id": "u", "is_admin": False, "permissions": []},
        ):
            with pytest.raises(UnauthorizedError):
                require_permission("vtt.manage")(_dummy_view)()


def test_require_permission_admin_passes(test_app):
    with test_app.test_request_context():
        with patch("qm.views.auth.session", {"user_id": "u", "is_admin": True}):
            assert require_permission("vtt.manage")(_dummy_view)() == "ok"


def test_require_permission_granted_passes(test_app):
    with test_app.test_request_context():
        with patch(
            "qm.views.auth.session",
            {"user_id": "u", "is_admin": False, "permissions": ["vtt.manage"]},
        ):
            assert require_permission("vtt.manage")(_dummy_view)() == "ok"


def test_admin_only_blocks_delegated_user(test_app):
    with test_app.test_request_context():
        with patch(
            "qm.views.auth.session",
            {"user_id": "u", "is_admin": False, "permissions": ["vtt.manage"]},
        ):
            with pytest.raises(UnauthorizedError):
                admin_only(_dummy_view)()


def test_admin_only_allows_admin(test_app):
    with test_app.test_request_context():
        with patch("qm.views.auth.session", {"user_id": "u", "is_admin": True}):
            assert admin_only(_dummy_view)() == "ok"


def test_login_redirect_sets_next_url(client):
    response = client.get("/login/")
    assert response.status_code in (302, 303)
    assert "Location" in response.headers


def test_who_clears_session_for_deleted_user(test_app):
    """A session pointing at a user row that no longer exists is cleared, not
    left to raise NotFoundError on every subsequent page load."""
    with test_app.test_request_context():
        with patch("qm.views.auth.session", {"user_id": "nonexistent_deleted_user"}) as sess:
            with pytest.raises(UnauthorizedError):
                who()
            assert sess == {}


def test_logout_clears_session_and_redirects(client):
    with client.session_transaction() as sess:
        sess["user_id"] = "some_id"
    response = client.get("/logout/")
    # The game list is a front page: its menu reads the (now closed) API session.
    assert response.status_code == 302
    assert response.location == "/annonces/"
    with client.session_transaction() as sess:
        assert "some_id" not in sess


class TestFrontSessionBridge:
    """The Jinja login also opens the Vue front's API session; the Jinja logout closes it."""

    @staticmethod
    def _login(client, user_id):
        discord_response = MagicMock()
        discord_response.json.return_value = {"id": user_id, "username": "bridge"}
        with patch("qm.views.auth.oauth") as oauth:
            oauth.discord.authorize_access_token.return_value = {"access_token": "t"}
            oauth.discord.get.return_value = discord_response
            return client.get("/callback/")

    @staticmethod
    def _refresh_cookie(client, test_app):
        with test_app.app_context():
            name = refresh_cookie_name()
        return client.get_cookie(name, path=API_REFRESH_COOKIE_PATH)

    def test_callback_sets_a_working_refresh_cookie(
        self, client, test_app, db_session, regular_user, mock_discord_lookups
    ):
        response = self._login(client, regular_user.id)

        assert response.status_code == 302
        cookie = self._refresh_cookie(client, test_app)
        assert cookie is not None and cookie.http_only
        user, _issued = ApiAuthService().rotate(cookie.value)
        assert user.id == regular_user.id

    def test_logout_revokes_the_front_session(
        self, client, test_app, db_session, regular_user, mock_discord_lookups
    ):
        self._login(client, regular_user.id)
        raw = self._refresh_cookie(client, test_app).value

        client.get("/logout/")

        assert self._refresh_cookie(client, test_app) is None
        with pytest.raises(UnauthorizedError) as exc_info:
            ApiAuthService().rotate(raw)
        assert exc_info.value.code == "INVALID_REFRESH_TOKEN"

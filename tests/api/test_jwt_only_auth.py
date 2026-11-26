"""Tests for the API's JWT-only authentication and ``api_login_optional``.

The API never reads a session cookie: a cookie-carrying client without a Bearer
token is anonymous, for reads and writes alike.
"""

from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from tests.api.conftest import make_jwt_token
from tests.constants import TEST_GM_USER_ID


@pytest.fixture
def session_client_user(test_app, regular_user):
    """Flask test client carrying a QuestMaster session cookie (regular user)."""
    client = test_app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = regular_user.id
    return client


@pytest.fixture
def session_client_gm(test_app, gm_user):
    """Flask test client carrying a QuestMaster session cookie (GM user)."""
    client = test_app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = gm_user.id
        sess["is_gm"] = True
    return client


class TestSessionCookieIgnored:
    """A session cookie alone never authenticates an API call."""

    @patch("qm.api.reference_data.system_service")
    def test_cookie_only_get_rejected(self, mock_service, session_client_user):
        """A cookie-only GET on a login-required endpoint is refused."""
        response = session_client_user.get("/api/v1/systems/1/run-history/")
        assert response.status_code == 403
        mock_service.get_run_history.assert_not_called()

    @patch("qm.api.users.user_service")
    def test_cookie_only_user_search_rejected(self, mock_service, session_client_user):
        """The user search is JWT-only."""
        response = session_client_user.get("/api/v1/users/search/?q=foo")
        assert response.status_code == 403
        mock_service.search.assert_not_called()

    @patch("qm.api.games.game_service")
    def test_cookie_only_post_rejected(self, mock_service, session_client_gm):
        """A cookie-authenticated POST is refused before reaching the service."""
        response = session_client_gm.post("/api/v1/games/", json={"name": "X"})
        assert response.status_code == 403
        mock_service.create.assert_not_called()

    @patch("qm.api.games.game_service")
    def test_cookie_only_patch_rejected(self, mock_service, session_client_gm):
        """A cookie-authenticated PATCH is refused before reaching the service."""
        response = session_client_gm.patch("/api/v1/games/some-game/", json={"name": "X"})
        assert response.status_code == 403
        mock_service.update.assert_not_called()

    @patch("qm.api.games.game_service")
    def test_cookie_only_delete_rejected(self, mock_service, session_client_gm):
        """A cookie-authenticated DELETE is refused before reaching the service."""
        response = session_client_gm.delete("/api/v1/games/some-game/")
        assert response.status_code == 403
        mock_service.delete.assert_not_called()

    @patch("qm.api.reference_data.system_service")
    def test_cookie_only_interest_toggle_rejected(self, mock_service, session_client_user):
        """The system-interest toggle is refused without a JWT."""
        response = session_client_user.post(
            "/api/v1/systems/1/interests/", json={"role": "player"}
        )
        assert response.status_code == 403
        mock_service.toggle_interest.assert_not_called()


class TestJwtAuth:
    """The same cookie-carrying clients succeed once they send a JWT."""

    @patch("qm.api.reference_data.system_service")
    def test_get_with_jwt_accepted(self, mock_service, test_app, session_client_user):
        """The JWT identifies the caller, whatever the cookie says."""
        mock_service.get_run_history.return_value = []
        jwt_token = make_jwt_token(test_app, TEST_GM_USER_ID, is_gm=True)

        response = session_client_user.get(
            "/api/v1/systems/1/run-history/", headers={"Authorization": f"Bearer {jwt_token}"}
        )
        assert response.status_code == 200

    @patch("qm.api.reference_data.system_service")
    def test_post_with_jwt_accepted(self, mock_service, session_client_user, user_token):
        """A JWT-authenticated POST goes through."""
        mock_service.toggle_interest.return_value = True

        response = session_client_user.post(
            "/api/v1/systems/1/interests/",
            json={"role": "player"},
            headers={"Authorization": f"Bearer {user_token}"},
        )
        assert response.status_code == 200
        assert response.get_json() == {"added": True}

    @patch("qm.api.games.load_current_user")
    @patch("qm.api.games.game_service")
    def test_delete_with_jwt_accepted(
        self, mock_service, mock_load_user, session_client_gm, gm_token
    ):
        """A JWT-authenticated DELETE goes through."""
        game = MagicMock()
        game.gm_id = TEST_GM_USER_ID
        mock_service.get_by_slug.return_value = game
        mock_load_user.return_value = MagicMock(id=TEST_GM_USER_ID, is_gm=True, is_admin=False)

        response = session_client_gm.delete(
            "/api/v1/games/some-game/", headers={"Authorization": f"Bearer {gm_token}"}
        )
        assert response.status_code == 204
        mock_service.delete.assert_called_once_with("some-game")

    def test_no_auth_returns_403(self, api_client):
        """Unauthenticated client gets 403 on a login-required endpoint."""
        response = api_client.get("/api/v1/systems/1/run-history/")
        assert response.status_code == 403


class TestApiLoginOptional:
    """Tests for @api_login_optional on the calendar endpoint."""

    @patch("qm.api.stats.session_service")
    def test_anonymous_access_allowed(self, mock_service, api_client):
        """Unauthenticated client can call the calendar endpoint."""
        mock_service.find_in_range.return_value = []

        response = api_client.get("/api/v1/calendar/events/?start=2026-01-01&end=2026-02-01")
        assert response.status_code == 200
        assert response.get_json() == []

    @patch("qm.api.stats.session_service")
    def test_cookie_client_served_as_anonymous(self, mock_service, session_client_user):
        """The calendar widget's cookie-carrying fetch still works (as anonymous)."""
        mock_service.find_in_range.return_value = []

        response = session_client_user.get(
            "/api/v1/calendar/events/?start=2026-01-01&end=2026-02-01"
        )
        assert response.status_code == 200

    @patch("qm.api.stats.session_service")
    def test_jwt_auth_works(self, mock_service, api_client, auth_headers_user):
        """JWT-authenticated client can call the calendar endpoint."""
        mock_service.find_in_range.return_value = []

        response = api_client.get(
            "/api/v1/calendar/events/?start=2026-01-01&end=2026-02-01",
            headers=auth_headers_user,
        )
        assert response.status_code == 200

    @patch("qm.api.stats.session_service")
    def test_anonymous_returns_data(self, mock_service, api_client):
        """Anonymous client receives actual calendar data."""
        game = MagicMock()
        game.name = "Public Game"
        game.type = "oneshot"
        game.slug = "public-game"

        session = MagicMock()
        session.id = 42
        session.start = datetime(2026, 1, 15, 18, 0)
        session.end = datetime(2026, 1, 15, 22, 0)
        session.game = game

        mock_service.find_in_range.return_value = [session]

        response = api_client.get("/api/v1/calendar/events/?start=2026-01-01&end=2026-02-01")
        assert response.status_code == 200
        data = response.get_json()
        assert len(data) == 1
        assert data[0]["title"] == "Public Game"
        assert data[0]["game_slug"] == "public-game"


class TestWritesNeedThePlayerRoleNow:
    """An access token outlives a lost player role by 15 minutes: reads only."""

    @pytest.fixture
    def lost_role(self, mock_discord_lookups, regular_user):
        mock_discord_lookups[regular_user.id] = []  # still on the server, no role left
        return regular_user

    def test_a_write_is_refused(self, api_client, player_headers, lost_role, db_session):
        response = api_client.post("/api/v1/users/me/hints/first_visit/", headers=player_headers)
        assert (response.status_code, response.get_json()["code"]) == (403, "PLAYER_ROLE_LOST")

    def test_a_read_goes_on(self, api_client, player_headers, lost_role, db_session):
        response = api_client.get("/api/v1/users/me/hints/", headers=player_headers)
        assert response.status_code == 200

    def test_a_player_writes(self, api_client, player_headers, db_session):
        response = api_client.post("/api/v1/users/me/hints/first_visit/", headers=player_headers)
        assert response.status_code != 403

    def test_discord_down_is_not_a_lost_role(self, api_client, player_headers, db_session):
        from core.exceptions import DiscordAPIError

        with patch("core.models.user.get_user_roles", side_effect=DiscordAPIError("down", 503)):
            response = api_client.post(
                "/api/v1/users/me/hints/first_visit/", headers=player_headers
            )
        assert response.status_code != 403

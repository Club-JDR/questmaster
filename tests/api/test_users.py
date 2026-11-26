"""Tests for the user API endpoints."""

from unittest.mock import MagicMock, patch

import pytest

from core.exceptions import NotFoundError
from tests.constants import TEST_ADMIN_USER_ID, TEST_GM_USER_ID, TEST_REGULAR_USER_ID
from tests.factories import GameFactory


class TestGetCurrentUser:
    """Tests for GET /api/v1/users/me/."""

    def test_requires_auth(self, api_client):
        """Endpoint requires authentication."""
        response = api_client.get("/api/v1/users/me/")
        assert response.status_code == 403

    @patch("qm.api.auth.UserService")
    def test_returns_current_user(self, mock_service, api_client, auth_headers_user):
        """Returns the authenticated user's profile."""
        user = MagicMock()
        user.to_dict.return_value = {
            "id": TEST_REGULAR_USER_ID,
            "name": "Test User",
            "username": "testuser",
            "avatar": "/static/img/avatar.webp",
            "is_gm": False,
            "is_admin": False,
            "is_player": True,
        }
        mock_service.return_value.get_by_id.return_value = user

        response = api_client.get("/api/v1/users/me/", headers=auth_headers_user)
        assert response.status_code == 200

        data = response.get_json()
        assert data["id"] == TEST_REGULAR_USER_ID
        assert data["name"] == "Test User"
        mock_service.return_value.get_by_id.assert_called_once_with(TEST_REGULAR_USER_ID)
        # Live roles (Discord role cache), not the JWT claims.
        user.refresh_roles.assert_called_once_with()


class TestGetUser:
    """Tests for GET /api/v1/users/<user_id>/."""

    @patch("qm.api.users.load_current_user")
    @patch("qm.api.users.user_service")
    def test_returns_someone_else_s_public_fields(
        self, mock_service, current, api_client, auth_headers_user
    ):
        """Another member's profile: its public fields only."""
        user = MagicMock(id="123456789012345678")
        user.to_public_dict.return_value = {"id": user.id, "name": "Some User", "avatar": "a"}
        mock_service.get_by_id.return_value = user
        current.return_value = MagicMock(id="1")
        current.return_value.has_permission.return_value = False

        response = api_client.get("/api/v1/users/123456789012345678/", headers=auth_headers_user)
        assert response.status_code == 200
        assert response.get_json() == {"id": user.id, "name": "Some User", "avatar": "a"}
        mock_service.get_by_id.assert_called_once_with("123456789012345678")
        current.return_value.has_permission.assert_called_once_with("users.view")

    @pytest.mark.parametrize("own", [True, False])
    @patch("qm.api.users.load_current_user")
    @patch("qm.api.users.user_service")
    def test_returns_the_user_in_full(
        self, mock_service, current, api_client, auth_headers_user, own
    ):
        """In full for the user themselves and for ``users.view``."""
        user = MagicMock(id="123456789012345678")
        user.to_dict.return_value = {"id": user.id, "username": "someuser"}
        mock_service.get_by_id.return_value = user
        current.return_value = MagicMock(id=user.id if own else "1")
        current.return_value.has_permission.return_value = not own

        response = api_client.get("/api/v1/users/123456789012345678/", headers=auth_headers_user)
        assert response.get_json()["username"] == "someuser"

    @patch("qm.api.users.user_service")
    def test_not_found(self, mock_service, api_client, auth_headers_user):
        """Returns 404 for non-existent user."""
        mock_service.get_by_id.side_effect = NotFoundError(
            "User not found", resource_type="User", resource_id="999"
        )
        response = api_client.get("/api/v1/users/999/", headers=auth_headers_user)
        assert response.status_code == 404


class TestSearchUsers:
    """Tests for GET /api/v1/users/search/."""

    def test_requires_auth(self, api_client):
        """Endpoint requires authentication."""
        response = api_client.get("/api/v1/users/search/?q=foo")
        assert response.status_code == 403

    @patch("qm.api.users.user_service")
    def test_returns_matches(self, mock_service, api_client, auth_headers_user):
        """Returns minimal user objects matching the query."""
        user = MagicMock()
        user.id = "123456789012345678"
        user.name = "Some User"
        user.username = "someuser"
        user.avatar = "/static/img/avatar.webp"
        mock_service.search.return_value = [user]

        response = api_client.get("/api/v1/users/search/?q=some", headers=auth_headers_user)
        assert response.status_code == 200
        data = response.get_json()
        assert data == [
            {
                "id": "123456789012345678",
                "name": "Some User",
                "username": "someuser",
                "avatar": "/static/img/avatar.webp",
            }
        ]
        mock_service.search.assert_called_once_with("some", limit=10)


class TestGetUserBadges:
    """Tests for GET /api/v1/users/<user_id>/badges/."""

    @patch("qm.api.users.trophy_service")
    @patch("qm.api.users.user_service")
    def test_returns_badges(
        self, mock_user_service, mock_trophy_service, api_client, auth_headers_user
    ):
        """Returns list of badges for a user."""
        mock_user_service.get_by_id.return_value = MagicMock()
        mock_trophy_service.get_user_badges.return_value = [
            {"name": "One-shot Player", "icon": "os.png", "quantity": 5},
            {"name": "Campaign Player", "icon": "camp.png", "quantity": 3},
        ]

        response = api_client.get(
            "/api/v1/users/123456789012345678/badges/", headers=auth_headers_user
        )
        assert response.status_code == 200
        data = response.get_json()
        assert len(data) == 2
        assert data[0]["name"] == "One-shot Player"
        assert data[0]["quantity"] == 5

    @patch("qm.api.users.user_service")
    def test_user_not_found(self, mock_service, api_client, auth_headers_user):
        """Returns 404 when user does not exist."""
        mock_service.get_by_id.side_effect = NotFoundError(
            "User not found", resource_type="User", resource_id="999"
        )
        response = api_client.get("/api/v1/users/999/badges/", headers=auth_headers_user)
        assert response.status_code == 404


def _search_result(*games):
    """A stand-in for ``GameService.search``'s paginated result."""
    result = MagicMock()
    result.items = list(games)
    result.total = len(games)
    return result


class TestMyGames:
    """Tests for GET /api/v1/users/me/games/ (games the caller plays in)."""

    def test_requires_auth(self, api_client):
        """Endpoint requires authentication."""
        assert api_client.get("/api/v1/users/me/games/").status_code == 403

    @patch("qm.api.users.game_service")
    def test_filters_on_the_caller_as_player(self, mock_service, api_client, auth_headers_user):
        """Searches the caller's games, forwarding status/type and pagination."""
        game = MagicMock()
        game.to_dict.return_value = {"slug": "a-game"}
        mock_service.search.return_value = _search_result(game)

        response = api_client.get(
            "/api/v1/users/me/games/?status=open&type=campaign&page=2&per_page=5",
            headers=auth_headers_user,
        )

        assert response.status_code == 200
        data = response.get_json()
        assert data["items"] == [{"slug": "a-game", "channel": None, "msg_id": None, "role": None}]
        assert (data["total"], data["page"], data["per_page"]) == (1, 2, 5)
        filters, page, per_page, payload = mock_service.search.call_args.args
        assert filters == {
            "player_id": TEST_REGULAR_USER_ID,
            "status": ["open"],
            "game_type": ["campaign"],
        }
        assert (page, per_page) == (2, 5)
        assert payload == {"user_id": TEST_REGULAR_USER_ID, "is_admin": False}
        game.to_dict.assert_called_once_with(include_relationships=True)

    @patch("qm.api.users.game_service")
    def test_default_statuses(self, mock_service, api_client, auth_headers_user):
        """Without filters, the open and closed games, as documented."""
        mock_service.search.return_value = _search_result()

        response = api_client.get("/api/v1/users/me/games/", headers=auth_headers_user)

        assert response.status_code == 200
        assert response.get_json()["items"] == []
        assert mock_service.search.call_args.args[0] == {
            "player_id": TEST_REGULAR_USER_ID,
            "status": ["open", "closed"],
        }


class TestMyGmGames:
    """Tests for GET /api/v1/users/me/games/gm/ (games the caller runs)."""

    def test_requires_auth(self, api_client):
        """Endpoint requires authentication."""
        assert api_client.get("/api/v1/users/me/games/gm/").status_code == 403

    def test_default_statuses(self, api_client, db_session, mock_discord_lookups, auth_headers_gm):
        """Without filters, the GM's games but the archived ones."""
        games = {
            status: GameFactory(
                db_session, status=status, gm_id=TEST_GM_USER_ID, restriction="all"
            )
            for status in ("draft", "open", "closed", "archived")
        }
        db_session.commit()

        response = api_client.get(
            "/api/v1/users/me/games/gm/?per_page=100", headers=auth_headers_gm
        )

        slugs = {game["slug"] for game in response.get_json()["items"]}
        assert {games[s].slug for s in ("draft", "open", "closed")} <= slugs
        assert games["archived"].slug not in slugs

    @patch("qm.api.users.game_service")
    def test_filters_on_the_caller_as_gm(self, mock_service, api_client, auth_headers_admin):
        """Searches the caller's GM games; the admin claim is forwarded."""
        game = MagicMock()
        game.to_dict.return_value = {"slug": "my-game"}
        mock_service.search.return_value = _search_result(game)

        response = api_client.get(
            "/api/v1/users/me/games/gm/?status=draft&status=open&type=oneshot",
            headers=auth_headers_admin,
        )

        assert response.status_code == 200
        assert response.get_json()["items"] == [{"slug": "my-game"}]
        filters, _page, _per_page, payload = mock_service.search.call_args.args
        assert filters == {
            "gm_id": TEST_ADMIN_USER_ID,
            "status": ["draft", "open"],
            "game_type": ["oneshot"],
        }
        assert payload == {"user_id": TEST_ADMIN_USER_ID, "is_admin": True}

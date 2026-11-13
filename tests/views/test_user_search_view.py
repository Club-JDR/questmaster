"""Tests for the session-authenticated user typeahead route (GET /utilisateurs/recherche/)."""

from unittest.mock import MagicMock, patch

SEARCH_URL = "/utilisateurs/recherche/"


def _user(user_id, name, username):
    user = MagicMock()
    user.id = user_id
    user.name = name
    user.username = username
    user.avatar = None
    return user


class TestUserSearchView:
    """The typeahead's JSON feed, served on the QuestMaster session cookie."""

    @patch("qm.views.misc.user_service")
    def test_anonymous_redirected_to_login(self, mock_service, client):
        """Without a session the route redirects to login and never searches."""
        response = client.get(SEARCH_URL + "?q=foo")
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]
        mock_service.search.assert_not_called()

    @patch("qm.views.misc.user_service")
    def test_returns_minimal_user_objects(self, mock_service, logged_in_user):
        """A logged-in user gets id/name/username/avatar for each match."""
        mock_service.search.return_value = [_user("123", "Alice", "alice")]

        response = logged_in_user.get(SEARCH_URL + "?q=ali")
        assert response.status_code == 200
        assert response.get_json() == [
            {"id": "123", "name": "Alice", "username": "alice", "avatar": None}
        ]
        mock_service.search.assert_called_once_with("ali", limit=10)

    @patch("qm.views.misc.user_service")
    def test_missing_query_searches_empty_term(self, mock_service, logged_in_user):
        """No ``q`` parameter delegates an empty term to the service."""
        mock_service.search.return_value = []

        response = logged_in_user.get(SEARCH_URL)
        assert response.status_code == 200
        assert response.get_json() == []
        mock_service.search.assert_called_once_with("", limit=10)

"""Tests for API JSON error handlers."""

import pytest


class TestJsonErrorHandlers:
    """Tests for JSON error responses on API routes."""

    def test_404_returns_json(self, api_client):
        """Non-existent API route returns JSON 404."""
        response = api_client.get("/api/v1/nonexistent")
        assert response.status_code == 404
        assert response.content_type == "application/json"
        data = response.get_json()
        assert "error" in data
        assert "code" in data

    def test_405_returns_json(self, api_client):
        """Wrong HTTP method on API route returns JSON 405."""
        response = api_client.delete("/api/v1/health/")
        assert response.status_code == 405
        assert response.content_type == "application/json"

    @pytest.mark.parametrize("path", ["/", "/annonces/", "/login/", "/static/img/os.png"])
    def test_no_page_is_served(self, api_client, path):
        """Pages and static files are the front container's: JSON 404 here."""
        response = api_client.get(path)
        assert response.status_code == 404
        assert response.get_json()["code"] == "NOT_FOUND"

    def test_405_lists_allowed_methods(self, api_client):
        """A 405 under the API carries the ``Allow`` header and the API error code."""
        response = api_client.delete("/api/v1/health/")
        assert response.get_json()["code"] == "METHOD_NOT_ALLOWED"
        assert "GET" in response.headers["Allow"]

    def test_routing_404_is_json_even_when_html_is_preferred(self, api_client):
        """The API answers JSON whatever the Accept header says."""
        response = api_client.get("/api/v1/nonexistent", headers={"Accept": "text/html"})
        assert response.status_code == 404
        assert response.get_json()["code"] == "NOT_FOUND"

    def test_domain_error_is_json_even_when_html_is_preferred(self, api_client, auth_headers_user):
        """A domain error raised by an API view is JSON too."""
        response = api_client.get(
            "/api/v1/games/no-such-game/",
            headers={**auth_headers_user, "Accept": "text/html"},
        )
        assert response.status_code == 404
        assert response.content_type == "application/json"
        assert response.get_json()["code"] == "NOT_FOUND"

    def test_routing_redirects_are_not_turned_into_errors(self, api_client):
        """Only routing *errors* are answered as JSON; the trailing-slash match still works."""
        response = api_client.get("/api/v1/health")
        assert response.status_code == 200


class TestErrorHandlerFunctions:
    """Direct tests of the handlers that are hard to trigger through a route."""

    def test_discord_api_error_hides_details(self, test_app):
        """A Discord failure answers a generic 502."""
        from core.exceptions import DiscordAPIError
        from qm.api.errors import handle_discord_api_error

        with test_app.test_request_context("/api/v1/games/"):
            response, status = handle_discord_api_error(
                DiscordAPIError("Missing Permissions", status_code=403)
            )
        assert status == 502
        assert response.get_json() == {"error": "Discord API error", "code": "DISCORD_API_ERROR"}

    def test_database_error_hides_details(self, test_app):
        """A database failure answers a generic 500."""
        from core.exceptions import DatabaseError
        from qm.api.errors import handle_database_error

        with test_app.test_request_context("/api/v1/games/"):
            response, status = handle_database_error(DatabaseError("deadlock", operation="x"))
        assert status == 500
        assert response.get_json()["code"] == "DATABASE_ERROR"

    def test_unhandled_error_is_a_generic_500(self, test_app):
        """An unhandled exception answers a generic 500 without its message."""
        from werkzeug.exceptions import InternalServerError

        from qm.api.errors import handle_server_error

        with test_app.test_request_context("/api/v1/games/"):
            response, status = handle_server_error(InternalServerError())
        assert status == 500
        assert response.get_json() == {"error": "Internal server error", "code": "INTERNAL_ERROR"}

    def test_domain_error_without_status_defaults_to_500(self, test_app):
        """A bare ``QuestMasterError`` (no ``http_status``) answers 500 with its code."""
        from core.exceptions import QuestMasterError
        from qm.api.errors import handle_questmaster_error

        with test_app.test_request_context("/api/v1/games/"):
            response, status = handle_questmaster_error(QuestMasterError("boom", code="BOOM"))
        assert status == 500
        assert response.get_json()["code"] == "BOOM"

    def test_http_exception_code_derived_from_name(self, test_app):
        """An HTTP error without a legacy code gets one derived from its name."""
        from werkzeug.exceptions import UnsupportedMediaType

        from qm.api.errors import handle_http_exception

        with test_app.test_request_context("/api/v1/games/"):
            response, status = handle_http_exception(UnsupportedMediaType())
        assert status == 415
        assert response.get_json()["code"] == "UNSUPPORTED_MEDIA_TYPE"

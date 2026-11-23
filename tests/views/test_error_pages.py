"""The error pages: HTML for a browser, JSON for a caller asking for it."""

from core.exceptions import UnauthorizedError


def test_404(client):
    response = client.get("/404/")
    assert response.status_code == 404


def _handle_unauthorized(test_app, headers=None):
    # No server-rendered route is gated any more (the admin is the Vue front's):
    # the handler is driven directly.
    with test_app.test_request_context("/protected/", headers=headers or {}):
        # The handler's (body, status) becomes a response as Flask would make it.
        return test_app.make_response(
            test_app.handle_user_exception(UnauthorizedError("Admin access required."))
        )


def test_403(test_app):
    response = _handle_unauthorized(test_app)
    assert response.status_code == 403
    assert "text/html" in response.content_type


def test_403_returns_json_when_requested(test_app):
    response = _handle_unauthorized(test_app, {"Accept": "application/json"})
    assert response.status_code == 403
    data = response.get_json()
    assert data["code"] == "UNAUTHORIZED"
    assert "error" in data

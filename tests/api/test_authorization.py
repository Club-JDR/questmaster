"""Every route against callers who may not use it, read from the app's own routing.

A new write route is refused to anonymous callers unless listed in ``PUBLIC_WRITES``; a
route gated by a capability or by the admin role is refused to a plain member.
"""

import inspect
import re

import pytest

from qm import create_app

# Authenticated by something else than a Bearer token (Discord, the refresh cookie, a signature),
# or trusting nothing it is sent (HelloAsso's webhook only names a checkout, re-read through its API).
# The help centre is public: « Cette réponse vous a-t-elle aidé ? » counts anyone, limited by address.
PUBLIC_WRITES = {
    "/api/v1/help/x/feedback/",
    "/api/v1/auth/refresh/",
    "/api/v1/auth/logout/",
    "/api/v1/auth/view-as/stop/",
    "/api/v1/webhooks/helloasso/",
    "/discord/interactions",
}
GATES = ("api_permission_required", "api_any_permission_required", "api_admin_required")


def _routes() -> list[tuple[str, str, bool]]:
    """``(method, path, gated)`` of every route, path parameters filled."""
    app = create_app()
    routes = []
    for rule in app.url_map.iter_rules():
        source = inspect.getsource(inspect.unwrap(app.view_functions[rule.endpoint]))
        gated = any(f"@{gate}" in source for gate in GATES)
        path = re.sub(r"<int:\w+>", "1", rule.rule)
        path = re.sub(r"<\w+>", "x", path)
        routes += [(m, path, gated) for m in sorted(rule.methods - {"HEAD", "OPTIONS"})]
    return sorted(routes)


ROUTES = _routes()
WRITES = [(m, p) for m, p, _ in ROUTES if m != "GET" and p not in PUBLIC_WRITES]
GATED = [(m, p) for m, p, gated in ROUTES if gated]


def test_the_routes_were_found():
    assert len(GATED) > 60
    assert {p for _, p, _ in ROUTES} >= PUBLIC_WRITES


@pytest.mark.parametrize(("method", "path"), WRITES)
def test_writes_are_refused_to_anonymous_callers(api_client, db_session, method, path):
    response = api_client.open(path, method=method, json={})
    assert response.status_code == 403, response.get_json()


@pytest.mark.parametrize(("method", "path"), GATED)
def test_gated_routes_are_refused_to_a_plain_member(
    api_client, db_session, mock_discord_lookups, auth_headers_user, method, path
):
    response = api_client.open(path, method=method, json={}, headers=auth_headers_user)
    assert response.status_code == 403, response.get_json()

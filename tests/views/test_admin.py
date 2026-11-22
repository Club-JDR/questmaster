"""Tests for the custom admin blueprint (DaisyUI panel).

Covers access control plus CRUD round-trips through the new admin routes,
delegating to the existing service layer. Admin edits are database-only
(no Discord side effects), so these tests do not require Discord credentials.
"""

from unittest.mock import patch

import pytest

from tests.factories import (
    UserFactory,
)

# Admin list routes still on Jinja that should be gated and render for admins
# (the dashboard and the migrated sections are front pages: tests/views/test_front.py).
ADMIN_LIST_ROUTES = [
    "/admin/site/pages/",
]


@pytest.fixture
def admin_client(test_app):
    """A test client whose session is an authenticated admin."""
    client = test_app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = "admin"
        sess["is_admin"] = True
    return client


# -- Access control ----------------------------------------------------------


def test_admin_requires_admin_user(client):
    with client.session_transaction() as sess:
        sess["user_id"] = "test_user"
        sess["is_admin"] = False

    response = client.get("/admin/site/pages/", follow_redirects=True)
    assert response.status_code == 403


@pytest.mark.parametrize(
    ("path", "lookups"), [("/admin/site/pages/", "off"), ("/api/v1/health/", "cached")]
)
def test_admin_requests_skip_discord_profile_lookups(test_app, path, lookups):
    from contextlib import suppress

    from core.exceptions import UnauthorizedError
    from core.models import user as user_module

    with test_app.test_request_context(path):
        # App-level hooks run first; the admin guard then rejects the anonymous request.
        with suppress(UnauthorizedError):
            test_app.preprocess_request()
        assert user_module._profile_lookup.get() == lookups
        test_app.do_teardown_request()
        assert user_module._profile_lookup.get() == "live"


def test_users_loaded_in_a_request_never_call_discord(test_app, db_session):
    """A profile missing from Redis keeps the stored name: no Discord call in a request."""

    from core.extensions import cache
    from core.models import User

    user_id = UserFactory(db_session, name="Stored").id
    cache.delete(f"user_profile_{user_id}")
    db_session.expunge_all()

    with (
        patch("core.models.user.get_bot") as mock_get_bot,
        test_app.test_request_context("/api/v1/stats/"),
    ):
        test_app.preprocess_request()
        loaded = db_session.get(User, user_id)
        test_app.do_teardown_request()

    mock_get_bot.return_value.get_user.assert_not_called()
    assert loaded.name == "Stored"


@pytest.mark.parametrize("path", ADMIN_LIST_ROUTES)
def test_admin_view_requires_admin_user(client, path):
    with client.session_transaction() as sess:
        sess["user_id"] = "some_user"
        sess["is_admin"] = False

    response = client.get(path)
    assert response.status_code == 403


@pytest.mark.parametrize("path", ADMIN_LIST_ROUTES)
def test_admin_view_accessible_to_admin(admin_client, db_session, path):
    response = admin_client.get(path)
    assert response.status_code == 200


# -- Granular permissions (RBAC) ---------------------------------------------


def _delegated_client(test_app, permissions):
    """Return a client whose session is a non-admin holding ``permissions``."""
    client = test_app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = "delegate"
        sess["is_admin"] = False
        sess["permissions"] = list(permissions)
    return client


def test_delegated_user_reaches_granted_section(test_app, db_session):
    """A non-admin with media.upload can open the media library."""
    client = _delegated_client(test_app, ["media.upload"])
    assert client.get("/admin/media/").status_code == 200


def test_delegated_user_blocked_from_other_section(test_app, db_session):
    """A non-admin with only media.upload is blocked from the site pages."""
    client = _delegated_client(test_app, ["media.upload"])
    assert client.get("/admin/site/pages/").status_code == 403


def test_user_without_grants_bounced_from_admin(test_app, db_session):
    """A logged-in user with no grants cannot reach the admin panel at all."""
    client = _delegated_client(test_app, [])
    assert client.get("/admin/media/").status_code == 403


def test_delegated_sidebar_lists_only_granted_sections(test_app, db_session):
    """The admin sidebar for a delegated user shows only their sections."""
    client = _delegated_client(test_app, ["media.upload"])
    body = client.get("/admin/media/").data.decode()
    assert 'href="/admin/media/"' in body
    assert 'href="/admin/systems/"' not in body
    assert 'href="/admin/settings/"' not in body


def test_delegated_menu_shows_only_groups_with_sections(test_app, db_session):
    """Groups without any granted section are hidden from a delegated user."""
    client = _delegated_client(test_app, ["media.upload"])
    body = client.get("/admin/media/").data.decode()
    assert '<li class="menu-title">Site</li>' in body
    assert '<li class="menu-title">Parties</li>' not in body
    assert '<li class="menu-title">Communauté</li>' not in body


def test_sidebar_highlights_the_section_of_a_sub_page(admin_client, db_session):
    """A section stays highlighted on its sub-pages, the longest match winning."""
    body = admin_client.get("/admin/site/redirects/").data.decode()
    current = body.split('aria-current="page"')[0].rsplit("<a ", 1)[1]
    assert 'href="/admin/site/pages/"' in current


def test_active_admin_href_picks_the_longest_prefix():
    """The highlight goes to the deepest section path, ``active_on`` prefixes included."""
    from qm.views.admin import active_admin_href

    assert active_admin_href("/admin/discord/tasks/3/retry") == "/admin/discord/tasks/"
    assert active_admin_href("/admin/discord/compose") == "/admin/discord/"
    assert active_admin_href("/admin/site/redirects/") == "/admin/site/pages/"
    assert active_admin_href("/admin/") is None


def test_visible_admin_groups_filters_sections():
    """Sections are filtered per permission and empty groups dropped."""
    from qm.views.admin import ADMIN_GROUPS, visible_admin_groups

    assert visible_admin_groups(True, []) == ADMIN_GROUPS
    groups = visible_admin_groups(False, ["app_log.view"])
    assert [g["label"] for g in groups] == ["Système"]
    assert [s["href"] for s in groups[0]["sections"]] == ["/admin/app-logs/"]

"""The articles' templates endpoints: /site/post-templates/ and /site/announce-channels/"""

import pytest

from core.models import PostTemplate
from core.services.permission import PermissionService
from tests.constants import TEST_REGULAR_USER_ID

URL = "/api/v1/site/post-templates/"
BODY = {"name": "API", "title": "Jouer en {mois}", "body_md": "{annee}", "monthly": True}


@pytest.fixture
def editor(api_client, player_headers, db_session):
    """A member holding ``site.edit`` alone."""
    db_session.query(PostTemplate).delete()
    PermissionService().grant("site.edit", "user", TEST_REGULAR_USER_ID)
    return api_client, player_headers


def test_needs_site_edit(api_client, player_headers):
    for url in (URL, "/api/v1/site/announce-channels/"):
        assert api_client.get(url, headers=player_headers).status_code == 403


def test_create_fill_replace_delete(editor):
    client, headers = editor
    created = client.post(URL, json=BODY, headers=headers)
    assert created.status_code == 201
    template = created.get_json()
    one = f"{URL}{template['id']}/"
    assert [t["id"] for t in client.get(URL, headers=headers).get_json()] == [template["id"]]

    filled = client.get(f"{one}filled/?month=2026-11", headers=headers).get_json()
    assert (filled["title"], filled["body_md"]) == ("Jouer en novembre", "2026")
    assert "monthly" not in filled

    changed = client.put(one, json={**BODY, "name": "API 2", "monthly": False}, headers=headers)
    assert (changed.get_json()["name"], changed.get_json()["monthly"]) == ("API 2", False)
    assert client.delete(one, headers=headers).status_code == 204
    assert client.get(one, headers=headers).status_code == 404


@pytest.mark.parametrize("query", ["", "?month=2026-13", "?month=1900-01"])
def test_fill_needs_a_month(editor, query):
    client, headers = editor
    template = client.post(URL, json=BODY, headers=headers).get_json()
    response = client.get(f"{URL}{template['id']}/filled/{query}", headers=headers)
    assert response.status_code == 400


def test_an_unknown_placeholder_is_named(editor):
    client, headers = editor
    body = client.post(URL, json={**BODY, "title": "{jour}"}, headers=headers).get_json()
    assert body["code"] == "UNKNOWN_PLACEHOLDER"
    assert (body["details"]["field"], body["details"]["placeholder"]) == ("title", "{jour}")


def test_announce_channels(editor):
    client, headers = editor
    body = client.get("/api/v1/site/announce-channels/", headers=headers).get_json()
    assert set(body) == {"has_default", "channels"}

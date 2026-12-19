"""The admins' task templates endpoints: /todo-templates/…"""

import pytest

from core.models import TodoTemplate

TEMPLATES = "/api/v1/todo-templates/"
TEMPLATE = {
    "name": "Demande de système",
    "origins": ["message"],
    "keywords": ["système"],
    "steps": ["Créer le système"],
    "button_label": "Créer le système",
    "button_url": "/admin/systems/new?tache={tache}",
}


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", ""), ("POST", ""), ("GET", "1/"), ("PATCH", "1/"), ("DELETE", "1/")],
)
def test_admins_only(api_client, player_headers, method, path):
    refused = api_client.open(TEMPLATES + path, method=method, headers=player_headers, json={})
    assert (refused.status_code, refused.get_json()["code"]) == (403, "ADMIN_REQUIRED")


def test_its_life(admin_api, db_session):
    db_session.query(TodoTemplate).delete()
    client, headers = admin_api

    created = client.post(TEMPLATES, json=TEMPLATE, headers=headers)
    assert created.status_code == 201
    template = created.get_json()
    assert template == {**TEMPLATE, "id": template["id"], "enabled": True}
    path = f"{TEMPLATES}{template['id']}/"
    assert client.get(TEMPLATES, headers=headers).get_json() == [template]
    assert client.get(path, headers=headers).get_json() == template

    changed = client.patch(path, json={"enabled": False}, headers=headers).get_json()
    assert changed == {**template, "enabled": False}
    refused = client.patch(path, json={"keywords": []}, headers=headers)
    assert (refused.status_code, refused.get_json()["details"]["field"]) == (400, "keywords")
    assert client.delete(path, headers=headers).status_code == 204
    assert client.get(path, headers=headers).status_code == 404

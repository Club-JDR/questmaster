"""The Discord categories admin against the live Discord test server.

The browser suite covers the page on a fake Discord (``e2e/discord.spec.ts``); this
scenario drives the same API with the real bot, to check Discord accepts it.

What it creates on Discord carries the run's tag (``tests/discord_live.py``; the
category is named from a name template set by the test) and is deleted at the end
of the session. The database side rolls back with ``db_session``.
"""

import pytest

from config.constants import DISCORD_CHANNEL_TYPE_CATEGORY
from tests.constants import TEST_ADMIN_USER_ID
from tests.discord_live import PREFIX, SLUG_PREFIX

pytestmark = pytest.mark.integration

TEMPLATE = PREFIX + "one-shots {n}"


def test_create_recount_and_untrack_a_category(admin_api, discord_session):
    client, headers = admin_api
    api = "/api/v1/discord"

    response = client.patch(
        f"{api}/category-settings/",
        json={"name_templates": {"oneshot": TEMPLATE}},
        headers=headers,
    )
    assert response.status_code == 200, response.get_json()

    # Created on Discord, named from the template, tracked empty.
    response = client.post(f"{api}/categories/", json={"type": "oneshot"}, headers=headers)
    assert response.status_code == 201, response.get_json()
    category = response.get_json()
    assert (category["type"], category["size"]) == ("oneshot", 0)
    on_discord = discord_session.get_channel(category["id"])
    assert on_discord["type"] == DISCORD_CHANNEL_TYPE_CATEGORY
    assert on_discord["name"].startswith(PREFIX + "one-shots ")
    assert "{n}" not in on_discord["name"]

    # A drifted size is corrected from the channels really in the category.
    discord_session.create_channel(SLUG_PREFIX + "salon", category["id"], None, TEST_ADMIN_USER_ID)
    path = f"{api}/categories/{category['id']}/"
    assert client.patch(path, json={"size": 5}, headers=headers).status_code == 200
    response = client.post(f"{api}/categories/reconcile/", headers=headers)
    assert response.status_code == 200, response.get_json()
    assert {"id": category["id"], "old": 5, "new": 1} in response.get_json()["corrections"]
    assert client.get(path, headers=headers).get_json()["size"] == 1

    # No longer tracked; the Discord category itself is left alone.
    assert client.delete(path, headers=headers).status_code == 204
    assert client.get(path, headers=headers).status_code == 404
    assert discord_session.get_channel(category["id"])["id"] == category["id"]

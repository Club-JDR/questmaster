"""The Discord categories admin against the live Discord test server.

Creating and recounting a category is the one admin action that writes to
Discord, so the browser suite (Discord-free, ``e2e/``) cannot cover it: this
scenario drives the same API the admin page calls with the real bot.

Everything it creates on Discord is a scratch channel of ``tests/api/discord_live.py``
(the category is named from a name template set by the test), swept before the
test (what a crashed run left) and after it, pass or fail. The database side rolls
back with ``db_session``.
"""

import pytest

from config.constants import DISCORD_CHANNEL_TYPE_CATEGORY
from tests.api.discord_live import PREFIX, sweep
from tests.constants import TEST_ADMIN_USER_ID

pytestmark = pytest.mark.integration

TEMPLATE = PREFIX + "one-shots {n}"


@pytest.fixture
def live_discord(discord_session):
    """The live Discord client, with the scenario's channels swept before and after."""
    sweep(discord_session)
    yield discord_session
    sweep(discord_session)


def test_create_recount_and_untrack_a_category(admin_api, live_discord):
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
    on_discord = live_discord.get_channel(category["id"])
    assert on_discord["type"] == DISCORD_CHANNEL_TYPE_CATEGORY
    assert on_discord["name"].startswith(PREFIX + "one-shots ")
    assert "{n}" not in on_discord["name"]

    # A drifted size is corrected from the channels really in the category.
    live_discord.create_channel(PREFIX + "salon", category["id"], None, TEST_ADMIN_USER_ID)
    path = f"{api}/categories/{category['id']}/"
    assert client.patch(path, json={"size": 5}, headers=headers).status_code == 200
    response = client.post(f"{api}/categories/reconcile/", headers=headers)
    assert response.status_code == 200, response.get_json()
    assert {"id": category["id"], "old": 5, "new": 1} in response.get_json()["corrections"]
    assert client.get(path, headers=headers).get_json()["size"] == 1

    # No longer tracked; the Discord category itself is left alone (swept by the fixture).
    assert client.delete(path, headers=headers).status_code == 204
    assert client.get(path, headers=headers).status_code == 404
    assert live_discord.get_channel(category["id"])["id"] == category["id"]

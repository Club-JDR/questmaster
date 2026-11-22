"""The Discord categories admin against the live Discord test server.

Creating and recounting a category is the one admin action that writes to
Discord, so the browser suite (Discord-free, ``e2e/``) cannot cover it: this
scenario drives the same API the admin page calls with the real bot.

Everything it creates on Discord is named with :data:`PREFIX` (the category, from
a name template set by the test) or :data:`CHANNEL_PREFIX` (a text channel in
it), and the ``live_discord`` fixture deletes every such channel before the test
(what a crashed run left) and after it, pass or fail. The database side rolls
back with ``db_session``.
"""

import pytest

from config.constants import DISCORD_CHANNEL_TYPE_CATEGORY
from core.exceptions import DiscordAPIError
from tests.constants import TEST_ADMIN_USER_ID

pytestmark = pytest.mark.integration

PREFIX = "E2E QM "
# Discord lowercases text channel names; the client joins words with hyphens.
CHANNEL_PREFIX = "e2e-qm-"
TEMPLATE = PREFIX + "one-shots {n}"


def _is_ours(channel: dict, categories: set[str]) -> bool:
    if channel["type"] == DISCORD_CHANNEL_TYPE_CATEGORY:
        return channel["name"].startswith(PREFIX)
    return channel.get("parent_id") in categories or channel["name"].startswith(CHANNEL_PREFIX)


def _sweep(discord) -> None:
    """Delete every channel this scenario creates: children first, then categories."""
    channels = discord.list_guild_channels()
    categories = {
        c["id"]
        for c in channels
        if c["type"] == DISCORD_CHANNEL_TYPE_CATEGORY and c["name"].startswith(PREFIX)
    }
    ours = [c for c in channels if _is_ours(c, categories)]
    for channel in sorted(ours, key=lambda c: c["type"] == DISCORD_CHANNEL_TYPE_CATEGORY):
        try:
            discord.delete_channel(channel["id"])
        except DiscordAPIError as error:
            if error.status_code != 404:  # already gone is fine
                raise


@pytest.fixture
def live_discord(discord_session):
    """The live Discord client, with the scenario's channels swept before and after."""
    _sweep(discord_session)
    yield discord_session
    _sweep(discord_session)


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

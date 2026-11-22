"""The admin Discord messages against the live Discord test server.

Sending, editing, moving and deleting a message call Discord at once (a
person-composed message, not state sync): the browser suite (Discord-free,
``e2e/``) cannot cover them, so this scenario drives the API the admin page
calls with the real bot, in two scratch channels (``tests/api/discord_live.py``)
swept before and after. The database side rolls back with ``db_session``.
"""

import pytest

from core.exceptions import DiscordAPIError
from tests.api.discord_live import CHANNEL_PREFIX, PREFIX, sweep
from tests.constants import TEST_ADMIN_USER_ID

pytestmark = pytest.mark.integration

API = "/api/v1/discord"


@pytest.fixture
def scratch_channels(discord_session):
    """Two text channels in a scratch category, swept before and after."""
    sweep(discord_session)
    category = discord_session.create_category(PREFIX + "messages")
    channels = [
        discord_session.create_channel(
            f"{CHANNEL_PREFIX}{name}", category["id"], None, TEST_ADMIN_USER_ID
        )
        for name in ("annonces", "general")
    ]
    yield discord_session, [channel["id"] for channel in channels]
    sweep(discord_session)


def _on_discord(discord, channel_id: str, message_id: str) -> dict | None:
    try:
        return discord._request(
            method="GET", endpoint=f"/channels/{channel_id}/messages/{message_id}"
        )
    except DiscordAPIError as error:
        if error.status_code == 404:
            return None
        raise


def test_send_edit_move_and_delete_a_message(admin_api, scratch_channels):
    client, headers = admin_api
    discord, (first, second) = scratch_channels
    for channel_id, label in ((first, "E2E annonces"), (second, "E2E général")):
        response = client.post(
            f"{API}/channels/", json={"channel_id": channel_id, "label": label}, headers=headers
        )
        assert response.status_code == 201, response.get_json()

    body = {
        "channel_id": first,
        "content": "E2E QM bonjour",
        "embeds": [{"title": "Soirée", "description": "Vendredi", "color": 0xFF8000}],
        "buttons": [{"label": "Voir", "url": "https://questmaster.club-jdr.fr/"}],
    }
    response = client.post(f"{API}/messages/", json=body, headers=headers)
    assert response.status_code == 201, response.get_json()
    message = response.get_json()
    sent = _on_discord(discord, first, message["discord_msg_id"])
    assert sent["content"] == "E2E QM bonjour"
    assert sent["embeds"][0]["title"] == "Soirée"

    # Edited in place.
    path = f"{API}/messages/{message['id']}/"
    response = client.put(path, json={**body, "content": "E2E QM modifié"}, headers=headers)
    assert response.status_code == 200, response.get_json()
    assert _on_discord(discord, first, message["discord_msg_id"])["content"] == "E2E QM modifié"

    # Moved: sent again in the other channel, the old one deleted.
    response = client.put(path, json={**body, "channel_id": second}, headers=headers)
    assert response.status_code == 200, response.get_json()
    moved = response.get_json()
    assert moved["channel_id"] == second
    assert _on_discord(discord, first, message["discord_msg_id"]) is None
    assert _on_discord(discord, second, moved["discord_msg_id"])["content"] == "E2E QM bonjour"

    # Deleted on Discord too.
    assert client.delete(path, headers=headers).status_code == 204
    assert _on_discord(discord, second, moved["discord_msg_id"]) is None

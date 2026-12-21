"""Unit tests for the low-level Discord client (no live Discord required).

These mock the HTTP layer (``Discord._request``) to assert endpoint and payload
shaping for the channel-permission and role-related helpers.
"""

import json
from unittest.mock import Mock, patch

import pytest
import requests

from config.constants import (
    DISCORD_NAME_MAX,
    DISCORD_POOL_MAXSIZE,
    DISCORD_REQUEST_TIMEOUT,
    GM_ROLE_PERMISSION,
    PLAYER_ROLE_PERMISSION,
)
from core.client.discord import Discord
from core.client.picture import Picture
from core.exceptions import DiscordAPIError


@pytest.fixture
def client():
    """A Discord client with a fixed guild id and token."""
    return Discord(guild_id="guild_1", bot_token="token")


class TestConnectionPooling:
    def test_session_is_pooled_and_reused_across_calls(self, client):
        """One Session (with a bounded connection pool) is reused, not recreated per call."""
        assert isinstance(client._session, requests.Session)
        adapter = client._session.get_adapter("https://discord.com")
        assert adapter.poolmanager.connection_pool_kw.get("maxsize") == DISCORD_POOL_MAXSIZE

        response = Mock(status_code=200, content=b"{}", ok=True)
        response.json.return_value = {}
        with patch.object(client._session, "request", return_value=response):
            client._request("GET", "/guilds/guild_1")
            same_session = client._session
            client._request("GET", "/guilds/guild_1")

        assert client._session is same_session


class TestRequestTimeout:
    def test_passes_timeout_to_requests(self, client):
        """Every outbound call carries the (connect, read) timeout tuple."""
        response = Mock(status_code=200, content=b"{}", ok=True)
        response.json.return_value = {}
        with patch.object(client._session, "request", return_value=response) as req:
            client._request("GET", "/guilds/guild_1")

        assert req.call_args.kwargs["timeout"] == DISCORD_REQUEST_TIMEOUT

    def test_network_failure_raises_discord_api_error(self, client):
        """A timeout/connection error is surfaced as DiscordAPIError, not a raw 500."""
        with patch.object(
            client._session,
            "request",
            side_effect=requests.exceptions.Timeout("timed out"),
        ):
            with pytest.raises(DiscordAPIError):
                client._request("GET", "/guilds/guild_1")


class TestRateLimit:
    def test_retries_after_rate_limit_within_cap(self, client):
        """A 429 with retry_after under the cap is waited out and the call retried."""
        rate_limited = Mock(status_code=429, ok=False)
        rate_limited.json.return_value = {"retry_after": 1.5}
        ok = Mock(status_code=200, content=b"{}", ok=True)
        ok.json.return_value = {}

        with (
            patch.object(client._session, "request", side_effect=[rate_limited, ok]),
            patch("core.client.discord.time.sleep") as sleep,
        ):
            client._request("GET", "/guilds/guild_1")

        sleep.assert_called_once_with(1.5)

    def test_raises_instead_of_sleeping_past_the_cap(self, client):
        """A retry_after above the cap fails fast instead of blocking the worker."""
        rate_limited = Mock(status_code=429, ok=False)
        rate_limited.json.return_value = {"retry_after": 45}

        with (
            patch.object(client._session, "request", return_value=rate_limited),
            patch("core.client.discord.time.sleep") as sleep,
        ):
            with pytest.raises(DiscordAPIError):
                client._request("GET", "/guilds/guild_1")

        sleep.assert_not_called()

    def test_exhausts_rate_limit_budget_then_raises(self, client):
        """A run of 429s past the retry budget gives up instead of looping forever.

        The rate-limit retry budget is its own counter, so this also pins that
        a persistent run of 429s can't be misreported as a generic failure —
        it still raises DiscordAPIError(status_code=429).
        """
        rate_limited = Mock(status_code=429, ok=False)
        rate_limited.json.return_value = {"retry_after": 1}

        with (
            patch.object(client._session, "request", return_value=rate_limited) as req,
            patch("core.client.discord.time.sleep") as sleep,
        ):
            with pytest.raises(DiscordAPIError) as exc_info:
                client._request("GET", "/guilds/guild_1", max_rate_limit_retries=3)

        assert exc_info.value.status_code == 429
        # 1 initial attempt + 3 retries, all rate limited.
        assert req.call_count == 4
        assert sleep.call_count == 3

    def test_rate_limit_retries_dont_consume_a_real_attempt(self, client):
        """A single rate limit followed by a real failure surfaces that failure.

        The 429 branch and the real-attempt handling are independent: a 429
        never counts against (or gets confused with) whatever happens on the
        actual request that eventually goes through.
        """
        rate_limited = Mock(status_code=429, ok=False)
        rate_limited.json.return_value = {"retry_after": 1}
        server_error = Mock(status_code=500, ok=False)
        server_error.json.return_value = {"message": "Internal Server Error"}

        with (
            patch.object(client._session, "request", side_effect=[rate_limited, server_error]),
            patch("core.client.discord.time.sleep"),
        ):
            with pytest.raises(DiscordAPIError) as exc_info:
                client._request("GET", "/guilds/guild_1")

        assert exc_info.value.status_code == 500


class TestCreateChannel:
    def test_includes_role_overwrite_when_role_given(self, client):
        """Role mode adds a player-role overwrite alongside @everyone and GM."""
        with patch.object(Discord, "_request", return_value={"id": "chan"}) as req:
            client.create_channel("My Game", "cat_1", "role_9", "gm_1")

        payload = req.call_args.kwargs["json"]
        overwrites = payload["permission_overwrites"]
        assert {"id": "role_9", "type": 0, "allow": PLAYER_ROLE_PERMISSION} in overwrites
        assert {"id": "guild_1", "type": 0, "deny": "1024"} in overwrites
        assert {"id": "gm_1", "type": 1, "allow": GM_ROLE_PERMISSION} in overwrites

    def test_omits_role_overwrite_in_direct_mode(self, client):
        """Direct mode (role_id=None) creates only @everyone and GM overwrites."""
        with patch.object(Discord, "_request", return_value={"id": "chan"}) as req:
            client.create_channel("My Game", "cat_1", None, "gm_1")

        overwrites = req.call_args.kwargs["json"]["permission_overwrites"]
        assert len(overwrites) == 2
        assert all(o["id"] != "role_9" for o in overwrites)
        assert {"id": "guild_1", "type": 0, "deny": "1024"} in overwrites

    def test_truncates_name_over_discord_limit(self, client):
        """A name over Discord's limit is clipped rather than sent as-is.

        Safety net for names that slip past upstream length guards (e.g. a
        slug written before ``MAX_SLUG_LENGTH`` was enforced).
        """
        long_name = "x" * (DISCORD_NAME_MAX + 50)
        with patch.object(Discord, "_request", return_value={"id": "chan"}) as req:
            client.create_channel(long_name, "cat_1", None, "gm_1")

        assert len(req.call_args.kwargs["json"]["name"]) == DISCORD_NAME_MAX


class TestChannelPermissions:
    def test_set_channel_permission(self, client):
        """set_channel_permission PUTs an allow/type overwrite for the member."""
        with patch.object(Discord, "_request", return_value={}) as req:
            client.set_channel_permission("chan_1", "user_1", PLAYER_ROLE_PERMISSION)

        assert req.call_args.kwargs["endpoint"] == "/channels/chan_1/permissions/user_1"
        assert req.call_args.kwargs["method"] == "PUT"
        assert req.call_args.kwargs["json"] == {"allow": PLAYER_ROLE_PERMISSION, "type": 1}

    def test_delete_channel_permission(self, client):
        """delete_channel_permission DELETEs the member overwrite."""
        with patch.object(Discord, "_request", return_value={}) as req:
            client.delete_channel_permission("chan_1", "user_1")

        assert req.call_args.kwargs["endpoint"] == "/channels/chan_1/permissions/user_1"
        assert req.call_args.kwargs["method"] == "DELETE"


class TestRolesAndMessages:
    def test_create_role_truncates_name_over_discord_limit(self, client):
        """A role name over Discord's limit is clipped rather than sent as-is."""
        long_name = "PJ_" + "x" * DISCORD_NAME_MAX
        with patch.object(Discord, "_request", return_value={"id": "role"}) as req:
            client.create_role(long_name, PLAYER_ROLE_PERMISSION, 0)

        assert len(req.call_args.kwargs["json"]["name"]) == DISCORD_NAME_MAX

    def test_create_role_makes_game_names_ascii(self, client):
        """A game role's name is sent ASCII, spaces as underscores."""
        with patch.object(Discord, "_request", return_value={"id": "role"}) as req:
            client.create_role("PJ_Étoile noire", PLAYER_ROLE_PERMISSION, 0)

        assert req.call_args.kwargs["json"]["name"] == "PJ_Etoile_noire"

    def test_create_role_keeps_an_exact_name(self, client):
        """The members' season role keeps its accents and spaces."""
        with patch.object(Discord, "_request", return_value={"id": "role"}) as req:
            client.create_role("Adhérent·es 2027", "0", 0, exact_name=True)

        assert req.call_args.kwargs["json"]["name"] == "Adhérent·es 2027"

    def test_list_roles(self, client):
        """list_roles fetches the guild roles list."""
        with patch.object(Discord, "_request", return_value=[{"id": "1"}]) as req:
            assert client.list_roles() == [{"id": "1"}]

        assert req.call_args.kwargs["endpoint"] == "/guilds/guild_1/roles"

    def test_get_role_returns_matching_role(self, client):
        """get_role returns the role dict matching the requested id."""
        roles = [{"id": "1", "name": "GM"}, {"id": "2", "name": "Player"}]
        with patch.object(Discord, "_request", return_value=roles):
            assert client.get_role("2") == {"id": "2", "name": "Player"}

    def test_get_role_raises_for_unknown_role(self, client):
        """get_role raises DiscordAPIError instead of a silent fallback dict.

        Callers can't tell success from failure on a magic {"message": ...}
        value; raising lets them use the normal DiscordAPIError handling.
        """
        with patch.object(Discord, "_request", return_value=[{"id": "1"}]):
            with pytest.raises(DiscordAPIError):
                client.get_role("unknown_id")

    def test_update_role_color(self, client):
        """update_role_color PATCHes the role with the new color."""
        with patch.object(Discord, "_request", return_value={"id": "role_9"}) as req:
            client.update_role_color("role_9", 0x0D6EFD)

        assert req.call_args.kwargs["endpoint"] == "/guilds/guild_1/roles/role_9"
        assert req.call_args.kwargs["method"] == "PATCH"
        assert req.call_args.kwargs["json"] == {"color": 0x0D6EFD}

    def test_list_pins_reads_every_page(self, client):
        """list_pins follows has_more, from the oldest pin of each page."""
        pages = [
            {"items": [{"pinned_at": "t2", "message": {"id": "b"}}], "has_more": True},
            {"items": [{"pinned_at": "t1", "message": {"id": "a"}}], "has_more": False},
        ]
        with patch.object(Discord, "_request", side_effect=pages) as req:
            assert client.list_pins("chan_1") == [{"id": "b"}, {"id": "a"}]

        first, second = (call.kwargs for call in req.call_args_list)
        assert first["endpoint"] == "/channels/chan_1/messages/pins"
        assert first["params"] == {"limit": 50}
        assert second["params"] == {"limit": 50, "before": "t2"}

    def test_rename_role_and_channel(self, client):
        """rename_role and rename_channel PATCH the new name."""
        with patch.object(Discord, "_request", return_value={}) as req:
            client.rename_role("role_9", "PJ_x")
            client.rename_channel("chan_1", "x")

        role, channel = (call.kwargs for call in req.call_args_list)
        assert role["endpoint"] == "/guilds/guild_1/roles/role_9"
        assert role["json"] == {"name": "PJ_x"}
        assert channel["endpoint"] == "/channels/chan_1"
        assert channel["json"] == {"name": "x"}
        assert role["method"] == channel["method"] == "PATCH"

    def test_update_channel_parent(self, client):
        """update_channel_parent PATCHes the channel with the new parent_id."""
        with patch.object(Discord, "_request", return_value={"id": "chan_1"}) as req:
            client.update_channel_parent("chan_1", "cat_2")

        assert req.call_args.kwargs["endpoint"] == "/channels/chan_1"
        assert req.call_args.kwargs["method"] == "PATCH"
        assert req.call_args.kwargs["json"] == {"parent_id": "cat_2"}

    def test_send_message_forwards_allowed_mentions(self, client):
        """allowed_mentions is included in the message payload when provided."""
        allowed = {"parse": ["users", "roles"]}
        with patch.object(Discord, "_request", return_value={"id": "m"}) as req:
            client.send_message("hi", "chan_1", allowed_mentions=allowed)

        assert req.call_args.kwargs["json"]["allowed_mentions"] == allowed

    def test_send_message_omits_allowed_mentions_by_default(self, client):
        """No allowed_mentions key is sent when not provided."""
        with patch.object(Discord, "_request", return_value={"id": "m"}) as req:
            client.send_message("hi", "chan_1")

        assert "allowed_mentions" not in req.call_args.kwargs["json"]


def test_a_picture_is_uploaded_with_its_message():
    """Multipart, as Discord wants it: the message in ``payload_json``, the file beside."""
    client = Discord("guild", "token")
    response = Mock(status_code=200)
    with patch.object(client._session, "request", return_value=response) as request:
        client.create_message(
            "42", content="Fait", picture=Picture("reponse.gif", b"GIF89a", "image/gif")
        )

    sent = request.call_args.kwargs
    prepared = requests.Request(
        "POST",
        "https://discord.test",
        headers=sent["headers"],
        data=sent["data"],
        files=sent["files"],
    ).prepare()
    assert prepared.headers["Content-Type"].startswith("multipart/form-data; boundary=")
    assert json.loads(sent["data"]["payload_json"]) == {"content": "Fait"}
    assert b'name="files[0]"; filename="reponse.gif"' in prepared.body
    assert client.headers["Content-Type"] == "application/json"


def test_create_forum_post_opens_a_thread_with_its_first_message():
    client = Discord("guild", "token")
    message = {"content": "Bonjour", "allowed_mentions": {"parse": []}}
    with patch.object(client, "_request", return_value={"id": "7"}) as request:
        assert client.create_forum_post("42", "Modération : Loup", message) == {"id": "7"}

    request.assert_called_once_with(
        endpoint="/channels/42/threads",
        method="POST",
        json={"name": "Modération : Loup", "message": message},
    )

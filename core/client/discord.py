"""Discord API client for low-level HTTP operations.

This module provides the low-level Discord API client with HTTP request handling,
rate limiting, and retry logic. Business logic should use DiscordService instead.
"""

import json as jsonlib
import logging
import time
from urllib.parse import quote

import requests
from requests.adapters import HTTPAdapter
from unidecode import unidecode

from config.constants import (
    DISCORD_API_BASE_URL,
    DISCORD_CHANNEL_TYPE_CATEGORY,
    DISCORD_NAME_MAX,
    DISCORD_POOL_MAXSIZE,
    DISCORD_RATE_LIMIT_MAX_RETRIES,
    DISCORD_RATE_LIMIT_MAX_WAIT,
    DISCORD_REQUEST_TIMEOUT,
    GM_ROLE_PERMISSION,
    PLAYER_ROLE_PERMISSION,
)
from core.client.picture import Picture
from core.exceptions import DiscordAPIError

logger = logging.getLogger(__name__)


class Discord:
    """Low-level Discord API client.

    Handles HTTP requests to the Discord API with retry logic and rate limiting.
    For business logic, use DiscordService which wraps this client.

    Attributes:
        guild_id: The Discord guild (server) ID.
        authorization: The bot token for authentication.
        headers: HTTP headers for API requests.
    """

    def __init__(self, guild_id, bot_token):
        self.guild_id = guild_id
        self.authorization = bot_token
        self.headers = self._make_headers(self.authorization)
        # One pooled connection kept alive across calls instead of a fresh
        # TCP+TLS handshake (~100-300ms) per request.
        self._session = requests.Session()
        adapter = HTTPAdapter(pool_maxsize=DISCORD_POOL_MAXSIZE)
        self._session.mount("https://", adapter)

    def _make_headers(self, authorization=""):
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "authorization": f"Bot {authorization}",
        }
        return headers

    def _truncate_name(self, name: str) -> str:
        """Clip a role/channel name to Discord's name length limit.

        Upstream callers are expected to already stay under the limit (see
        ``MAX_SLUG_LENGTH``); this is a last-resort safety net so a name that
        slips through (e.g. legacy data predating that guard) gets a working,
        if truncated, Discord resource instead of an API error.

        Args:
            name: Proposed role or channel name.

        Returns:
            The name unchanged, or clipped to ``DISCORD_NAME_MAX`` characters.
        """
        if len(name) <= DISCORD_NAME_MAX:
            return name
        logger.warning(f"Discord name exceeds {DISCORD_NAME_MAX} chars, truncating: {name!r}")
        return name[:DISCORD_NAME_MAX]

    def _request(
        self,
        method,
        endpoint,
        *,
        json=None,
        params=None,
        reason=None,
        picture=None,
        max_rate_limit_retries=DISCORD_RATE_LIMIT_MAX_RETRIES,
    ):
        """Generic helper for all HTTP requests with retry + error handling.

        A 429 response is waited out and retried, up to ``max_rate_limit_retries``
        times — its own budget, independent of anything else, since rate limiting
        is expected/routine rather than a failure. Any other outcome (success,
        network error, non-429 error status) is settled on the one real attempt;
        those are not retried (a persistent 5xx or connection error surfaces
        immediately as ``DiscordAPIError`` rather than being silently absorbed
        into the rate-limit budget or vice versa).
        """
        url = f"{DISCORD_API_BASE_URL}{endpoint}"
        headers = dict(self.headers)
        if reason:
            headers["X-Audit-Log-Reason"] = reason
        body = {"json": json}
        if picture:
            del headers["Content-Type"]  # multipart: requests writes it, with its boundary
            body = {
                "data": {"payload_json": jsonlib.dumps(json)},
                "files": {"files[0]": (picture.name, picture.content, picture.content_type)},
            }

        rate_limit_retries_left = max_rate_limit_retries

        while True:
            r = self._send(method, url, headers, body, params)

            if r.status_code == 429:
                retry_after = self._resolve_retry_after(
                    r, rate_limit_retries_left, max_rate_limit_retries
                )
                rate_limit_retries_left -= 1
                logger.warning("Rate limited by Discord. Retrying after %.2f s...", retry_after)
                time.sleep(retry_after)
                continue

            return self._parse_response(r)

    def _send(self, method, url, headers, body, params):
        """Issue the one real HTTP attempt, translating network failures.

        Args:
            method: HTTP method.
            url: Full request URL.
            headers: Request headers.
            body: The body, as arguments of ``requests`` (``json``, or ``data`` and ``files``).
            params: Query params, or None.

        Returns:
            The raw ``requests.Response``.

        Raises:
            DiscordAPIError: If the request fails at the network level
                (timeout, connection refused, DNS...).
        """
        try:
            return self._session.request(
                method,
                url,
                headers=headers,
                params=params,
                timeout=DISCORD_REQUEST_TIMEOUT,
                **body,
            )
        except requests.RequestException as exc:
            # Surface it as the same DiscordAPIError callers already catch,
            # instead of an unhandled 500.
            raise DiscordAPIError(f"Discord request failed: {exc}", status_code=503) from exc

    def _resolve_retry_after(self, r, retries_left, max_retries) -> float:
        """Validate a 429 response and return how long to wait before retrying.

        Args:
            r: The 429 ``requests.Response``.
            retries_left: Rate-limit retries remaining before this attempt.
            max_retries: The budget's configured ceiling (for the error message).

        Returns:
            Seconds to sleep before retrying.

        Raises:
            DiscordAPIError: If the requested wait exceeds the configured cap,
                or the retry budget is exhausted.
        """
        data = r.json()
        retry_after = float(data.get("retry_after", 1))
        if retry_after > DISCORD_RATE_LIMIT_MAX_WAIT:
            raise DiscordAPIError(
                f"Discord rate limit retry_after ({retry_after:.2f}s) exceeds the "
                f"{DISCORD_RATE_LIMIT_MAX_WAIT}s cap",
                status_code=429,
            )
        if retries_left <= 0:
            raise DiscordAPIError(
                f"Discord rate-limited the request {max_retries} times in a row",
                status_code=429,
            )
        return retry_after

    def _parse_response(self, r):
        """Turn a non-429 response into the decoded payload, or raise on failure.

        Args:
            r: The ``requests.Response`` to parse.

        Returns:
            The decoded JSON body, or ``{}`` for a 204/empty response.

        Raises:
            DiscordAPIError: If the response status is not a success code.
        """
        if not r.ok:
            try:
                err_json = r.json()
            except Exception:
                err_json = {"message": r.text}
            raise DiscordAPIError(
                err_json.get("message", "Unknown error"),
                status_code=r.status_code,
                response=err_json,
            )

        # Some endpoints return 204 No Content
        if r.status_code == 204 or not r.content:
            return {}

        return r.json()

    def get_user(self, user_id: str) -> dict:
        """Fetch a guild member's data from Discord.

        Args:
            user_id: Discord user ID.

        Returns:
            Dict with member data including user, nick, and roles.
        """
        return self._request(endpoint=f"/guilds/{self.guild_id}/members/{user_id}", method="GET")

    def send_message(
        self,
        content: str,
        channel_id: str,
        allowed_mentions: dict | None = None,
        components: list | None = None,
    ) -> dict:
        """Send a text message to a Discord channel.

        Args:
            content: Message content string.
            channel_id: Target channel ID.
            allowed_mentions: Optional Discord ``allowed_mentions`` object controlling
                which mentions in ``content`` actually ping (e.g.
                ``{"parse": ["users", "roles"]}``).
            components: Optional Discord ``components`` list (action rows of buttons).

        Returns:
            Dict with the created message data.
        """
        payload = {
            "content": content,
        }
        if allowed_mentions is not None:
            payload["allowed_mentions"] = allowed_mentions
        if components is not None:
            payload["components"] = components
        return self._request(
            endpoint=f"/channels/{channel_id}/messages", method="POST", json=payload
        )

    def delete_message(self, msg_id: str, channel_id: str) -> dict:
        """Delete a message from a Discord channel.

        Args:
            msg_id: Message ID to delete.
            channel_id: Channel containing the message.
        """
        return self._request(endpoint=f"/channels/{channel_id}/messages/{msg_id}", method="DELETE")

    def create_message(
        self,
        channel_id: str,
        *,
        content: str | None = None,
        embeds: list | None = None,
        components: list | None = None,
        allowed_mentions: dict | None = None,
        reply_to: str | None = None,
        picture: Picture | None = None,
    ) -> dict:
        """Create a message with any combination of content, embeds and buttons.

        Args:
            channel_id: Target channel ID.
            content: Plain-text body, or None to omit.
            embeds: List of embed dicts (Discord caps a message at 10), or None.
            components: Discord ``components`` list (action rows of buttons), or None.
            allowed_mentions: Which mentions in ``content`` actually ping, or None.
            reply_to: Message of the channel it answers (refused if deleted), or None.
            picture: File to attach; an embed shows it as ``attachment://<its name>``.

        Returns:
            Dict with the created message data.
        """
        payload: dict = {}
        if reply_to is not None:
            payload["message_reference"] = {"message_id": reply_to}
        if content is not None:
            payload["content"] = content
        if embeds is not None:
            payload["embeds"] = embeds
        if components is not None:
            payload["components"] = components
        if allowed_mentions is not None:
            payload["allowed_mentions"] = allowed_mentions
        return self._request(
            endpoint=f"/channels/{channel_id}/messages",
            method="POST",
            json=payload,
            picture=picture,
        )

    def create_forum_post(
        self, forum_id: str, name: str, message: dict, applied_tags: list[str] | None = None
    ) -> dict:
        """Open a post (a thread) in a forum channel, with its first message.

        Args:
            forum_id: The forum channel.
            name: The post's title (100 characters at most).
            message: Its first message: ``content``, ``embeds``, ``allowed_mentions``…
            applied_tags: Ids of the forum's tags it carries, five at most.

        Returns:
            The thread's data: its ``id`` is the post's.
        """
        body: dict = {"name": name, "message": message}
        if applied_tags:
            body["applied_tags"] = applied_tags
        return self._request(endpoint=f"/channels/{forum_id}/threads", method="POST", json=body)

    def modify_channel(self, channel_id: str, **fields) -> dict:
        """Change a channel, a thread or a forum: its name, a post's tags, whether it is archived…

        Args:
            channel_id: The channel.
            **fields: What changes, as Discord names it (``name``, ``applied_tags``,
                ``archived``, a forum's ``available_tags``…).

        Returns:
            The channel as it now is.
        """
        return self._request(endpoint=f"/channels/{channel_id}", method="PATCH", json=fields)

    def list_messages(self, channel_id: str, limit: int = 50) -> list[dict]:
        """The last messages of a channel or a thread.

        Args:
            channel_id: The channel.
            limit: How many, 100 at most.

        Returns:
            The messages, the latest first.
        """
        return self._request(
            endpoint=f"/channels/{channel_id}/messages",
            method="GET",
            params={"limit": limit},
        )

    def add_own_reaction(self, msg_id: str, channel_id: str, emoji: str) -> dict:
        """React to a message, as the bot (nothing changes if it already did).

        Args:
            msg_id: Message to react to.
            channel_id: Channel containing it.
            emoji: A Unicode emoji.
        """
        path = f"/channels/{channel_id}/messages/{msg_id}/reactions/{quote(emoji)}/@me"
        return self._request(endpoint=path, method="PUT")

    def remove_own_reaction(self, msg_id: str, channel_id: str, emoji: str) -> dict:
        """Take back the bot's reaction to a message.

        Args:
            msg_id: The message.
            channel_id: Channel containing it.
            emoji: A Unicode emoji.
        """
        path = f"/channels/{channel_id}/messages/{msg_id}/reactions/{quote(emoji)}/@me"
        return self._request(endpoint=path, method="DELETE")

    def update_message(
        self,
        msg_id: str,
        channel_id: str,
        *,
        content: str | None = None,
        embeds: list | None = None,
        components: list | None = None,
    ) -> dict:
        """Edit a message's content, embeds and/or buttons.

        Any argument left as None is omitted from the payload (unchanged); pass an
        empty string/list to clear a field.

        Args:
            msg_id: Message ID to edit.
            channel_id: Channel containing the message.
            content: New plain-text body (``""`` to clear), or None to leave as-is.
            embeds: New list of embed dicts (``[]`` to clear), or None.
            components: New ``components`` list (``[]`` to clear), or None.

        Returns:
            Dict with the updated message data.
        """
        payload: dict = {}
        if content is not None:
            payload["content"] = content
        if embeds is not None:
            payload["embeds"] = embeds
        if components is not None:
            payload["components"] = components
        return self._request(
            endpoint=f"/channels/{channel_id}/messages/{msg_id}",
            method="PATCH",
            json=payload,
        )

    def send_embed_message(
        self, embed: dict, channel_id: str, components: list | None = None
    ) -> dict:
        """Send a single-embed message to a Discord channel.

        Args:
            embed: Embed dict following Discord embed structure.
            channel_id: Target channel ID.
            components: Optional Discord ``components`` list (action rows of buttons).

        Returns:
            Dict with the created message data.
        """
        return self.create_message(channel_id, embeds=[embed], components=components)

    def edit_message(
        self, msg_id: str, content: str, channel_id: str, components: list | None = None
    ) -> dict:
        """Edit the text content of an existing message.

        Args:
            msg_id: Message ID to edit.
            content: New message content string.
            channel_id: Channel containing the message.
            components: Optional Discord ``components`` list. Pass ``[]`` to clear
                any existing buttons.

        Returns:
            Dict with the updated message data.
        """
        return self.update_message(msg_id, channel_id, content=content, components=components)

    def edit_embed_message(
        self, msg_id: str, embed: dict, channel_id: str, components: list | None = None
    ) -> dict:
        """Edit an existing message to a single embed.

        Args:
            msg_id: Message ID to edit.
            embed: Updated embed dict.
            channel_id: Channel containing the message.
            components: Optional Discord ``components`` list. Pass ``[]`` to clear
                any existing buttons.

        Returns:
            Dict with the updated message data.
        """
        return self.update_message(msg_id, channel_id, embeds=[embed], components=components)

    def pin_message(self, msg_id: str, channel_id: str) -> dict:
        """Pin an existing message.

        Args:
            msg_id: Message ID to pin.
            channel_id: Channel containing the message.
        """
        return self._request(
            endpoint=f"/channels/{channel_id}/messages/pins/{msg_id}",
            method="PUT",
        )

    def list_pins(self, channel_id: str) -> list[dict]:
        """Fetch every pinned message of a channel, latest pin first.

        Args:
            channel_id: Channel whose pins are listed.

        Returns:
            List of message dicts.
        """
        messages: list[dict] = []
        params: dict = {"limit": 50}
        while True:
            page = self._request(
                endpoint=f"/channels/{channel_id}/messages/pins", method="GET", params=params
            )
            items = page["items"]
            messages += [item["message"] for item in items]
            if not items or not page["has_more"]:
                return messages
            params = {"limit": 50, "before": items[-1]["pinned_at"]}

    def register_guild_commands(self, application_id: str, commands: list[dict]) -> list:
        """Bulk-overwrite this guild's application (slash) commands.

        Args:
            application_id: The Discord application (client) ID.
            commands: List of application-command definitions.

        Returns:
            The list of registered command objects returned by Discord.
        """
        return self._request(
            endpoint=f"/applications/{application_id}/guilds/{self.guild_id}/commands",
            method="PUT",
            json=commands,
        )

    def create_followup_message(
        self,
        application_id: str,
        interaction_token: str,
        content: str,
        *,
        ephemeral: bool = True,
    ) -> dict:
        """Post a follow-up message to a (usually deferred) interaction.

        Args:
            application_id: The Discord application (client) ID.
            interaction_token: The interaction token (valid ~15 minutes).
            content: Message text.
            ephemeral: If True, only the invoking user sees the message (flag 64).

        Returns:
            Dict with the created message data.
        """
        payload: dict = {"content": content}
        if ephemeral:
            payload["flags"] = 64
        return self._request(
            endpoint=f"/webhooks/{application_id}/{interaction_token}",
            method="POST",
            json=payload,
        )

    def create_channel(
        self, channel_name: str, parent_id: str, role_id: str | None, gm_id: str
    ) -> dict:
        """Create a text channel in the guild with permission overwrites.

        Args:
            channel_name: Display name for the channel.
            parent_id: Parent category ID.
            role_id: Player role ID for permission overwrites, or None to create
                the channel without a player-role overwrite (direct-permission mode,
                where players are granted access individually).
            gm_id: GM user ID for elevated permissions.

        Returns:
            Dict with the created channel data.
        """
        permission_overwrites = [
            {"id": self.guild_id, "type": 0, "deny": "1024"},
            {"id": gm_id, "type": 1, "allow": GM_ROLE_PERMISSION},
        ]
        if role_id:
            permission_overwrites.insert(
                0, {"id": role_id, "type": 0, "allow": PLAYER_ROLE_PERMISSION}
            )
        payload = {
            "name": self._truncate_name("-".join(unidecode(channel_name).split())),
            "type": 0,
            "parent_id": parent_id,
            "permission_overwrites": permission_overwrites,
        }
        return self._request(
            endpoint=f"/guilds/{self.guild_id}/channels", method="POST", json=payload
        )

    def create_category(self, name: str) -> dict:
        """Create a category channel (type 4) in the guild.

        Unlike :meth:`create_channel`, the name is sent verbatim (no unidecode /
        hyphen-join) so emoji category names are preserved.

        Args:
            name: Display name for the category (kept as-is, emojis included).

        Returns:
            Dict with the created category data (including ``id``).
        """
        payload = {"name": name, "type": DISCORD_CHANNEL_TYPE_CATEGORY}
        return self._request(
            endpoint=f"/guilds/{self.guild_id}/channels", method="POST", json=payload
        )

    def list_guild_channels(self) -> list:
        """Fetch every channel in the guild.

        Returns:
            List of channel dicts as returned by the Discord API.
        """
        return self._request(endpoint=f"/guilds/{self.guild_id}/channels", method="GET")

    def list_active_threads(self) -> list[dict]:
        """Fetch the guild's active threads, forum posts included.

        Returns:
            The threads, each with its ``parent_id``.
        """
        found = self._request(endpoint=f"/guilds/{self.guild_id}/threads/active", method="GET")
        return found.get("threads", [])

    def list_archived_threads(self, channel_id: str, before: str | None = None) -> dict:
        """Fetch a page of a channel's (or a forum's) archived public threads, latest archived
        first.

        Args:
            channel_id: The channel or forum.
            before: The ``archive_timestamp`` the page ends before (None: the latest).

        Returns:
            ``threads`` and ``has_more``.
        """
        params: dict = {"limit": 100}
        if before:
            params["before"] = before
        return self._request(
            endpoint=f"/channels/{channel_id}/threads/archived/public", method="GET", params=params
        )

    def get_channel(self, channel_id: str) -> dict:
        """Fetch channel data from Discord.

        Args:
            channel_id: Discord channel ID.

        Returns:
            Dict with channel data.
        """
        return self._request(endpoint=f"/channels/{channel_id}", method="GET")

    def delete_channel(self, channel_id: str) -> dict:
        """Delete a Discord channel.

        Args:
            channel_id: Channel ID to delete.
        """
        return self._request(endpoint=f"/channels/{channel_id}", method="DELETE")

    def update_channel_parent(self, channel_id: str, parent_id: str) -> dict:
        """Move a channel under a different parent category.

        Args:
            channel_id: Channel to move.
            parent_id: ID of the destination category.

        Returns:
            Dict with the updated channel data.
        """
        return self._request(
            endpoint=f"/channels/{channel_id}", method="PATCH", json={"parent_id": parent_id}
        )

    def rename_channel(self, channel_id: str, name: str) -> dict:
        """Rename a channel.

        Args:
            channel_id: Channel to rename.
            name: New channel name.

        Returns:
            Dict with the updated channel data.
        """
        return self._request(
            endpoint=f"/channels/{channel_id}", method="PATCH", json={"name": name}
        )

    def create_role(
        self, role_name: str, permissions: str, color: int, exact_name: bool = False
    ) -> dict:
        """Create a new guild role.

        Args:
            role_name: Display name for the role.
            permissions: Permission bitfield string.
            color: Role color as integer.
            exact_name: Keep the name as given (accents, spaces) instead of the
                game roles' ASCII ``PJ_slug`` form.

        Returns:
            Dict with the created role data.
        """
        name = role_name if exact_name else "_".join(unidecode(role_name).split())
        payload = {
            "name": self._truncate_name(name),
            "permissions": permissions,
            "color": color,
            "mentionable": True,
        }
        return self._request(
            endpoint=f"/guilds/{self.guild_id}/roles", method="POST", json=payload
        )

    def update_role_color(self, role_id: str, color: int) -> dict:
        """Update a guild role's color.

        Args:
            role_id: Role ID to update.
            color: New role color as integer.

        Returns:
            Dict with the updated role data.
        """
        return self._request(
            endpoint=f"/guilds/{self.guild_id}/roles/{role_id}",
            method="PATCH",
            json={"color": color},
        )

    def rename_role(self, role_id: str, name: str) -> dict:
        """Rename a guild role.

        Args:
            role_id: Role ID to rename.
            name: New role name.

        Returns:
            Dict with the updated role data.
        """
        return self._request(
            endpoint=f"/guilds/{self.guild_id}/roles/{role_id}",
            method="PATCH",
            json={"name": name},
        )

    def list_roles(self) -> list:
        """Fetch all roles defined in the guild.

        Returns:
            List of role dicts as returned by the Discord API.
        """
        return self._request(endpoint=f"/guilds/{self.guild_id}/roles", method="GET")

    def get_role_member_counts(self) -> dict[str, int]:
        """Fetch how many members hold each guild role.

        Returns:
            Dict mapping role ID to its member count.
        """
        return self._request(endpoint=f"/guilds/{self.guild_id}/roles/member-counts", method="GET")

    def get_role(self, role_id: str) -> dict:
        """Fetch a guild role by ID.

        Args:
            role_id: Role ID to look up.

        Returns:
            Dict with role data.

        Raises:
            DiscordAPIError: If no role with that ID exists in the guild.
        """
        for role in self.list_roles():
            if role["id"] == role_id:
                return role
        raise DiscordAPIError(f"Unknown role: {role_id}", status_code=404)

    def delete_role(self, role_id: str) -> dict:
        """Delete a guild role.

        Args:
            role_id: Role ID to delete.
        """
        return self._request(endpoint=f"/guilds/{self.guild_id}/roles/{role_id}", method="DELETE")

    def add_role_to_user(self, user_id: str, role_id: str) -> dict:
        """Assign a role to a guild member.

        Args:
            user_id: Discord user ID.
            role_id: Role ID to assign.
        """
        return self._request(
            endpoint=f"/guilds/{self.guild_id}/members/{user_id}/roles/{role_id}",
            method="PUT",
        )

    def remove_role_from_user(self, user_id: str, role_id: str) -> dict:
        """Remove a role from a guild member.

        Args:
            user_id: Discord user ID.
            role_id: Role ID to remove.
        """
        return self._request(
            endpoint=f"/guilds/{self.guild_id}/members/{user_id}/roles/{role_id}",
            method="DELETE",
        )

    def set_channel_permission(
        self, channel_id: str, target_id: str, allow: str, type_: int = 1
    ) -> dict:
        """Create or edit a permission overwrite on a channel.

        Used in direct-permission mode to grant a single player access to a game
        channel without consuming a guild role.

        Args:
            channel_id: Channel to set the overwrite on.
            target_id: Member or role ID the overwrite applies to.
            allow: Allowed permission bitfield string.
            type_: Overwrite type (1 = member, 0 = role).
        """
        payload = {"allow": allow, "type": type_}
        return self._request(
            endpoint=f"/channels/{channel_id}/permissions/{target_id}",
            method="PUT",
            json=payload,
        )

    def delete_channel_permission(self, channel_id: str, target_id: str) -> dict:
        """Delete a permission overwrite from a channel.

        Args:
            channel_id: Channel to remove the overwrite from.
            target_id: Member or role ID whose overwrite is removed.
        """
        return self._request(
            endpoint=f"/channels/{channel_id}/permissions/{target_id}",
            method="DELETE",
        )

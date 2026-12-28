"""Discord service for Discord API interactions.

This service wraps Discord API calls with dependency injection for testability.
It replaces the global singleton pattern previously used in core/bot.py.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING, Optional

from config.constants import (
    DISCORD_ROLE_COUNT_CACHE_TIMEOUT,
    PLAYER_ROLE_PERMISSION,
)
from core.client.discord import Discord
from core.client.picture import Picture
from core.extensions import cache
from core.utils.game_embeds import EmbedDetails

if TYPE_CHECKING:
    from core.models import Game


class DiscordService:
    """Service layer for Discord API interactions.

    Provides a testable wrapper around the Discord API client. Uses dependency
    injection to allow mocking in tests.

    Attributes:
        bot: The underlying Discord API client instance.
    """

    def __init__(self, bot: Optional[Discord] = None):
        self._bot = bot

    @property
    def bot(self) -> Discord:
        """Get the Discord bot instance.

        Lazy-loads from the global singleton if not injected.

        Returns:
            Discord client instance.

        Raises:
            RuntimeError: If no bot instance is available.
        """
        if self._bot is None:
            from core.bot import get_bot

            self._bot = get_bot()
        if self._bot is None:
            raise RuntimeError("Discord bot not initialized")
        return self._bot

    # -------------------------------------------------------------------------
    # User operations
    # -------------------------------------------------------------------------

    def get_user(self, user_id: str) -> dict:
        """Fetch guild member data from Discord.

        Args:
            user_id: Discord user ID.

        Returns:
            Member data dictionary from Discord API.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.get_user(user_id)

    def add_role_to_user(self, user_id: str, role_id: str) -> dict:
        """Add a role to a user.

        Args:
            user_id: Discord user ID.
            role_id: Discord role ID.

        Returns:
            API response (usually empty on success).

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.add_role_to_user(user_id, role_id)

    def remove_role_from_user(self, user_id: str, role_id: str) -> dict:
        """Remove a role from a user.

        Args:
            user_id: Discord user ID.
            role_id: Discord role ID.

        Returns:
            API response (usually empty on success).

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.remove_role_from_user(user_id, role_id)

    # -------------------------------------------------------------------------
    # Role operations
    # -------------------------------------------------------------------------

    def create_role(
        self,
        name: str,
        permissions: str = PLAYER_ROLE_PERMISSION,
        color: int = 0,
        exact_name: bool = False,
    ) -> dict:
        """Create a Discord role.

        Args:
            name: Role name (made ASCII, spaces to ``_``, unless ``exact_name``).
            permissions: Permission bitfield string.
            color: Role color as integer.
            exact_name: Keep the name as given (the members' season role).

        Returns:
            Created role data including 'id'.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.create_role(name, permissions, color, exact_name)

    def get_role(self, role_id: str) -> dict:
        """Get a role by ID.

        Args:
            role_id: Discord role ID.

        Returns:
            Role data dictionary.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.get_role(role_id)

    def update_role_color(self, role_id: str, color: int) -> dict:
        """Update a Discord role's color.

        Args:
            role_id: Discord role ID.
            color: New role color as integer.

        Returns:
            Updated role data.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.update_role_color(role_id, color)

    def rename_role(self, role_id: str, name: str) -> dict:
        """Rename a Discord role.

        Args:
            role_id: Discord role ID.
            name: New role name.

        Returns:
            Updated role data.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.rename_role(role_id, name)

    def list_roles(self) -> list:
        """Return all roles defined in the guild.

        Returns:
            List of role dicts (each with at least ``id`` and ``name``).

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.list_roles()

    def get_role_member_counts(self) -> dict[str, int]:
        """Return how many guild members hold each role.

        Returns:
            Dict mapping role ID to its member count (roles nobody holds may
            be missing).

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.get_role_member_counts()

    def count_roles(self) -> int:
        """Count the roles currently defined in the guild.

        Returns:
            Number of guild roles (including the ``@everyone`` role).

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return len(self.bot.list_roles())

    @cache.memoize(timeout=DISCORD_ROLE_COUNT_CACHE_TIMEOUT)
    def count_roles_cached(self) -> int:
        """Return the guild role count, cached to avoid frequent API calls.

        The admin settings page reads this on every load, so the value is cached
        rather than hitting the Discord API each time.

        Returns:
            Number of guild roles.

        Raises:
            DiscordAPIError: If the API request fails on a cache miss.
        """
        return self.count_roles()

    @classmethod
    def clear_cache(cls) -> None:
        """Drop the cached guild role count.

        Uses the class (not a specific instance) so this busts the cache
        regardless of which ``DiscordService`` instance populated it — several
        modules keep their own module-level instance. Used by ``flask
        clear-cache discord`` when roles changed directly in Discord.
        """
        cache.delete_memoized(cls.count_roles_cached)

    def delete_role(self, role_id: str) -> dict:
        """Delete a Discord role.

        Args:
            role_id: Discord role ID.

        Returns:
            API response (usually empty on success).

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.delete_role(role_id)

    # -------------------------------------------------------------------------
    # Channel operations
    # -------------------------------------------------------------------------

    def create_channel(
        self,
        name: str,
        parent_id: str,
        role_id: str | None,
        gm_id: str,
    ) -> dict:
        """Create a Discord text channel with permissions.

        Args:
            name: Channel name (will be sanitized).
            parent_id: Parent category ID.
            role_id: Player role ID for permission overwrites, or None to create
                the channel without a player-role overwrite (direct-permission mode).
            gm_id: GM user ID for permission overwrites.

        Returns:
            Created channel data including 'id'.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.create_channel(name, parent_id, role_id, gm_id)

    def create_category(self, name: str) -> dict:
        """Create a Discord category channel (name kept verbatim).

        Args:
            name: Display name for the category (emojis preserved).

        Returns:
            Created category data including 'id'.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.create_category(name)

    def list_guild_channels(self) -> list:
        """Return every channel in the guild.

        Returns:
            List of channel dicts as returned by the Discord API.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.list_guild_channels()

    def list_active_threads(self) -> list[dict]:
        """Return the guild's active threads, forum posts included.

        Returns:
            The threads, each with its ``parent_id``.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.list_active_threads()

    def list_archived_threads(self, channel_id: str, before: str | None = None) -> dict:
        """Return a page of a forum's archived posts, latest archived first.

        Args:
            channel_id: The channel or forum.
            before: The ``archive_timestamp`` the page ends before (None: the latest).

        Returns:
            ``threads`` and ``has_more``.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.list_archived_threads(channel_id, before)

    def set_channel_permission(
        self, channel_id: str, target_id: str, allow: str, type_: int = 1
    ) -> dict:
        """Grant a member (or role) access to a channel via a permission overwrite.

        Args:
            channel_id: Channel to set the overwrite on.
            target_id: Member or role ID the overwrite applies to.
            allow: Allowed permission bitfield string.
            type_: Overwrite type (1 = member, 0 = role).

        Returns:
            API response (usually empty on success).

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.set_channel_permission(channel_id, target_id, allow, type_)

    def delete_channel_permission(self, channel_id: str, target_id: str) -> dict:
        """Remove a permission overwrite from a channel.

        Args:
            channel_id: Channel to remove the overwrite from.
            target_id: Member or role ID whose overwrite is removed.

        Returns:
            API response (usually empty on success).

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.delete_channel_permission(channel_id, target_id)

    def get_channel(self, channel_id: str) -> dict:
        """Get a channel by ID.

        Args:
            channel_id: Discord channel ID.

        Returns:
            Channel data dictionary.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.get_channel(channel_id)

    def delete_channel(self, channel_id: str) -> dict:
        """Delete a Discord channel.

        Args:
            channel_id: Discord channel ID.

        Returns:
            API response (usually empty on success).

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.delete_channel(channel_id)

    def update_channel_parent(self, channel_id: str, parent_id: str) -> dict:
        """Move a channel under a different parent category.

        Args:
            channel_id: Discord channel ID to move.
            parent_id: ID of the destination category.

        Returns:
            Dict with the updated channel data.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.update_channel_parent(channel_id, parent_id)

    def rename_channel(self, channel_id: str, name: str) -> dict:
        """Rename a Discord channel.

        Args:
            channel_id: Discord channel ID.
            name: New channel name.

        Returns:
            Updated channel data.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.rename_channel(channel_id, name)

    # -------------------------------------------------------------------------
    # Message operations
    # -------------------------------------------------------------------------

    def send_message(
        self,
        content: str,
        channel_id: str,
        allowed_mentions: dict | None = None,
        components: list | None = None,
    ) -> dict:
        """Send a plain text message to a channel.

        Args:
            content: Message content.
            channel_id: Target channel ID.
            allowed_mentions: Optional Discord ``allowed_mentions`` object controlling
                which mentions in ``content`` actually ping.
            components: Optional Discord ``components`` list (action rows of buttons).

        Returns:
            Created message data including 'id'.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.send_message(
            content, channel_id, allowed_mentions=allowed_mentions, components=components
        )

    def delete_message(self, message_id: str, channel_id: str) -> dict:
        """Delete a message.

        Args:
            message_id: Discord message ID.
            channel_id: Channel containing the message.

        Returns:
            API response (usually empty on success).

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.delete_message(message_id, channel_id)

    def send_embed(self, embed: dict, channel_id: str, components: list | None = None) -> dict:
        """Send an embed message to a channel.

        Args:
            embed: Embed data dictionary.
            channel_id: Target channel ID.
            components: Optional Discord ``components`` list (action rows of buttons).

        Returns:
            Created message data including 'id'.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.send_embed_message(embed, channel_id, components=components)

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
        """Create a message combining content, embeds and/or buttons.

        Args:
            channel_id: Target channel ID.
            content: Plain-text body, or None to omit.
            embeds: List of embed dicts (Discord caps a message at 10), or None.
            components: Discord ``components`` list (action rows of buttons), or None.
            allowed_mentions: Which mentions in ``content`` actually ping, or None.
            reply_to: Message of the channel it answers (refused if deleted), or None.
            picture: File to attach; an embed shows it as ``attachment://<its name>``.

        Returns:
            Created message data including 'id'.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.create_message(
            channel_id,
            content=content,
            embeds=embeds,
            components=components,
            allowed_mentions=allowed_mentions,
            reply_to=reply_to,
            picture=picture,
        )

    def create_forum_post(
        self, forum_id: str, name: str, message: dict, applied_tags: list[str] | None = None
    ) -> dict:
        """Open a post in a forum channel, with its first message.

        Args:
            forum_id: The forum channel.
            name: The post's title (100 characters at most).
            message: Its first message: ``content``, ``embeds``, ``allowed_mentions``…
            applied_tags: Ids of the forum's tags it carries, five at most.

        Returns:
            The thread's data: its ``id`` is the post's.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.create_forum_post(forum_id, name, message, applied_tags)

    def modify_channel(self, channel_id: str, **fields) -> dict:
        """Change a channel, a thread or a forum (a post's tags, its archiving, a forum's tags).

        Args:
            channel_id: The channel.
            **fields: What changes, as Discord names it.

        Returns:
            The channel as it now is.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.modify_channel(channel_id, **fields)

    def list_messages(self, channel_id: str, limit: int = 50) -> list[dict]:
        """The last messages of a channel or a thread.

        Args:
            channel_id: The channel.
            limit: How many, 100 at most.

        Returns:
            The messages, the latest first.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.list_messages(channel_id, limit)

    def set_own_reaction(self, message_id: str, channel_id: str, emoji: str, on: bool) -> None:
        """Put the bot's reaction on a message, or take it back.

        Args:
            message_id: The message.
            channel_id: Channel containing it.
            emoji: A Unicode emoji.
            on: Whether the reaction is to be there.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        change = self.bot.add_own_reaction if on else self.bot.remove_own_reaction
        change(message_id, channel_id, emoji)

    def edit_message(
        self, message_id: str, content: str, channel_id: str, components: list | None = None
    ) -> dict:
        """Edit the text content of an existing plain message.

        Args:
            message_id: Message ID to edit.
            content: New message content.
            channel_id: Channel containing the message.
            components: Optional Discord ``components`` list. Pass ``[]`` to clear
                any existing buttons.

        Returns:
            Updated message data.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.edit_message(message_id, content, channel_id, components=components)

    def edit_embed(
        self, message_id: str, embed: dict, channel_id: str, components: list | None = None
    ) -> dict:
        """Edit an existing embed message.

        Args:
            message_id: Message ID to edit.
            embed: New embed data dictionary.
            channel_id: Channel containing the message.
            components: Optional Discord ``components`` list. Pass ``[]`` to clear
                any existing buttons.

        Returns:
            Updated message data.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.edit_embed_message(message_id, embed, channel_id, components=components)

    def update_message(
        self,
        message_id: str,
        channel_id: str,
        *,
        content: str | None = None,
        embeds: list | None = None,
        components: list | None = None,
    ) -> dict:
        """Edit a message's content, embeds and/or buttons.

        Any argument left as None is omitted (unchanged); pass an empty
        string/list to clear a field.

        Args:
            message_id: Message ID to edit.
            channel_id: Channel containing the message.
            content: New plain-text body (``""`` to clear), or None to leave as-is.
            embeds: New list of embed dicts (``[]`` to clear), or None.
            components: New ``components`` list (``[]`` to clear), or None.

        Returns:
            Updated message data.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.update_message(
            message_id, channel_id, content=content, embeds=embeds, components=components
        )

    def pin_message(self, message_id: str, channel_id: str) -> dict:
        """Pin a message to a channel.

        Args:
            message_id: Message ID to edit.
            channel_id: Target channel ID.

        Returns:
            API response (usually empty on success).

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.pin_message(message_id, channel_id)

    def update_game_details(self, game: Game) -> bool:
        """Edit the pinned ``annonce_details`` message of a game's channel.

        The game has no column for this message: it is the pin with its title.

        Args:
            game: Game with a channel.

        Returns:
            Whether the message was found (it may have been unpinned or deleted).

        Raises:
            DiscordAPIError: If the API request fails.
        """
        from core.utils.game_embeds import build_annonce_details_embed

        embed, channel_id = build_annonce_details_embed(game)
        for message in self.bot.list_pins(channel_id):
            embeds = message.get("embeds") or []
            if (
                message["author"].get("bot")
                and embeds
                and embeds[0].get("title") == embed["title"]
            ):
                self.edit_embed(message["id"], embed, channel_id)
                return True
        return False

    # -------------------------------------------------------------------------
    # Interaction (slash command) operations
    # -------------------------------------------------------------------------

    def register_guild_commands(self, application_id: str, commands: list[dict]) -> list:
        """Bulk-overwrite the guild's application (slash) commands.

        Args:
            application_id: The Discord application (client) ID.
            commands: List of application-command definitions.

        Returns:
            The list of registered command objects returned by Discord.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.register_guild_commands(application_id, commands)

    def send_interaction_followup(
        self,
        application_id: str,
        interaction_token: str,
        content: str,
        *,
        ephemeral: bool = True,
    ) -> dict:
        """Post a follow-up message to a deferred interaction.

        Args:
            application_id: The Discord application (client) ID.
            interaction_token: The interaction token (valid ~15 minutes).
            content: Message text.
            ephemeral: If True, only the invoking user sees the message.

        Returns:
            Created message data.

        Raises:
            DiscordAPIError: If the API request fails.
        """
        return self.bot.create_followup_message(
            application_id, interaction_token, content, ephemeral=ephemeral
        )

    # -------------------------------------------------------------------------
    # Game embed operations (high-level)
    # -------------------------------------------------------------------------

    def send_game_embed(
        self, game: Game, embed_type: str = "annonce", details: EmbedDetails | None = None
    ) -> str:
        """Send or update a Discord embed for a game event.

        This is a high-level method that builds and sends the appropriate embed
        based on the embed_type.

        Args:
            game: Game model instance.
            embed_type: Type of embed ('annonce', 'annonce_details', 'add-session',
                'edit-session', 'del-session', 'register', 'session-reminder').
            details: Session times or the member the embed tells
                (``core.utils.game_embeds.EmbedDetails``); none for the announcement.

        Returns:
            Discord message ID string.

        Raises:
            ValueError: If embed_type is unknown.
            DiscordAPIError: If the API request fails.
        """
        from core.utils.game_embeds import (
            build_add_session_embed,
            build_annonce_components,
            build_annonce_details_embed,
            build_annonce_embed,
            build_delete_session_embed,
            build_edit_session_embed,
            build_register_embed,
            build_session_reminder_embed,
        )

        embed_builders = {
            "annonce": build_annonce_embed,
            "annonce_details": build_annonce_details_embed,
            "add-session": build_add_session_embed,
            "edit-session": build_edit_session_embed,
            "del-session": build_delete_session_embed,
            "register": build_register_embed,
            "session-reminder": build_session_reminder_embed,
        }

        if embed_type not in embed_builders:
            raise ValueError(f"Unknown embed type: {embed_type}")

        embed, target = embed_builders[embed_type](game, **asdict(details or EmbedDetails()))

        # The announcement embed carries a link button to the game page (replacing
        # the old inline "Pour s'inscrire" URL field); other embeds have no buttons.
        components = build_annonce_components(game) if embed_type == "annonce" else None

        if embed_type == "annonce" and game.msg_id:
            response = self.edit_embed(game.msg_id, embed, target, components=components)
        else:
            response = self.send_embed(embed, target, components=components)

        return response["id"]

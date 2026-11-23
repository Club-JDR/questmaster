"""Tests for DiscordService."""

from unittest.mock import MagicMock, patch

import pytest

from core.services.discord import DiscordService


class TestDiscordService:
    """Test cases for DiscordService."""

    @pytest.fixture
    def mock_bot(self):
        """Create a mock Discord bot."""
        return MagicMock()

    @pytest.fixture
    def discord_service(self, mock_bot):
        """Create DiscordService with injected mock bot."""
        return DiscordService(bot=mock_bot)

    # -------------------------------------------------------------------------
    # User operations
    # -------------------------------------------------------------------------

    def test_get_user(self, discord_service, mock_bot):
        """Test getting user data from Discord."""
        mock_bot.get_user.return_value = {"user": {"id": "123"}, "roles": []}

        result = discord_service.get_user("123")

        mock_bot.get_user.assert_called_once_with("123")
        assert result["user"]["id"] == "123"

    def test_add_role_to_user(self, discord_service, mock_bot):
        """Test adding role to user."""
        mock_bot.add_role_to_user.return_value = {}

        result = discord_service.add_role_to_user("user123", "role456")

        mock_bot.add_role_to_user.assert_called_once_with("user123", "role456")
        assert result == {}

    def test_remove_role_from_user(self, discord_service, mock_bot):
        """Test removing role from user."""
        mock_bot.remove_role_from_user.return_value = {}

        result = discord_service.remove_role_from_user("user123", "role456")

        mock_bot.remove_role_from_user.assert_called_once_with("user123", "role456")
        assert result == {}

    # -------------------------------------------------------------------------
    # Role operations
    # -------------------------------------------------------------------------

    def test_create_role(self, discord_service, mock_bot):
        """Test creating a Discord role."""
        mock_bot.create_role.return_value = {"id": "role123", "name": "TestRole"}

        result = discord_service.create_role("TestRole", "12345", 0xFF0000)

        mock_bot.create_role.assert_called_once_with("TestRole", "12345", 0xFF0000)
        assert result["id"] == "role123"

    def test_delete_role(self, discord_service, mock_bot):
        """Test deleting a Discord role."""
        mock_bot.delete_role.return_value = {}

        result = discord_service.delete_role("role123")

        mock_bot.delete_role.assert_called_once_with("role123")
        assert result == {}

    def test_update_role_color(self, discord_service, mock_bot):
        """Test updating a Discord role's color."""
        mock_bot.update_role_color.return_value = {"id": "role123", "color": 0x0D6EFD}

        result = discord_service.update_role_color("role123", 0x0D6EFD)

        mock_bot.update_role_color.assert_called_once_with("role123", 0x0D6EFD)
        assert result["color"] == 0x0D6EFD

    def test_update_game_details_edits_the_pinned_message(self, discord_service, mock_bot):
        """The bot's pin titled as the details embed is edited, the others left alone."""
        game = MagicMock(slug="nouveau", role=None, gm_id="9", channel="chan_1")
        game.name = "Nouveau"
        details = [{"title": "Tout est prêt."}]
        mock_bot.list_pins.return_value = [
            {"id": "1", "author": {"bot": False}, "embeds": []},
            {"id": "2", "author": {"bot": True}, "embeds": [{"title": "Autre"}]},
            {"id": "3", "author": {"bot": True}, "embeds": details},
        ]

        assert discord_service.update_game_details(game) is True

        (message_id, embed, channel_id), _ = mock_bot.edit_embed_message.call_args
        assert (message_id, channel_id) == ("3", "chan_1")
        assert "/annonces/nouveau)" in embed["description"]

        mock_bot.list_pins.return_value = []
        assert discord_service.update_game_details(game) is False
        mock_bot.edit_embed_message.assert_called_once()

    def test_count_roles(self, discord_service, mock_bot):
        """count_roles returns the number of guild roles."""
        mock_bot.list_roles.return_value = [{"id": "1"}, {"id": "2"}, {"id": "3"}]

        assert discord_service.count_roles() == 3
        mock_bot.list_roles.assert_called_once_with()

    def test_clear_cache_uses_class_level_reference(self):
        """Busts the cached role count for every DiscordService instance."""
        with patch("core.services.discord.cache.delete_memoized") as mock_delete:
            DiscordService.clear_cache()
        mock_delete.assert_called_once_with(DiscordService.count_roles_cached)

    def test_set_channel_permission(self, discord_service, mock_bot):
        """set_channel_permission forwards to the client with member type."""
        mock_bot.set_channel_permission.return_value = {}

        discord_service.set_channel_permission("chan1", "user1", "123")

        mock_bot.set_channel_permission.assert_called_once_with("chan1", "user1", "123", 1)

    def test_delete_channel_permission(self, discord_service, mock_bot):
        """delete_channel_permission forwards to the client."""
        mock_bot.delete_channel_permission.return_value = {}

        discord_service.delete_channel_permission("chan1", "user1")

        mock_bot.delete_channel_permission.assert_called_once_with("chan1", "user1")

    # -------------------------------------------------------------------------
    # Channel operations
    # -------------------------------------------------------------------------

    def test_create_channel(self, discord_service, mock_bot):
        """Test creating a Discord channel."""
        mock_bot.create_channel.return_value = {"id": "channel123"}

        result = discord_service.create_channel(
            name="test-channel",
            parent_id="category123",
            role_id="role456",
            gm_id="gm789",
        )

        mock_bot.create_channel.assert_called_once_with(
            "test-channel", "category123", "role456", "gm789"
        )
        assert result["id"] == "channel123"

    def test_create_category(self, discord_service, mock_bot):
        """create_category forwards the verbatim name to the client."""
        mock_bot.create_category.return_value = {"id": "cat123"}

        result = discord_service.create_category("🎲 CAMPAGNES 1 📖")

        mock_bot.create_category.assert_called_once_with("🎲 CAMPAGNES 1 📖")
        assert result["id"] == "cat123"

    def test_list_guild_channels(self, discord_service, mock_bot):
        """list_guild_channels forwards to the client."""
        mock_bot.list_guild_channels.return_value = [{"id": "1"}, {"id": "2"}]

        result = discord_service.list_guild_channels()

        mock_bot.list_guild_channels.assert_called_once_with()
        assert len(result) == 2

    def test_count_category_children(self, discord_service, mock_bot):
        """count_category_children counts only text children of the category."""
        mock_bot.list_guild_channels.return_value = [
            {"type": 0, "parent_id": "cat"},
            {"type": 0, "parent_id": "cat"},
            {"type": 2, "parent_id": "cat"},  # voice — ignored
            {"type": 0, "parent_id": "other"},  # other parent — ignored
        ]

        assert discord_service.count_category_children("cat") == 2

    def test_get_channel(self, discord_service, mock_bot):
        """Test getting channel data."""
        mock_bot.get_channel.return_value = {"id": "channel123", "parent_id": "cat456"}

        result = discord_service.get_channel("channel123")

        mock_bot.get_channel.assert_called_once_with("channel123")
        assert result["parent_id"] == "cat456"

    def test_delete_channel(self, discord_service, mock_bot):
        """Test deleting a channel."""
        mock_bot.delete_channel.return_value = {}

        result = discord_service.delete_channel("channel123")

        mock_bot.delete_channel.assert_called_once_with("channel123")
        assert result == {}

    # -------------------------------------------------------------------------
    # Message operations
    # -------------------------------------------------------------------------

    def test_send_message(self, discord_service, mock_bot):
        """Test sending a plain message."""
        mock_bot.send_message.return_value = {"id": "msg123"}

        result = discord_service.send_message("Hello!", "channel123")

        mock_bot.send_message.assert_called_once_with(
            "Hello!", "channel123", allowed_mentions=None, components=None
        )
        assert result["id"] == "msg123"

    def test_send_message_with_allowed_mentions(self, discord_service, mock_bot):
        """allowed_mentions is forwarded to the client."""
        mock_bot.send_message.return_value = {"id": "msg123"}
        allowed = {"parse": ["users", "roles"]}

        discord_service.send_message("Hi <@1>", "channel123", allowed_mentions=allowed)

        mock_bot.send_message.assert_called_once_with(
            "Hi <@1>", "channel123", allowed_mentions=allowed, components=None
        )

    def test_delete_message(self, discord_service, mock_bot):
        """Test deleting a message."""
        mock_bot.delete_message.return_value = {}

        result = discord_service.delete_message("msg123", "channel456")

        mock_bot.delete_message.assert_called_once_with("msg123", "channel456")
        assert result == {}

    def test_send_embed(self, discord_service, mock_bot):
        """Test sending an embed message."""
        mock_bot.send_embed_message.return_value = {"id": "msg123"}
        embed = {"title": "Test", "color": 0xFF0000}

        result = discord_service.send_embed(embed, "channel123")

        mock_bot.send_embed_message.assert_called_once_with(embed, "channel123", components=None)
        assert result["id"] == "msg123"

    def test_edit_embed(self, discord_service, mock_bot):
        """Test editing an embed message."""
        mock_bot.edit_embed_message.return_value = {"id": "msg123"}
        embed = {"title": "Updated", "color": 0x00FF00}

        result = discord_service.edit_embed("msg123", embed, "channel456")

        mock_bot.edit_embed_message.assert_called_once_with(
            "msg123", embed, "channel456", components=None
        )
        assert result["id"] == "msg123"

    def test_pin_message(self, discord_service, mock_bot):
        """Test pinning a message."""
        mock_bot.pin_message.return_value = {}

        result = discord_service.pin_message("msg123", "channel456")

        mock_bot.pin_message.assert_called_once_with("msg123", "channel456")
        assert result == {}

    # -------------------------------------------------------------------------
    # Lazy loading bot
    # -------------------------------------------------------------------------

    def test_bot_lazy_loads_from_get_bot(self):
        """Test that bot is lazy-loaded from get_bot when not injected."""
        mock_global_bot = MagicMock()

        with patch("core.bot.get_bot", return_value=mock_global_bot):
            service = DiscordService()
            bot = service.bot
            assert bot == mock_global_bot

    def test_bot_raises_error_when_not_available(self):
        """Test that RuntimeError is raised when bot is not available."""
        with patch("core.bot.get_bot", return_value=None):
            service = DiscordService()
            service._bot = None

            with pytest.raises(RuntimeError, match="Discord bot not initialized"):
                _ = service.bot

    # -------------------------------------------------------------------------
    # Game embed operations
    # -------------------------------------------------------------------------

    def test_send_game_embed_new_annonce(self, discord_service, mock_bot, test_app):
        """Test sending a new game announcement embed."""
        with test_app.app_context():
            mock_game = MagicMock()
            mock_game.msg_id = None
            mock_game.name = "Test Game"
            mock_game.status = "open"
            mock_game.type = "oneshot"
            mock_game.gm = MagicMock(name="TestGM")
            mock_game.system = MagicMock(name="D&D 5e")
            mock_game.restriction = "all"
            mock_game.restriction_tags = None
            mock_game.special_event = None
            mock_game.date = MagicMock()
            mock_game.date.strftime.return_value = "2026-02-10"
            mock_game.length = "4h"
            mock_game.slug = "test-game"
            mock_game.img = "http://example.com/img.png"

            mock_bot.send_embed_message.return_value = {"id": "new_msg_123"}

            result = discord_service.send_game_embed(mock_game, embed_type="annonce")

            mock_bot.send_embed_message.assert_called_once()
            assert result == "new_msg_123"

    def test_send_game_embed_update_existing(self, discord_service, mock_bot, test_app):
        """Test updating an existing game announcement embed."""
        with test_app.app_context():
            mock_game = MagicMock()
            mock_game.msg_id = "existing_msg_456"
            mock_game.name = "Test Game"
            mock_game.status = "open"
            mock_game.type = "oneshot"
            mock_game.gm = MagicMock(name="TestGM")
            mock_game.system = MagicMock(name="D&D 5e")
            mock_game.restriction = "all"
            mock_game.restriction_tags = None
            mock_game.special_event = None
            mock_game.date = MagicMock()
            mock_game.date.strftime.return_value = "2026-02-10"
            mock_game.length = "4h"
            mock_game.slug = "test-game"
            mock_game.img = "http://example.com/img.png"

            mock_bot.edit_embed_message.return_value = {"id": "existing_msg_456"}

            result = discord_service.send_game_embed(mock_game, embed_type="annonce")

            mock_bot.edit_embed_message.assert_called_once()
            assert result == "existing_msg_456"

    def test_send_game_embed_unknown_type_raises(self, discord_service):
        """Test that unknown embed type raises ValueError."""
        mock_game = MagicMock()

        with pytest.raises(ValueError, match="Unknown embed type"):
            discord_service.send_game_embed(mock_game, embed_type="invalid_type")

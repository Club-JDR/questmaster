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
    # Role operations
    # -------------------------------------------------------------------------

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

    # -------------------------------------------------------------------------
    # Channel operations
    # -------------------------------------------------------------------------

    def test_count_category_children(self, discord_service, mock_bot):
        """count_category_children counts only text children of the category."""
        mock_bot.list_guild_channels.return_value = [
            {"type": 0, "parent_id": "cat"},
            {"type": 0, "parent_id": "cat"},
            {"type": 2, "parent_id": "cat"},  # voice — ignored
            {"type": 0, "parent_id": "other"},  # other parent — ignored
        ]

        assert discord_service.count_category_children("cat") == 2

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

"""Tests for the Flask CLI commands (`clear-cache` dispatch table, outbox drain)."""

from unittest.mock import patch

import pytest

from core.exceptions import ValidationError
from qm.cli import CACHE_TARGETS, clear_cache_target


class TestClearCacheTarget:
    """`clear_cache_target` is shared by the CLI command and the admin cache panel."""

    def test_all_clears_the_whole_cache_backend(self):
        with patch("qm.cli.cache") as mock_cache:
            clear_cache_target("all")
        mock_cache.clear.assert_called_once_with()

    @pytest.mark.parametrize(
        ("target", "patch_path"),
        [
            ("systems", "core.services.system.SystemService.clear_cache"),
            ("vtts", "core.services.vtt.VttService.clear_cache"),
            ("club-stats", "core.services.stats.StatsService.invalidate_club"),
            ("stats", "core.services.stats.StatsService.invalidate_all"),
            ("discord", "core.services.discord.DiscordService.clear_cache"),
        ],
    )
    def test_named_target_calls_the_owning_service(self, target, patch_path):
        """Each target dispatches to the owning service's own invalidation method."""
        with patch(patch_path) as mock_handler:
            clear_cache_target(target)
        mock_handler.assert_called_once_with()

    def test_badges_clears_global_and_event_leaderboards(self):
        with (
            patch("core.services.trophy.TrophyService.clear_leaderboard_cache") as global_lb,
            patch(
                "core.services.special_event.SpecialEventService.clear_leaderboard_cache"
            ) as events,
        ):
            clear_cache_target("badges")
        global_lb.assert_called_once_with()
        events.assert_called_once_with()

    def test_site_clears_content_and_showcase_caches(self):
        with (
            patch("core.services.content.ContentService.clear_cache") as content,
            patch("core.services.showcase.ShowcaseService.clear_cache") as showcase,
        ):
            clear_cache_target("site")
        content.assert_called_once_with()
        showcase.assert_called_once_with()

    def test_unknown_target_raises_validation_error(self):
        with pytest.raises(ValidationError) as exc_info:
            clear_cache_target("bogus")
        assert exc_info.value.field == "target"


class TestClearCacheCommand:
    """Tests for the `flask clear-cache` CLI command."""

    def test_defaults_to_all(self, test_app):
        with patch("qm.cli.clear_cache_target") as mock_clear:
            result = test_app.test_cli_runner().invoke(args=["clear-cache"])

        assert result.exit_code == 0
        mock_clear.assert_called_once_with("all")
        assert "all" in result.output

    @pytest.mark.parametrize("target", CACHE_TARGETS)
    def test_named_target(self, test_app, target):
        with patch("qm.cli.clear_cache_target") as mock_clear:
            result = test_app.test_cli_runner().invoke(args=["clear-cache", target])

        assert result.exit_code == 0
        mock_clear.assert_called_once_with(target)
        assert target in result.output

    def test_invalid_target_rejected_by_click(self, test_app):
        """An unknown TARGET is rejected by `click.Choice` before the command body runs."""
        result = test_app.test_cli_runner().invoke(args=["clear-cache", "bogus"])

        assert result.exit_code != 0
        assert "Invalid value" in result.output


class TestDrainDiscordOutboxCommand:
    """`flask drain-discord-outbox` runs one drain with the given batch size."""

    def test_drains_once_and_reports_the_count(self, test_app):
        with patch("core.services.discord_outbox.DiscordOutboxService") as mock_outbox_cls:
            mock_outbox_cls.return_value.drain.return_value = 4
            result = test_app.test_cli_runner().invoke(
                args=["drain-discord-outbox", "--batch-size", "50"]
            )

        assert result.exit_code == 0, result.output
        mock_outbox_cls.return_value.drain.assert_called_once_with(batch_size=50)
        assert "Discord tasks executed: 4." in result.output

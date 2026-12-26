"""The Discord server's channels and roles by name, for the admin pages' pickers.

A request never waits on Discord: the scheduler reads the server's channels and roles
(``refresh_discord_directory``, every minute, acting only when due) and keeps them in the
cache; the pages read that copy. An admin's « Relire » only raises a flag the next run sees.
"""

import logging
from datetime import datetime, timedelta

from config.constants import (
    DISCORD_CHANNEL_TYPE_ANNOUNCEMENT,
    DISCORD_CHANNEL_TYPE_CATEGORY,
    DISCORD_CHANNEL_TYPE_FORUM,
    DISCORD_CHANNEL_TYPE_TEXT,
    DISCORD_DIRECTORY_MAX_AGE_MINUTES,
    DISCORD_DIRECTORY_REFRESH_FLAG_SECONDS,
)
from core.exceptions import DiscordAPIError
from core.extensions import cache
from core.services.discord import DiscordService
from core.utils.timezone import now_utc

logger = logging.getLogger(__name__)

DIRECTORY_CACHE_KEY = "discord_directory"
REFRESH_FLAG_KEY = "discord_directory_wanted"

# The channels a setting or a message may name, by what they are.
_KINDS = {
    DISCORD_CHANNEL_TYPE_TEXT: "text",
    DISCORD_CHANNEL_TYPE_ANNOUNCEMENT: "text",
    DISCORD_CHANNEL_TYPE_FORUM: "forum",
    DISCORD_CHANNEL_TYPE_CATEGORY: "category",
}


def _channels(raw: list[dict]) -> list[dict]:
    """The text channels, forums and categories, in Discord's order, each with its category's name."""
    categories = {c["id"]: c for c in raw if c.get("type") == DISCORD_CHANNEL_TYPE_CATEGORY}

    def order(channel: dict) -> tuple:
        parent = categories.get(channel.get("parent_id") or "")
        if channel.get("type") == DISCORD_CHANNEL_TYPE_CATEGORY:
            return (channel.get("position", 0), -1)
        return (parent.get("position", 0) if parent else -1, channel.get("position", 0))

    picked = [c for c in raw if c.get("type") in _KINDS]
    return [
        {
            "id": str(c["id"]),
            "name": c.get("name") or str(c["id"]),
            "kind": _KINDS[c["type"]],
            "category": (categories.get(c.get("parent_id") or "") or {}).get("name"),
        }
        for c in sorted(picked, key=order)
    ]


def _roles(raw: list[dict], guild_id: str) -> list[dict]:
    """The roles a person may be given, highest first: no @everyone, no bot's own role."""
    kept = [r for r in raw if str(r["id"]) != guild_id and not r.get("managed")]
    return [
        {"id": str(r["id"]), "name": r.get("name") or str(r["id"])}
        for r in sorted(kept, key=lambda r: r.get("position", 0), reverse=True)
    ]


class DiscordDirectoryService:
    """The cached copy of the server's channels and roles."""

    def __init__(self, discord: DiscordService | None = None):
        self.discord = discord or DiscordService()

    def get(self) -> dict:
        """The copy the pages read, never asking Discord.

        Returns:
            ``{"channels", "roles", "read_at", "refreshing"}``: empty lists and ``read_at``
            None until the scheduler first read the server; ``refreshing`` while a « Relire »
            waits for its run.
        """
        copy = cache.get(DIRECTORY_CACHE_KEY) or {}
        return {
            "channels": copy.get("channels", []),
            "roles": copy.get("roles", []),
            "read_at": copy.get("read_at"),
            "refreshing": bool(cache.get(REFRESH_FLAG_KEY)),
        }

    def ask_refresh(self) -> None:
        """Ask the scheduler to read the server again at its next run (within a minute)."""
        cache.set(REFRESH_FLAG_KEY, True, timeout=DISCORD_DIRECTORY_REFRESH_FLAG_SECONDS)

    def refresh_if_due(self, now: datetime | None = None) -> bool:
        """Read the server again when asked, never read yet, or older than the max age.

        Args:
            now: The current time (UTC); now by default.

        Returns:
            True when it read the server, False when the copy was fresh or Discord failed.
        """
        now = now or now_utc()
        read_at = (cache.get(DIRECTORY_CACHE_KEY) or {}).get("read_at")
        stale = read_at is None or now - datetime.fromisoformat(read_at) >= timedelta(
            minutes=DISCORD_DIRECTORY_MAX_AGE_MINUTES
        )
        if not (stale or cache.get(REFRESH_FLAG_KEY)):
            return False
        return self.refresh(now)

    def refresh(self, now: datetime | None = None) -> bool:
        """Read the server's channels and roles and keep them, the last copy kept on a failure.

        Args:
            now: The time of the reading (UTC); now by default.

        Returns:
            True when the copy was replaced, False when Discord refused a read.
        """
        try:
            raw_channels = self.discord.list_guild_channels()
            raw_roles = self.discord.list_roles()
        except DiscordAPIError as e:
            logger.warning(f"Discord directory not read: {e}")
            return False
        guild_id = str(self.discord.bot.guild_id)
        copy = {
            "channels": _channels(raw_channels),
            "roles": _roles(raw_roles, guild_id),
            "read_at": (now or now_utc()).isoformat(),
        }
        cache.set(DIRECTORY_CACHE_KEY, copy, timeout=0)
        cache.delete(REFRESH_FLAG_KEY)
        return True

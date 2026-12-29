"""The Discord server's channels and roles by name, for the admin pages' pickers.

A request never waits on Discord: the scheduler reads the server's channels and roles
(``refresh_discord_directory``, every minute, acting only when due) and keeps them in the
cache; the pages read that copy. An admin's « Relire » only raises a flag the next run sees.
The same run reads the posts of the moderation forum (``MODERATION_FORUM_ID``), those opened
by hand too, for the infractions' « Post de modération ».
The same copy says where an admin message or an article's announcement may go: for an admin,
any text or announcement channel but the games' own; for anyone else (a delegate of
``discord.send``, an article's writer), those of the delegates' list the admins keep
(``postable_channels``).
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
    MODERATION_POSTS_ARCHIVED_PAGES,
)
from core.exceptions import DiscordAPIError
from core.extensions import cache
from core.repositories.channel import ChannelRepository
from core.repositories.user import UserRepository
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
            "category_id": str(c["parent_id"]) if c.get("parent_id") else None,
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


def _is_admin(user_id: str | None) -> bool:
    """Whether someone held the admin role when QuestMaster last read their roles."""
    user = UserRepository().get_by_id(user_id) if user_id else None
    return bool(user and user.admin_seen)


def _post(thread: dict) -> dict:
    """A post of the moderation forum as the infractions' picker shows it."""
    return {
        "id": str(thread["id"]),
        "name": thread.get("name") or str(thread["id"]),
        "archived": bool((thread.get("thread_metadata") or {}).get("archived")),
    }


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

    def moderation_posts(self) -> list[dict]:
        """The posts of the moderation forum, the latest opened first, never asking Discord.

        Returns:
            ``{"id", "name", "archived"}`` each; empty until the scheduler first read them.
        """
        return (cache.get(DIRECTORY_CACHE_KEY) or {}).get("moderation_posts", [])

    def postable_channels(self, user_id: str | None) -> list[dict]:
        """Where someone may send an admin message or announce an article, never asking Discord.

        The server's text and announcement channels of the copy, but those filed under a game
        category (one per game, too many to list): every one for an admin (as QuestMaster last
        saw them), those of the delegates' list for anyone else.

        Args:
            user_id: Who posts (None: nobody known, the delegates' list then).

        Returns:
            ``{"channel_id", "label", "category", "delegates"}`` each (``delegates``: in the
            delegates' list), in Discord's order; empty until the scheduler first read the
            server.
        """
        from core.services.setting import SettingsService

        listed = set(SettingsService().get_delegate_channel_ids())
        games = {category.id for category in ChannelRepository().get_all()}
        channels = [
            {
                "channel_id": c["id"],
                "label": c["name"],
                "category": c["category"],
                "delegates": c["id"] in listed,
            }
            for c in self.get()["channels"]
            if c["kind"] == "text" and c.get("category_id") not in games
        ]
        if _is_admin(user_id):
            return channels
        return [channel for channel in channels if channel["delegates"]]

    def postable_channel(self, channel_id: str | None, user_id: str | None) -> dict | None:
        """One of :meth:`postable_channels`.

        Args:
            channel_id: A Discord channel id, or nothing.
            user_id: Who posts.

        Returns:
            The channel (``channel_id``, ``label``, ``category``, ``delegates``), or None when it
            is not one for them.
        """
        if not channel_id:
            return None
        return next(
            (c for c in self.postable_channels(user_id) if c["channel_id"] == channel_id), None
        )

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
        posts = self._read_moderation_posts()
        copy = {
            "channels": _channels(raw_channels),
            "roles": _roles(raw_roles, guild_id),
            "moderation_posts": self.moderation_posts() if posts is None else posts,
            "read_at": (now or now_utc()).isoformat(),
        }
        cache.set(DIRECTORY_CACHE_KEY, copy, timeout=0)
        cache.delete(REFRESH_FLAG_KEY)
        return True

    def _read_moderation_posts(self) -> list[dict] | None:
        """Read the moderation forum's posts: the active ones, then the latest archived.

        Returns:
            The posts, the latest opened first (none without a forum); None when Discord
            refused a read, the last copy then kept.
        """
        from core.services.setting import SettingsService

        forum_id = SettingsService().get("MODERATION_FORUM_ID")
        if not forum_id:
            return []
        try:
            threads = [
                t
                for t in self.discord.list_active_threads()
                if str(t.get("parent_id")) == forum_id
            ]
            before = None
            for _ in range(MODERATION_POSTS_ARCHIVED_PAGES):
                page = self.discord.list_archived_threads(forum_id, before)
                threads += page.get("threads", [])
                if not page.get("has_more") or not page.get("threads"):
                    break
                before = page["threads"][-1]["thread_metadata"]["archive_timestamp"]
        except DiscordAPIError as e:
            logger.warning(f"Moderation posts not read: {e}")
            return None
        unique = {str(t["id"]): t for t in threads}
        return [_post(t) for t in sorted(unique.values(), key=lambda t: -int(t["id"]))]

"""The live Discord test server's scratch channels, shared by the ``*_live`` admin tests.

Everything those tests create on Discord is named with :data:`PREFIX` (a
category) or :data:`CHANNEL_PREFIX` (a text channel), and :func:`sweep` deletes
every such channel: before a test (what a crashed run left) and after it.
"""

from config.constants import DISCORD_CHANNEL_TYPE_CATEGORY
from core.exceptions import DiscordAPIError

PREFIX = "E2E QM "
# Discord lowercases text channel names; the client joins words with hyphens.
CHANNEL_PREFIX = "e2e-qm-"


def _is_ours(channel: dict, categories: set[str]) -> bool:
    if channel["type"] == DISCORD_CHANNEL_TYPE_CATEGORY:
        return channel["name"].startswith(PREFIX)
    return channel.get("parent_id") in categories or channel["name"].startswith(CHANNEL_PREFIX)


def sweep(discord) -> None:
    """Delete every scratch channel: children first, then categories."""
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

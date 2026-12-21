"""Discord channels named in a text: ``<#id|Label>`` (or Discord's own ``<#id>``).

On Discord a channel is clickable as ``<#id>``, and Discord shows its name; on a page it is a
link to it, labelled as written after ``|`` (« salon Discord » without a label).
"""

import re

#: A channel's mention, with the label a page shows after ``|`` if any.
_MENTION = re.compile(r"<#(\d{1,32})(?:\|([^<>\[\]\n]{1,100}))?>")


def channel_url(guild_id: str | None, channel_id: str) -> str:
    """The address of a channel on Discord.

    Args:
        guild_id: The server.
        channel_id: The channel.

    Returns:
        Its address, which opens Discord on it.
    """
    return f"https://discord.com/channels/{guild_id or '@me'}/{channel_id}"


def mention_channels(text: str) -> str:
    """A text for Discord: each ``<#id|Label>`` becomes ``<#id>``, which Discord names.

    Args:
        text: Markdown.

    Returns:
        The text, its channels clickable on Discord.
    """
    return _MENTION.sub(lambda m: f"<#{m[1]}>", text or "")


def link_channels(text: str, guild_id: str | None) -> str:
    """A text for a page: each ``<#id|Label>`` (or ``<#id>``) becomes a Markdown link to it.

    Args:
        text: Markdown.
        guild_id: The server, for the links.

    Returns:
        The text, its channels linked (their label, or « salon Discord » without one).
    """

    def linked(match: re.Match) -> str:
        label = (match[2] or "").strip() or "salon Discord"
        return f"[{label}]({channel_url(guild_id, match[1])})"

    return _MENTION.sub(linked, text or "")

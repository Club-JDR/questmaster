"""The Discord FAQ channel, kept by the bot: its executor in the outbox.

The channel holds the contents (position 0), then the questions' messages (``faq_messages``),
kept by ``KeptChannel``.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING

from core.repositories.help import HelpArticleRepository, HelpDiscordMessageRepository
from core.services.discord_kept_channel import KeptChannel
from core.utils.help_message import (
    PLACEHOLDER_TEXT,
    contents_message,
    faq_messages,
    message_url,
)

if TYPE_CHECKING:
    from core.services.discord import DiscordService

logger = logging.getLogger(__name__)

#: The setting naming the channel.
HELP_FAQ_CHANNEL_KEY = "HELP_FAQ_CHANNEL_ID"
#: The outbox task bringing the channel up to date.
SYNC_HELP_FAQ_TASK = "sync_help_faq"


def sync_help_faq(discord: DiscordService, _payload: dict, checkpoint: Callable) -> None:
    """Bring the FAQ channel up to date with the published articles marked for Discord.

    Args:
        discord: The Discord service.
        _payload: Nothing (the task stands for the whole channel).
        checkpoint: Commits the messages posted so far (a resumable task).
    """
    from core.services.setting import SettingsService

    settings = SettingsService()
    channel_id = settings.get(HELP_FAQ_CHANNEL_KEY)
    channel = KeptChannel(discord, channel_id or "", checkpoint, HelpDiscordMessageRepository())
    if channel.moved():
        channel.clear()
    if not channel_id:
        logger.warning("No FAQ channel configured; the FAQ is not shown on Discord")
        return
    messages = faq_messages(HelpArticleRepository().get_faq_for_discord())
    if not messages:
        channel.clear()
        return
    if 0 not in channel.rows:  # the contents come first in the channel
        channel.put(0, {"content": PLACEHOLDER_TEXT, "embeds": [], "components": []})
    links = []
    for position, message in enumerate(messages, start=1):
        label = message.pop("label")
        row = channel.put(position, message)
        links.append(
            (label, message_url(settings.get("DISCORD_GUILD_ID"), channel_id, row.message_id))
        )
    channel.keep_only(len(messages) + 1)
    channel.put(0, contents_message(links))
    logger.info(f"FAQ channel up to date: {len(messages)} messages")

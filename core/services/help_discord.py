"""The Discord FAQ channel, kept by the bot: its executor in the outbox.

The channel holds the contents (position 0), then the questions' messages (``faq_messages``).
Each is edited in place when what it shows changed; more messages are posted after the last,
fewer deleted from the end, so that their order and the contents' links hold.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING

from core.exceptions import DiscordAPIError
from core.models import HelpDiscordMessage
from core.repositories.help import HelpArticleRepository, HelpDiscordMessageRepository
from core.utils.help_message import (
    PLACEHOLDER_TEXT,
    contents_message,
    digest,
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


class _Channel:
    """The bot's messages in the channel, posted, edited and deleted one by one."""

    def __init__(self, discord: DiscordService, channel_id: str, checkpoint: Callable):
        self.discord, self.channel_id, self.checkpoint = discord, channel_id, checkpoint
        self.repo = HelpDiscordMessageRepository()
        self.rows = {row.position: row for row in self.repo.get_all_ordered()}

    def _delete(self, row: HelpDiscordMessage) -> None:
        try:
            self.discord.delete_message(row.message_id, row.channel_id)
        except DiscordAPIError as exc:
            if exc.status_code != 404:
                raise
        self.repo.delete(row)
        del self.rows[row.position]
        self.checkpoint(None)

    def clear(self) -> None:
        """Delete every message (the channel moved, or the FAQ is empty)."""
        for row in list(self.rows.values()):
            self._delete(row)

    def keep_only(self, count: int) -> None:
        """Delete the messages from a position on.

        Args:
            count: How many are kept.
        """
        for position in sorted(p for p in self.rows if p >= count):
            self._delete(self.rows[position])

    def put(self, position: int, message: dict) -> HelpDiscordMessage:
        """Show a message at a position: unchanged, edited, or posted.

        Args:
            position: Its place.
            message: Its ``content``, ``embeds`` and ``components``.

        Returns:
            Its row.
        """
        fingerprint = digest(message)
        row = self.rows.get(position)
        if row is not None and row.digest == fingerprint:
            return row
        if row is not None:
            try:
                self.discord.update_message(row.message_id, row.channel_id, **message)
                row.digest = fingerprint
                return row
            except DiscordAPIError as exc:
                if exc.status_code != 404:
                    raise
                logger.info(f"FAQ message {position} was deleted by hand; posting it again")
        sent = self.discord.create_message(
            self.channel_id, allowed_mentions={"parse": []}, **message
        )
        if row is None:
            row = self.repo.add(
                HelpDiscordMessage(
                    position=position,
                    channel_id=self.channel_id,
                    message_id=sent["id"],
                    digest=fingerprint,
                )
            )
            self.rows[position] = row
        row.message_id, row.digest = sent["id"], fingerprint
        self.checkpoint(None)  # a posted message is never lost by a later failure
        return row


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
    channel = _Channel(discord, channel_id or "", checkpoint)
    if any(row.channel_id != channel_id for row in channel.rows.values()):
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

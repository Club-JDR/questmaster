"""A channel whose messages the bot keeps: the FAQ's, the rules'. Used by outbox executors.

Each message has a position. It is edited in place when what it shows changed; more messages
are posted after the last, fewer deleted from the end, so that their order and links hold.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from core.exceptions import DiscordAPIError
from core.utils.help_message import digest

if TYPE_CHECKING:
    from core.services.discord import DiscordService

logger = logging.getLogger(__name__)


class KeptChannel:
    """The bot's messages in a channel, posted, edited and deleted one by one.

    The rows (a model with ``position``, ``channel_id``, ``message_id`` and ``digest``) say
    which message stands where; the checkpoint commits them as the task goes.
    """

    def __init__(
        self,
        discord: DiscordService,
        channel_id: str,
        checkpoint: Callable,
        repository: Any,
    ):
        self.discord, self.channel_id, self.checkpoint = discord, channel_id, checkpoint
        self.repo = repository
        self.rows = {row.position: row for row in self.repo.get_all_ordered()}

    def moved(self) -> bool:
        """Whether a message stands in another channel than the one set.

        Returns:
            True when the channel changed since the messages were posted.
        """
        return any(row.channel_id != self.channel_id for row in self.rows.values())

    def _delete(self, row: Any) -> None:
        try:
            self.discord.delete_message(row.message_id, row.channel_id)
        except DiscordAPIError as exc:
            if exc.status_code != 404:
                raise
        self.repo.delete(row)
        del self.rows[row.position]
        self.checkpoint(None)

    def clear(self) -> None:
        """Delete every message (the channel moved, or there is nothing to show)."""
        rows = list(self.rows.values())  # a copy: _delete removes each from self.rows
        for row in rows:
            self._delete(row)

    def keep_only(self, count: int) -> None:
        """Delete the messages from a position on.

        Args:
            count: How many are kept.
        """
        for position in sorted(p for p in self.rows if p >= count):
            self._delete(self.rows[position])

    def put(self, position: int, message: dict) -> Any:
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
                logger.info(f"Message {position} was deleted by hand; posting it again")
        sent = self.discord.create_message(
            self.channel_id, allowed_mentions={"parse": []}, **message
        )
        if row is None:
            row = self.repo.add(
                self.repo.model_class(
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

"""The Discord rules channel, kept by the bot: its executor in the outbox.

The channel holds the general rules' messages, then the GM rules' (``rules_messages``), each
document as its version in force has it, kept by ``KeptChannel``.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING

from config.constants import RULES_DOCUMENTS
from core.repositories.rules import RulesDiscordMessageRepository, RuleVersionRepository
from core.services.discord_kept_channel import KeptChannel
from core.utils.rules_message import rules_messages

if TYPE_CHECKING:
    from core.services.discord import DiscordService

logger = logging.getLogger(__name__)

#: The setting naming the channel.
RULES_CHANNEL_KEY = "RULES_CHANNEL_ID"
#: The outbox task bringing the channel up to date.
SYNC_RULES_TASK = "sync_rules"


def sync_rules(discord: DiscordService, _payload: dict, checkpoint: Callable) -> None:
    """Bring the rules channel up to date with the versions in force.

    Args:
        discord: The Discord service.
        _payload: Nothing (the task stands for the whole channel).
        checkpoint: Commits the messages posted so far (a resumable task).
    """
    from core.services.setting import SettingsService

    channel_id = SettingsService().get(RULES_CHANNEL_KEY)
    channel = KeptChannel(discord, channel_id or "", checkpoint, RulesDiscordMessageRepository())
    if channel.moved():
        channel.clear()
    if not channel_id:
        logger.warning("No rules channel configured; the rules are not shown on Discord")
        return
    versions = RuleVersionRepository()
    messages = [
        message
        for document in RULES_DOCUMENTS
        if (version := versions.get_latest(document))
        for message in rules_messages(version)
    ]
    for position, message in enumerate(messages):
        channel.put(position, message)
    channel.keep_only(len(messages))
    logger.info(f"Rules channel up to date: {len(messages)} messages")

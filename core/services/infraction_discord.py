"""The infractions on Discord: the outbox's executor reporting one in its moderation post.

An infraction linked to a post of the moderation forum is reported there by one bot message,
edited as the infraction changes. A deleted infraction, or one moved to another post, has its
message removed by the outbox's ``delete_message``.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from core.exceptions import DiscordAPIError
from core.extensions import db
from core.models import Infraction
from core.services.rules import find_article, find_breach
from core.utils.infraction_message import infraction_message

if TYPE_CHECKING:
    from core.services.discord import DiscordService

logger = logging.getLogger(__name__)

#: Posts an infraction's message in its post, or brings it up to date.
SYNC_INFRACTION_POST_TASK = "sync_infraction_post"


def _message(infraction: Infraction) -> dict:
    """The infraction's message, its article and breach as they then read."""
    cited = find_article(infraction.rule_version, infraction.rule_article_id)
    breach = find_breach(cited.article, infraction.rule_breach_id) if cited else None
    article = (cited.document, cited.number, cited.article) if cited else None
    return infraction_message(infraction, article, breach)


def sync_infraction_post(discord: DiscordService, payload: dict) -> None:
    """Post an infraction's message in its post, or edit it (posted again if deleted by hand).

    Args:
        discord: The Discord service.
        payload: ``infraction_id``.

    Raises:
        DiscordAPIError: When Discord refuses, but for a message or a post deleted by hand.
    """
    infraction = db.session.get(Infraction, payload["infraction_id"])
    if infraction is None or not infraction.moderation_post_id:
        logger.info(f"Infraction {payload['infraction_id']} is gone or has no post; nothing to do")
        return
    message = _message(infraction)
    post_id = infraction.moderation_post_id
    if infraction.post_message_id:
        try:
            discord.update_message(infraction.post_message_id, post_id, content=message["content"])
            return
        except DiscordAPIError as e:
            if e.status_code != 404:
                raise
            logger.info(f"Message of infraction {infraction.id} was deleted by hand")
    try:
        sent = discord.create_message(post_id, **message)
    except DiscordAPIError as e:
        if e.status_code != 404:
            raise
        logger.warning(f"Post {post_id} of infraction {infraction.id} no longer exists")
        return
    infraction.post_message_id = sent["id"]
    logger.info(f"Infraction {infraction.id} reported in post {post_id}")

"""Announce the site's news articles on Discord, for those whose box is ticked.

Once, when the article is online: a scheduled one at its date. Changing or publishing it again
posts nothing more.
"""

import logging

from core.exceptions import ValidationError
from core.extensions import db
from core.models import Post
from core.repositories.post import PostRepository
from core.services.discord_directory import DiscordDirectoryService
from core.services.discord_outbox import ANNOUNCE_POST_TASK, DiscordOutboxService
from core.services.setting import SettingsService
from core.utils.timezone import now_utc

logger = logging.getLogger(__name__)


class PostAnnouncementService:
    """Check where an article goes, and announce those whose time has come."""

    def __init__(self, repository=None, outbox=None, settings_service=None, directory=None):
        self.posts = repository or PostRepository()
        self.outbox = outbox or DiscordOutboxService()
        self.settings = settings_service or SettingsService()
        self.directory = directory or DiscordDirectoryService()

    def _default_channel(self) -> str | None:
        return self.settings.get("NEWS_CHANNEL_ID") or None

    def channels(self, user_id: str) -> dict:
        """Where someone may announce an article.

        Args:
            user_id: Who writes it.

        Returns:
            ``has_default`` (whether the setting gives a channel) and ``channels``, the
            postable ones (``channel_id``, ``label``, ``category``, ``delegates``): the
            server's but the games' own for an admin, the delegates' list for anyone else.
        """
        return {
            "has_default": self._default_channel() is not None,
            "channels": self.directory.postable_channels(user_id),
        }

    def clean(self, data: dict, post: Post | None, *, online: bool, writer_id: str | None) -> dict:
        """Check an article's announcement.

        Args:
            data: ``announce`` and ``announce_channel_id``, both optional.
            post: The article as saved, None when creating.
            online: Whether it is being published: an announcement then needs a channel.
            writer_id: Who saves it: a channel they may not post in is refused, unless the
                article already had it.

        Returns:
            Both fields, ready to set on the model.

        Raises:
            ValidationError: A channel that is not a postable one (``announce_channel_id``),
                or code ``ANNOUNCE_NO_CHANNEL``.
        """
        announce = bool(data.get("announce"))
        channel_id = (data.get("announce_channel_id") or "").strip() or None
        kept = post is not None and channel_id == post.announce_channel_id
        if (
            channel_id
            and not kept
            and self.directory.postable_channel(channel_id, writer_id) is None
        ):
            raise ValidationError("Not a postable channel.", field="announce_channel_id")
        announced = post is not None and post.announced_at is not None
        waits = announce and online and not announced
        if waits and not channel_id and self._default_channel() is None:
            raise ValidationError(
                "No channel to announce it in.", field="announce", code="ANNOUNCE_NO_CHANNEL"
            )
        return {"announce": announce, "announce_channel_id": channel_id}

    def announce_due(self) -> int:
        """Queue the announcement of the articles now online, once each.

        An article without any channel (its setting emptied since) waits for one.

        Returns:
            How many.
        """
        default = self._default_channel()
        due = [
            post
            for post in self.posts.due_for_announcement(now_utc())
            if post.announce_channel_id or default
        ]
        for post in due:
            post.announced_at = now_utc()
            self.outbox.enqueue(ANNOUNCE_POST_TASK, {"post_id": post.id})
        db.session.commit()
        return len(due)

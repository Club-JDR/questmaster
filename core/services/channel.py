"""Channel service for Discord category management."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from sqlalchemy.exc import SQLAlchemyError

from config.constants import DISCORD_CHANNEL_TYPE_TEXT
from core.exceptions import DiscordAPIError, NotFoundError, ValidationError
from core.extensions import db
from core.models import Channel
from core.repositories.base import Pagination
from core.repositories.channel import ChannelRepository
from core.utils.logger import sanitize_log_value

if TYPE_CHECKING:
    from core.models import Game
    from core.services.discord import DiscordService

logger = logging.getLogger(__name__)


class ChannelService:
    """Service layer for Channel (Discord category) management.

    Handles category size tracking for Discord channel organization.
    """

    def __init__(self, repository=None):
        self.repo = repository or ChannelRepository()

    def get_all(self) -> list[Channel]:
        """Get all channel categories.

        Returns:
            List of Channel instances.
        """
        return self.repo.get_all()

    def list_paginated(
        self, page: int = 1, per_page: int = 25, search: str | None = None
    ) -> Pagination:
        """Get a paginated, optionally searched, list of channel categories.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            search: Optional term matched against channel ID and type.

        Returns:
            Pagination result of Channel instances.
        """
        return self.repo.paginate(page=page, per_page=per_page, search=search)

    def get_by_id(self, channel_id: str) -> Channel:
        """Get a channel category by ID.

        Args:
            channel_id: Discord channel (category) ID.

        Returns:
            Channel instance.

        Raises:
            NotFoundError: If the channel does not exist.
        """
        channel = self.repo.get_by_id(channel_id)
        if not channel:
            raise NotFoundError(
                f"Channel with id {channel_id} not found",
                resource_type="Channel",
                resource_id=channel_id,
            )
        return channel

    def create(self, channel_id: str, type: str, size: int = 0) -> Channel:
        """Create a new channel category.

        Args:
            channel_id: Discord channel (category) ID.
            type: Game type served by this category (oneshot or campaign).
            size: Initial channel count. Defaults to 0.

        Returns:
            Created Channel instance.

        Raises:
            ValidationError: If a channel with this ID already exists.
        """
        if self.repo.get_by_id(channel_id):
            raise ValidationError("Channel id already exists.", field="id")
        channel = Channel(id=channel_id, type=type, size=size)
        self.repo.add(channel)
        db.session.commit()
        logger.info(
            f"Channel category {sanitize_log_value(channel_id)} registered "
            f"(type={sanitize_log_value(type)}, size={size})"
        )
        return channel

    def update(self, channel_id: str, data: dict) -> Channel:
        """Update an existing channel category.

        Args:
            channel_id: Discord channel (category) ID.
            data: Dictionary of fields to update.

        Returns:
            Updated Channel instance.
        """
        channel = self.repo.get_by_id_or_404(channel_id)
        channel.update_from_dict(data)
        db.session.commit()
        logger.info(f"Channel category {sanitize_log_value(channel_id)} updated")
        return channel

    def delete(self, channel_id: str) -> None:
        """Delete a channel category.

        Args:
            channel_id: Discord channel (category) ID.
        """
        channel = self.repo.get_by_id_or_404(channel_id)
        self.repo.delete(channel)
        db.session.commit()
        logger.info(f"Channel category {sanitize_log_value(channel_id)} deleted")

    def get_category(self, game_type: str) -> Channel:
        """Get the smallest category for a game type.

        Args:
            game_type: Type of game (oneshot, campaign).

        Returns:
            Channel category with smallest size.

        Raises:
            NotFoundError: If no category found for type.
        """
        category = self.repo.get_smallest_by_type(game_type)
        if not category:
            raise NotFoundError(
                f"No channel category found for type '{game_type}'",
                resource_type="Channel",
            )
        return category

    def increment_size(self, channel: Channel) -> None:
        """Increment the channel count for a category.

        Args:
            channel: Channel category to increment.
        """
        self.repo.increment_size(channel)

    def reconcile_sizes(self, discord_service: DiscordService) -> list[dict]:
        """Correct every tracked category's ``size`` from its real Discord channel count.

        Fetches the guild channel list once, counts GUILD_TEXT children per category,
        and updates any ``Channel.size`` that has drifted. Commits once when at least
        one size changed.

        Args:
            discord_service: DiscordService used to read the guild's channels.

        Returns:
            List of ``{"id", "old", "new"}`` dicts for each corrected category
            (empty if everything already matched).
        """
        channels = discord_service.list_guild_channels()
        counts: dict[str, int] = {}
        for c in channels:
            if c.get("type") == DISCORD_CHANNEL_TYPE_TEXT and c.get("parent_id"):
                counts[c["parent_id"]] = counts.get(c["parent_id"], 0) + 1

        corrections = []
        for category in self.repo.get_all():
            real = counts.get(category.id, 0)
            if category.size != real:
                corrections.append({"id": category.id, "old": category.size, "new": real})
                category.size = real
        if corrections:
            db.session.commit()
            logger.info(f"Reconciled {len(corrections)} category size(s): {corrections}")
        return corrections

    def create_category(self, discord_service: DiscordService, type: str) -> Channel:
        """Create a Discord category for a game type and register it.

        The category is named per the admin-configured templates with the next
        per-type sequence number, created on Discord, then stored locally with
        ``size=0``.

        Args:
            discord_service: DiscordService used to create the Discord category.
            type: Game type the category serves (``oneshot`` or ``campaign``).

        Returns:
            The created Channel (Discord category) record.

        Raises:
            ValidationError: If ``type`` is not a known game type.
        """
        from core.services.setting import SettingsService

        templates = SettingsService().get_category_name_templates()
        if type not in templates:
            raise ValidationError("Unknown game type.", field="type")
        next_n = self.repo.count_by_type(type) + 1
        name = templates[type].format(n=next_n)
        discord_id = discord_service.create_category(name)["id"]
        channel = Channel(id=discord_id, type=type, size=0)
        self.repo.add(channel)
        db.session.commit()
        logger.info(f"Created Discord category '{name}' (id={discord_id}, type={type})")
        return channel

    def auto_provision_if_full(self, discord_service: DiscordService, type: str) -> Channel | None:
        """Create a new category for ``type`` when its least-full category is near the cap.

        Reads the smallest category for the type; if even that one is at/above the
        admin-configured auto-provision threshold (so every category of the type is
        near full), provisions a fresh one. Also bootstraps a category for a type
        that has none yet. A no-op otherwise.

        Args:
            discord_service: DiscordService used to create the category.
            type: Game type to check.

        Returns:
            The newly created Channel, or ``None`` when no provisioning was needed.
        """
        from core.services.setting import SettingsService

        threshold = SettingsService().get_category_auto_threshold()
        smallest = self.repo.get_smallest_by_type(type)
        if smallest is None or smallest.size >= threshold:
            return self.create_category(discord_service, type)
        return None

    def move_game_channel(
        self, discord_service: DiscordService, game: Game, new_type: str
    ) -> None:
        """Move a game's Discord channel to a category matching its new type.

        Used when a game's type changes after its channel already exists (e.g. a
        one-shot upgraded to a campaign): relocates the channel on Discord and
        keeps tracked category sizes in sync. A no-op if the game has no channel
        yet (nothing to move), or if it already is in a category of that type (a
        retried call, whose smallest category may be another one by now).

        Args:
            discord_service: DiscordService instance for API calls.
            game: Game instance whose channel should be relocated.
            new_type: Destination game type (``oneshot`` or ``campaign``).

        Raises:
            NotFoundError: If no category is registered for ``new_type``.
            DiscordAPIError: If the Discord channel move itself fails.
        """
        if not game.channel:
            return

        old_parent_id = None
        try:
            old_parent_id = discord_service.get_channel(game.channel).get("parent_id")
        except DiscordAPIError as e:
            logger.warning(
                f"Could not read current category for channel {game.channel}: {e}. "
                "Tracked category sizes may be out of sync; run reconcile_sizes to correct them."
            )

        old_category = self.repo.get_by_id(old_parent_id) if old_parent_id else None
        if old_category is not None and old_category.type == new_type:
            return

        destination = self.get_category(new_type)
        discord_service.update_channel_parent(game.channel, destination.id)
        logger.info(f"Channel {game.channel} moved to category {destination.id}")

        if old_parent_id is None:
            # Previous category unknown (the read above failed): skip size
            # bookkeeping entirely rather than incrementing the destination
            # without a matching decrement, which would drift the tracked
            # counts upward every time this happens.
            return
        if old_category:
            self.repo.decrement_size(old_category)
        self.repo.increment_size(destination)
        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            logger.exception(f"Failed to persist category size change for channel {game.channel}")
            raise

    def release_game_channel(self, discord_service: DiscordService, channel_id: str) -> None:
        """Delete a game's Discord channel and free its slot in the tracked category.

        Outbox executor for an archived game's channel: reads the channel's
        category, deletes the channel, then decrements that category's tracked
        size. A channel that is already gone (404) counts as deleted; its slot is
        left to the daily ``reconcile_sizes``, the category being unknown.
        Does not commit: the outbox drain commits with the task's status.

        Args:
            discord_service: DiscordService instance for API calls.
            channel_id: Discord ID of the channel to delete.

        Raises:
            DiscordAPIError: If reading or deleting the channel fails (other than 404).
        """
        try:
            parent_id = discord_service.get_channel(channel_id).get("parent_id")
        except DiscordAPIError as e:
            if e.status_code != 404:
                raise
            logger.info(f"Channel {channel_id} already deleted")
            return

        discord_service.delete_channel(channel_id)
        logger.info(f"Channel {channel_id} deleted")

        category = self.repo.get_by_id(parent_id) if parent_id else None
        if category:
            self.repo.decrement_size(category)
            logger.info(f"Decreased size of category {category.id} to {category.size}")

"""DiscordMessage repository for admin-sent Discord message data access."""

from sqlalchemy import func
from sqlalchemy.orm import Query

from core.models import DiscordMessage
from core.repositories.base import BaseRepository, Pagination, paginate_query
from core.repositories.list_filters import DiscordMessageFilters, json_list_filled

#: What a message may be made of, as the filters name them.
MESSAGE_PARTS = ("content", "embeds", "buttons")


class DiscordMessageRepository(BaseRepository[DiscordMessage]):
    """Repository for DiscordMessage entities."""

    model_class = DiscordMessage

    #: Columns matched by paginated list searches (embeds are cast to text so a
    #: search hits embed titles/descriptions stored in the JSON list).
    search_columns = [DiscordMessage.content, DiscordMessage.embeds]

    def base_query(self) -> Query:
        """Return all messages ordered by channel, then send time (newest first).

        Ordering by channel keeps each channel's messages contiguous so the list
        view can group them by channel.

        Returns:
            A SQLAlchemy query over DiscordMessage.
        """
        return self.session.query(DiscordMessage).order_by(
            DiscordMessage.channel_label, DiscordMessage.sent_at.desc()
        )

    def paginate_filtered(
        self,
        page: int = 1,
        per_page: int = 25,
        filters: DiscordMessageFilters = DiscordMessageFilters(),
    ) -> Pagination:
        """Return a page of messages (by channel, newest first), filtered.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            filters: Text, channel and parts (see :class:`DiscordMessageFilters`).

        Returns:
            Pagination result for the requested page.
        """
        query = self.apply_search(self.base_query(), filters.search)
        if filters.channel_id:
            query = query.filter(DiscordMessage.channel_id == filters.channel_id)
        for part in filters.with_parts:
            query = query.filter(_has_part(part))
        for part in filters.without_parts:
            query = query.filter(~_has_part(part))
        return paginate_query(query, page, per_page)


def _has_part(part: str):
    """The condition: a message has some content, embeds or buttons (``MESSAGE_PARTS``)."""
    if part == "content":
        return func.coalesce(func.trim(DiscordMessage.content), "") != ""
    return json_list_filled(DiscordMessage.embeds if part == "embeds" else DiscordMessage.buttons)

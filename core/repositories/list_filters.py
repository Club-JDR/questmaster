"""Filters of the admin lists, and the query helpers they share.

Each admin list searched by the API (the audit trail, the Discord outbox and
messages, the site's pages and articles) takes one of these dataclasses: what
the admin's search field asked for, already parsed by the API.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import String, cast, func
from sqlalchemy.orm import Query


@dataclass(frozen=True)
class Bounds:
    """An inclusive integer range; a missing end is open."""

    min: int | None = None
    max: int | None = None


@dataclass(frozen=True)
class GameEventFilters:
    """The audit trail's filters.

    Attributes:
        search: Matched against the action, the description, the game slug and the user.
        actions: Keep these actions only (any of them).
        user: Text the acting user's name contains.
        game: Text the game's name or slug contains.
        start: Keep events at or after this instant.
        end: Keep events at or before this instant.
    """

    search: str | None = None
    actions: tuple[str, ...] = ()
    user: str | None = None
    game: str | None = None
    start: datetime | None = None
    end: datetime | None = None


@dataclass(frozen=True)
class AppLogFilters:
    """The application logs' filters.

    Attributes:
        level_no: Minimum numeric level; keeps records at this level and above.
        start: Keep records emitted at or after this UTC instant.
        end: Keep records emitted at or before this UTC instant.
        logger: Logger-name substring (case-insensitive).
        search: Matched (case-insensitively) against the message, the logger name
            and the trace id.
    """

    level_no: int | None = None
    start: datetime | None = None
    end: datetime | None = None
    logger: str | None = None
    search: str | None = None


@dataclass(frozen=True)
class DiscordTaskFilters:
    """The Discord outbox's filters.

    Attributes:
        status: Keep this status only.
        start: Keep tasks created at or after this instant.
        end: Keep tasks created at or before this instant.
        attempts: Keep tasks whose attempt count is in this range.
    """

    status: str | None = None
    start: datetime | None = None
    end: datetime | None = None
    attempts: Bounds = Bounds()


@dataclass(frozen=True)
class DiscordMessageFilters:
    """The sent Discord messages' filters.

    Attributes:
        search: Matched against the content and the embeds.
        channel_id: Keep the messages of this channel.
        with_parts: Keep messages that have each of these parts
            (``content``, ``embeds``, ``buttons``).
        without_parts: Keep messages that have none of these parts.
    """

    search: str | None = None
    channel_id: str | None = None
    with_parts: tuple[str, ...] = ()
    without_parts: tuple[str, ...] = ()


@dataclass(frozen=True)
class ContentFilters:
    """The site pages' and articles' filters.

    Attributes:
        search: Matched against the title and the slug.
        status: Keep this status only (``draft``, ``published``).
        in_menu: Pages only: keep those shown (True) or not shown (False) in the menu.
        author: Articles only: text the author's name contains.
        seo: Keep content whose last SEO score is in this range (unscored content is left out).
    """

    search: str | None = None
    status: str | None = None
    in_menu: bool | None = None
    author: str | None = None
    seo: Bounds = Bounds()


def filter_bounds(query: Query, column, bounds: Bounds) -> Query:
    """Keep the rows whose column lies within inclusive bounds.

    Args:
        query: The query to filter.
        column: The integer column compared.
        bounds: The range; a missing end is open, both missing leaves the query as is.

    Returns:
        The (possibly) filtered query.
    """
    if bounds.min is not None:
        query = query.filter(column >= bounds.min)
    if bounds.max is not None:
        query = query.filter(column <= bounds.max)
    return query


def filter_period(query: Query, column, start: datetime | None, end: datetime | None) -> Query:
    """Keep the rows whose timestamp lies within inclusive bounds.

    Args:
        query: The query to filter.
        column: The timestamp column compared.
        start: Lower bound, or None.
        end: Upper bound, or None.

    Returns:
        The (possibly) filtered query.
    """
    if start is not None:
        query = query.filter(column >= start)
    if end is not None:
        query = query.filter(column <= end)
    return query


def json_list_filled(column):
    """A condition: a JSON list column holds at least one item (not NULL, ``null`` or ``[]``).

    Args:
        column: The JSON column.

    Returns:
        The SQL condition.
    """
    return func.coalesce(cast(column, String), "[]").notin_(["[]", "null"])

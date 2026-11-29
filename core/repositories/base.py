"""Base repository with generic CRUD operations."""

import math

from sqlalchemy import String, cast, inspect, or_
from sqlalchemy.orm import Query

from core.exceptions import NotFoundError
from core.extensions import db


class Pagination[T]:
    """Lightweight, query-agnostic pagination result.

    Mirrors the subset of the Flask-SQLAlchemy ``Pagination`` API consumed by
    the admin templates, but is built from the legacy ``session.query`` API
    used throughout the repository layer.

    Attributes:
        items: Entities on the current page.
        total: Total number of matching entities across all pages.
        page: Current page number (1-based).
        per_page: Number of items per page.
    """

    def __init__(self, items: list[T], total: int, page: int, per_page: int):
        self.items = items
        self.total = total
        self.page = page
        self.per_page = per_page

    @property
    def pages(self) -> int:
        """Total number of pages."""
        if self.per_page == 0 or self.total == 0:
            return 0
        return math.ceil(self.total / self.per_page)


def paginate_query(query, page: int, per_page: int) -> Pagination:
    """Paginate a SQLAlchemy query into a :class:`Pagination` result.

    The primary key is added as the last sort key: rows equal on the query's own
    keys would otherwise be free to move between two pages.

    Args:
        query: A (possibly filtered/ordered) legacy SQLAlchemy query.
        page: Requested page number (clamped to a minimum of 1).
        per_page: Items per page (clamped to a minimum of 1).

    Returns:
        Pagination wrapping the current page of results and the total count.
    """
    page = max(1, page)
    per_page = max(1, per_page)
    total = query.order_by(None).count()
    entity = query.column_descriptions[0]["entity"]
    query = query.order_by(*inspect(entity).primary_key)
    items = query.limit(per_page).offset((page - 1) * per_page).all()
    return Pagination(items=items, total=total, page=page, per_page=per_page)


class BaseRepository[T]:
    """Base repository providing common CRUD operations.

    Repositories never commit — they only add, flush, and delete.
    The service layer owns the transaction boundary.
    """

    model_class: type[T]

    #: Columns matched (case-insensitively) by :meth:`paginate` searches.
    #: Subclasses override this to opt list views into search.
    search_columns: list = []

    def __init__(self, session=None):
        self.session = session or db.session

    def base_query(self) -> Query:
        """Return the base query used for listing and pagination.

        Subclasses override this to apply default ordering or joins.

        Returns:
            A SQLAlchemy query over ``model_class``.
        """
        return self.session.query(self.model_class)

    def apply_search(self, query: Query, search: str | None) -> Query:
        """Apply a case-insensitive search filter over ``search_columns``.

        Args:
            query: The query to filter.
            search: Search term, or None/empty to skip filtering.

        Returns:
            The (possibly) filtered query.
        """
        if not search or not self.search_columns:
            return query
        matches = [
            cast(col, String).icontains(search, autoescape=True) for col in self.search_columns
        ]
        return query.filter(or_(*matches))

    def find_matching(self, search: str, limit: int) -> list[T]:
        """The first entities whose ``search_columns`` contain a term, in ``base_query`` order.

        Args:
            search: Search term (case-insensitive).
            limit: Most entities returned.

        Returns:
            Up to ``limit`` matching entities.
        """
        return self.apply_search(self.base_query(), search).limit(limit).all()

    def paginate(self, page: int = 1, per_page: int = 25, search: str | None = None) -> Pagination:
        """Return a paginated, optionally searched, list of entities.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            search: Optional search term applied to ``search_columns``.

        Returns:
            Pagination result for the requested page.
        """
        query = self.apply_search(self.base_query(), search)
        return paginate_query(query, page, per_page)

    def get_by_id(self, id: int) -> T | None:
        """Retrieve an entity by its primary key.

        Args:
            id: Primary key value.

        Returns:
            Entity instance, or None if not found.
        """
        return self.session.get(self.model_class, id)

    def count_existing(self, ids: list[int]) -> int:
        """Count how many of some primary keys exist, in one query.

        Args:
            ids: Distinct primary key values.

        Returns:
            How many of them match a row.
        """
        if not ids:
            return 0
        key = inspect(self.model_class).primary_key[0]
        return self.session.query(key).filter(key.in_(ids)).count()

    def get_by_id_or_404(self, id: int) -> T:
        """Retrieve an entity by ID, which must exist.

        Args:
            id: Primary key value.

        Returns:
            Entity instance.

        Raises:
            NotFoundError: If entity does not exist.
        """
        entity = self.get_by_id(id)
        if entity is None:
            name = self.model_class.__name__
            raise NotFoundError(f"{name} not found", resource_type=name, resource_id=id)
        return entity

    def get_all(self) -> list[T]:
        """Retrieve all entities of this type.

        Returns:
            List of all entity instances.
        """
        return self.session.query(self.model_class).all()

    def add(self, entity: T) -> T:
        """Add an entity to the session and flush.

        Args:
            entity: Entity instance to persist.

        Returns:
            The persisted entity.
        """
        self.session.add(entity)
        self.session.flush()
        return entity

    def delete(self, entity: T) -> None:
        """Delete an entity from the session and flush.

        Args:
            entity: Entity instance to remove.
        """
        self.session.delete(entity)
        self.session.flush()

    def count(self) -> int:
        """Return the total count of entities.

        Returns:
            Integer count.
        """
        return self.session.query(self.model_class).count()

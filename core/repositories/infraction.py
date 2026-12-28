"""Infraction repository for moderation-log data access."""

from datetime import datetime

from sqlalchemy import String, cast, func, or_
from sqlalchemy.orm import Query, selectinload

from core.models import Infraction, User
from core.repositories.base import BaseRepository, Pagination, paginate_query


class InfractionRepository(BaseRepository[Infraction]):
    """Data access for moderation infractions (query-only, no commits)."""

    model_class = Infraction

    def base_query(self):
        """Return all infractions ordered newest-first, joined to the user."""
        return (
            self.session.query(Infraction)
            .options(selectinload(Infraction.rule_version), selectinload(Infraction.todo))
            .outerjoin(Infraction.user)
            .order_by(Infraction.created_at.desc())
        )

    def count_since(self, since: datetime) -> int:
        """How many infractions were issued since an instant.

        Args:
            since: The instant.

        Returns:
            The number of infractions issued at or after it.
        """
        return (
            self.session.query(func.count(Infraction.id))
            .filter(Infraction.created_at >= since)
            .scalar()
        )

    def apply_search(self, query: Query, search: str | None) -> Query:
        """Search across the typed rule article, reason, and the warned user's name/ID.

        Args:
            query: The query to filter.
            search: Search term, or None/empty to skip filtering.

        Returns:
            The (possibly) filtered query.
        """
        if not search:
            return query
        return query.filter(
            or_(
                Infraction.rule_article.icontains(search, autoescape=True),
                Infraction.reason.icontains(search, autoescape=True),
                User.name.icontains(search, autoescape=True),
                cast(Infraction.user_id, String).icontains(search, autoescape=True),
            )
        )

    def paginate(
        self,
        page: int = 1,
        per_page: int = 25,
        search: str | None = None,
        severity: int | None = None,
    ) -> Pagination:
        """Return a paginated list of infractions, optionally searched and filtered.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            search: Optional term matched against rule/reason/user.
            severity: Optional exact severity level to keep.

        Returns:
            Pagination result of Infraction instances.
        """
        query = self.apply_search(self.base_query(), search)
        if severity is not None:
            query = query.filter(Infraction.severity == severity)
        return paginate_query(query, page, per_page)

    def list_for_user(self, user_id: str) -> list[Infraction]:
        """Return every infraction issued against a user, newest first.

        Args:
            user_id: Discord ID of the warned user.

        Returns:
            List of :class:`Infraction` rows.
        """
        return (
            self.session.query(Infraction)
            .options(selectinload(Infraction.rule_version), selectinload(Infraction.todo))
            .filter(Infraction.user_id == user_id)
            .order_by(Infraction.created_at.desc())
            .all()
        )

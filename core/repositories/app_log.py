"""AppLog repository for application log data access."""

from datetime import datetime

from sqlalchemy import or_

from core.models import AppLog
from core.repositories.base import BaseRepository, Pagination, paginate_query
from core.repositories.list_filters import AppLogFilters


class AppLogRepository(BaseRepository[AppLog]):
    """Repository for AppLog entities."""

    model_class = AppLog

    def base_query(self):
        """Return all log records ordered newest-first."""
        return self.session.query(AppLog).order_by(AppLog.timestamp.desc())

    def paginate_filtered(
        self, page: int = 1, per_page: int = 25, filters: AppLogFilters = AppLogFilters()
    ) -> Pagination:
        """Return a paginated, filtered page of log records (newest first).

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            filters: What to keep (see :class:`AppLogFilters`).

        Returns:
            Pagination result for the requested page.
        """
        query = self.base_query()
        if filters.level_no is not None:
            query = query.filter(AppLog.level_no >= filters.level_no)
        if filters.start is not None:
            query = query.filter(AppLog.timestamp >= filters.start)
        if filters.end is not None:
            query = query.filter(AppLog.timestamp <= filters.end)
        if filters.logger:
            query = query.filter(AppLog.logger.icontains(filters.logger, autoescape=True))
        if filters.search:
            query = query.filter(
                or_(
                    AppLog.message.icontains(filters.search, autoescape=True),
                    AppLog.logger.icontains(filters.search, autoescape=True),
                    AppLog.trace_id.icontains(filters.search, autoescape=True),
                )
            )
        return paginate_query(query, page, per_page)

    def prune(self, before: datetime) -> int:
        """Bulk-delete log records older than the given timestamp.

        Args:
            before: Records with a strictly older timestamp are deleted.

        Returns:
            Number of deleted rows (not committed — the service commits).
        """
        return (
            self.session.query(AppLog)
            .filter(AppLog.timestamp < before)
            .delete(synchronize_session=False)
        )

"""AppLog service for browsing and pruning application logs."""

from datetime import datetime, timedelta, timezone

from core.extensions import db
from core.repositories.app_log import AppLogRepository
from core.repositories.base import Pagination
from core.repositories.list_filters import AppLogFilters

DEFAULT_RETENTION_DAYS = 30


class AppLogService:
    """Service layer for the application log records.

    Records are *written* by ``DatabaseLogHandler`` outside any service; this
    service only reads (admin page) and prunes (scheduled retention job).
    """

    def __init__(self, repository=None):
        self.repo = repository or AppLogRepository()

    def list_paginated(
        self, page: int = 1, per_page: int = 25, filters: AppLogFilters = AppLogFilters()
    ) -> Pagination:
        """Get a paginated, filtered page of application log records.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            filters: What to keep (see :class:`AppLogFilters`).

        Returns:
            Pagination result of AppLog instances (newest first).
        """
        return self.repo.paginate_filtered(page, per_page, filters)

    def prune(self, retention_days: int = DEFAULT_RETENTION_DAYS) -> int:
        """Delete log records older than the retention window and commit.

        Args:
            retention_days: Records older than this many days are deleted.

        Returns:
            Number of deleted rows.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
        deleted = self.repo.prune(cutoff)
        db.session.commit()
        return deleted

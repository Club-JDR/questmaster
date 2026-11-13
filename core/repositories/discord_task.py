"""DiscordTask repository: data access for the Discord outbox."""

from datetime import datetime

from sqlalchemy import exists, func
from sqlalchemy.orm import aliased

from core.models import DiscordTask
from core.repositories.base import BaseRepository, Pagination, paginate_query


class DiscordTaskRepository(BaseRepository[DiscordTask]):
    """Repository for DiscordTask entities (queries only, never commits)."""

    model_class = DiscordTask

    def base_query(self):
        """Return all tasks, newest first (admin list order)."""
        return self.session.query(DiscordTask).order_by(DiscordTask.id.desc())

    def paginate_by_status(
        self, page: int = 1, per_page: int = 25, status: str | None = None
    ) -> Pagination:
        """Return a page of tasks, newest first, optionally filtered by status.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            status: Keep only tasks in this status, when given.

        Returns:
            Pagination result for the requested page.
        """
        query = self.base_query()
        if status:
            query = query.filter(DiscordTask.status == status)
        return paginate_query(query, page, per_page)

    def claim_next_due(self, now: datetime) -> DiscordTask | None:
        """Lock and return the oldest task that may run now.

        A pending task is eligible once its ``next_attempt_at`` has passed and no
        *older* pending task of the same game is still waiting (per-game FIFO:
        e.g. an unregistration never overtakes the registration it follows while
        that one is being retried). Tasks without a game are independent.
        Dead-lettered tasks do not block their game's later tasks.

        Args:
            now: Current UTC time.

        Returns:
            The locked task (``FOR UPDATE SKIP LOCKED``), or None when nothing is due.
        """
        earlier = aliased(DiscordTask)
        blocked = exists().where(
            earlier.game_id == DiscordTask.game_id,
            earlier.status == "pending",
            earlier.id < DiscordTask.id,
        )
        return (
            self.session.query(DiscordTask)
            .filter(
                DiscordTask.status == "pending",
                DiscordTask.next_attempt_at <= now,
                ~blocked,
            )
            .order_by(DiscordTask.id)
            .limit(1)
            .with_for_update(skip_locked=True, of=DiscordTask)
            .one_or_none()
        )

    def count_by_status(self) -> dict[str, int]:
        """Count tasks per status.

        Returns:
            Mapping of status to number of tasks (statuses with no task omitted).
        """
        rows = (
            self.session.query(DiscordTask.status, func.count(DiscordTask.id))
            .group_by(DiscordTask.status)
            .all()
        )
        return dict(rows)

    def list_for_game(self, game_id: int) -> list[DiscordTask]:
        """Return a game's tasks in execution order.

        Args:
            game_id: Game primary key.

        Returns:
            The game's tasks, oldest first.
        """
        return (
            self.session.query(DiscordTask)
            .filter(DiscordTask.game_id == game_id)
            .order_by(DiscordTask.id)
            .all()
        )

    def prune_finished(self, before: datetime) -> int:
        """Bulk-delete ``done``/``cancelled`` tasks completed before a cutoff.

        Dead-lettered (``failed``) tasks are kept until an admin handles them.

        Args:
            before: Tasks completed strictly earlier are deleted.

        Returns:
            Number of deleted rows (not committed — the service commits).
        """
        return (
            self.session.query(DiscordTask)
            .filter(
                DiscordTask.status.in_(("done", "cancelled")),
                DiscordTask.completed_at < before,
            )
            .delete(synchronize_session=False)
        )

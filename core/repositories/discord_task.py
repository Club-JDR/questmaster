"""DiscordTask repository: data access for the Discord outbox."""

from datetime import datetime

from sqlalchemy import and_, exists, func, or_
from sqlalchemy.orm import aliased

from core.models import DiscordTask
from core.models.discord_task import SETUP_GAME_RESOURCES_TASK
from core.repositories.base import BaseRepository, Pagination, paginate_query
from core.repositories.list_filters import DiscordTaskFilters, filter_bounds, filter_period

#: Task types whose dead letter holds back the later tasks of their game.
BLOCKING_WHEN_FAILED = (SETUP_GAME_RESOURCES_TASK,)


class DiscordTaskRepository(BaseRepository[DiscordTask]):
    """Repository for DiscordTask entities (queries only, never commits)."""

    model_class = DiscordTask

    def base_query(self):
        """Return all tasks, newest first (admin list order)."""
        return self.session.query(DiscordTask).order_by(DiscordTask.id.desc())

    def paginate_filtered(
        self, page: int = 1, per_page: int = 25, filters: DiscordTaskFilters = DiscordTaskFilters()
    ) -> Pagination:
        """Return a page of tasks, newest first, filtered.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            filters: Status, creation period and attempts (see :class:`DiscordTaskFilters`).

        Returns:
            Pagination result for the requested page.
        """
        query = self.base_query()
        if filters.status:
            query = query.filter(DiscordTask.status == filters.status)
        query = filter_period(query, DiscordTask.created_at, filters.start, filters.end)
        query = filter_bounds(query, DiscordTask.attempts, filters.attempts)
        return paginate_query(query, page, per_page)

    def claim_next_due(self, now: datetime) -> DiscordTask | None:
        """Lock and return the oldest task that may run now.

        A pending task is eligible once its ``next_attempt_at`` has passed and no
        *older* pending task of the same game is still waiting (per-game FIFO:
        e.g. an unregistration never overtakes the registration it follows while
        that one is being retried). Tasks without a game are independent.
        Dead-lettered tasks do not block their game's later tasks, except a
        publish setup (``BLOCKING_WHEN_FAILED``): access grants and channel
        embeds need the channel it creates, so they wait for an admin to retry
        or cancel it.

        Args:
            now: Current UTC time.

        Returns:
            The locked task (``FOR UPDATE SKIP LOCKED``), or None when nothing is due.
        """
        earlier = aliased(DiscordTask)
        blocked = exists().where(
            earlier.game_id == DiscordTask.game_id,
            or_(
                earlier.status == "pending",
                and_(
                    earlier.status == "failed",
                    earlier.task_type.in_(BLOCKING_WHEN_FAILED),
                ),
            ),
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

    def has_pending(self, task_type: str) -> bool:
        """Whether a task of a given type is waiting to run.

        Args:
            task_type: Task type to look for.

        Returns:
            True if a pending task of that type exists.
        """
        return self.session.query(
            exists().where(DiscordTask.task_type == task_type, DiscordTask.status == "pending")
        ).scalar()

    def last_done_at(self, task_type: str) -> datetime | None:
        """When a task of a given type last succeeded.

        Args:
            task_type: Task type to look for.

        Returns:
            The latest ``completed_at`` of a ``done`` task of that type, or None.
        """
        return (
            self.session.query(func.max(DiscordTask.completed_at))
            .filter(DiscordTask.task_type == task_type, DiscordTask.status == "done")
            .scalar()
        )

    def latest_failed(self, exclude_type: str) -> DiscordTask | None:
        """Return the most recently dead-lettered task.

        Args:
            exclude_type: Task type left out (the alert about failures itself).

        Returns:
            The ``failed`` task completed last, or None.
        """
        return (
            self.session.query(DiscordTask)
            .filter(DiscordTask.status == "failed", DiscordTask.task_type != exclude_type)
            .order_by(DiscordTask.completed_at.desc(), DiscordTask.id.desc())
            .first()
        )

    def lock(self, task_id: int) -> DiscordTask | None:
        """Lock a task row (``FOR UPDATE``) in the current transaction.

        Args:
            task_id: Task primary key.

        Returns:
            The locked task, or None if it does not exist.
        """
        return (
            self.session.query(DiscordTask)
            .filter(DiscordTask.id == task_id)
            .with_for_update()
            .one_or_none()
        )

    def latest_for_game(self, game_id: int, task_type: str) -> DiscordTask | None:
        """Return a game's most recent task of a given type.

        Args:
            game_id: Game primary key.
            task_type: Task type to look for.

        Returns:
            The newest matching task, or None.
        """
        return (
            self.session.query(DiscordTask)
            .filter(DiscordTask.game_id == game_id, DiscordTask.task_type == task_type)
            .order_by(DiscordTask.id.desc())
            .first()
        )

    def game_ids_with_unfinished_tasks(self) -> set[int]:
        """Return the ids of games that still have a pending or failed task.

        Returns:
            Set of game ids.
        """
        rows = (
            self.session.query(DiscordTask.game_id)
            .filter(
                DiscordTask.game_id.isnot(None),
                DiscordTask.status.in_(("pending", "failed")),
            )
            .distinct()
            .all()
        )
        return {row[0] for row in rows}

    def count_with_status(self, status: str) -> int:
        """Count the tasks of one status.

        Args:
            status: The status (``failed``...).

        Returns:
            The number of tasks with it.
        """
        return (
            self.session.query(func.count(DiscordTask.id))
            .filter(DiscordTask.status == status)
            .scalar()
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

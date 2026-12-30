"""Todo repository: the admins' tasks."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import String, cast, func, or_
from sqlalchemy.orm import joinedload, selectinload

from config.constants import (
    TODO_DONE,
    TODO_LOG_COMMENTED,
    TODO_SOURCE_AGE,
    TODO_SOURCE_REPORT,
    TODO_SOURCE_SYSTEM,
    TODO_UNASSIGNED,
    TODO_VIEW_MINE,
    TODO_VIEW_OPEN,
)
from core.models import Todo, TodoLog, TodoRecap, TodoReplySetting, TodoTemplate, User
from core.repositories.base import BaseRepository, Pagination, paginate_query


@dataclass(frozen=True)
class TodoFilters:
    """Which tasks to list.

    Attributes:
        view: One of ``TODO_VIEWS``.
        user_id: Whose tasks ``TODO_VIEW_MINE`` lists.
        source: Only those of that source.
        done_by_id: Only those this admin finished.
        search: Text of the title, the quote, a comment or a person's name.
    """

    view: str = TODO_VIEW_OPEN
    user_id: str | None = None
    source: str | None = None
    done_by_id: str | None = None
    search: str | None = None


class TodoRepository(BaseRepository[Todo]):
    """Data access for the admins' tasks (query-only, no commits)."""

    model_class = Todo

    def _detailed(self):
        """Tasks with all the API shows of them, in a fixed number of queries."""
        return self.session.query(Todo).options(
            joinedload(Todo.created_by),
            joinedload(Todo.assignee),
            joinedload(Todo.done_by),
            selectinload(Todo.steps),
            selectinload(Todo.logs).joinedload(TodoLog.user),
            selectinload(Todo.infractions),
            selectinload(Todo.blockers),
        )

    def get_detailed(self, todo_id: int) -> Todo | None:
        """A task, its people, subtasks and log loaded.

        Args:
            todo_id: The task.

        Returns:
            The task, or None.
        """
        return self._detailed().filter(Todo.id == todo_id).first()

    def get_locked(self, todo_id: int) -> Todo | None:
        """A task, its row locked until the commit: two admins never act at once.

        Args:
            todo_id: The task.

        Returns:
            The task as it is now, or None.
        """
        return self.session.get(Todo, todo_id, with_for_update=True, populate_existing=True)

    def list_filtered(self, filters: TodoFilters, page: int, per_page: int) -> Pagination:
        """A page of tasks.

        Open ones: those to be taken first, then by deadline, those without one last,
        the oldest first. Finished ones: the latest first.

        Args:
            filters: Which tasks.
            page: Page number (1-based).
            per_page: Items per page.

        Returns:
            Pagination of tasks, their people, subtasks and log loaded.
        """
        query = self._detailed()
        if filters.view == TODO_DONE:
            query = query.filter(Todo.done_at.is_not(None)).order_by(Todo.done_at.desc())
        else:
            query = query.filter(Todo.done_at.is_(None)).order_by(
                Todo.assignee_id.is_not(None), Todo.due_on.asc().nulls_last(), Todo.created_at
            )
        if filters.view == TODO_UNASSIGNED:
            query = query.filter(Todo.assignee_id.is_(None))
        if filters.view == TODO_VIEW_MINE:
            query = query.filter(Todo.assignee_id == filters.user_id)
        if filters.source:
            query = query.filter(Todo.source == filters.source)
        if filters.done_by_id:
            query = query.filter(Todo.done_by_id == filters.done_by_id)
        if filters.search:
            query = query.filter(self._matches(filters.search))
        return paginate_query(query, page, per_page)

    @staticmethod
    def _matches(search: str):
        """The SQL condition of a task containing a text."""
        named = User.name.icontains(search, autoescape=True)
        commented = TodoLog.detail.icontains(search, autoescape=True)
        return or_(
            Todo.title.icontains(search, autoescape=True),
            Todo.body.icontains(search, autoescape=True),
            Todo.origin_author.icontains(search, autoescape=True),
            Todo.created_by.has(named),
            Todo.assignee.has(named),
            Todo.logs.any((TodoLog.action == TODO_LOG_COMMENTED) & commented),
        )

    def with_moderation_post(self) -> list[Todo]:
        """The tasks that opened a post of the moderation forum, the latest first.

        Returns:
            The tasks, open or finished.
        """
        return (
            self.session.query(Todo)
            .filter(cast(Todo.links, String).contains('"moderation"'))
            .order_by(Todo.created_at.desc())
            .all()
        )

    def by_origin(self, message_id: str) -> Todo | None:
        """The task made from a Discord message, open or finished.

        Args:
            message_id: The message.

        Returns:
            The task, or None.
        """
        return self.session.query(Todo).filter_by(origin_message_id=message_id).first()

    def open_alert(self) -> Todo | None:
        """QuestMaster's own open task, its row locked until the commit.

        Returns:
            The task, or None.
        """
        return (
            self.session.query(Todo)
            .filter(Todo.done_at.is_(None), Todo.source == TODO_SOURCE_SYSTEM)
            .order_by(Todo.id)
            .with_for_update()
            .first()
        )

    def open_from(self, source: str) -> list[Todo]:
        """The open tasks of a source, their rows locked until the commit.

        Args:
            source: One of ``TODO_SOURCES``.

        Returns:
            The tasks, the oldest first.
        """
        return (
            self.session.query(Todo)
            .filter(Todo.done_at.is_(None), Todo.source == source)
            .order_by(Todo.id)
            .with_for_update()
            .all()
        )

    def has_age_check_since(self, since: datetime) -> bool:
        """Whether the admins have a task about the 15-17, open or made since an instant.

        Args:
            since: The instant.

        Returns:
            True if so.
        """
        recent = (Todo.created_at >= since) | Todo.done_at.is_(None)
        query = self.session.query(Todo.id).filter(Todo.source == TODO_SOURCE_AGE, recent)
        return query.first() is not None

    def finished_before(self, limit: datetime) -> list[Todo]:
        """The tasks finished before an instant, but a project's (kept with it, which its
        statistics count), their rows locked until the commit.

        Args:
            limit: The instant.

        Returns:
            The tasks.
        """
        return (
            self.session.query(Todo)
            .filter(Todo.done_at < limit, Todo.project_id.is_(None))
            .order_by(Todo.id)
            .with_for_update()
            .all()
        )

    def by_ids(self, ids: list[int]) -> list[Todo]:
        """The tasks of these ids that exist.

        Args:
            ids: Their ids.

        Returns:
            The tasks, the oldest first.
        """
        if not ids:
            return []
        return self.session.query(Todo).filter(Todo.id.in_(ids)).order_by(Todo.id).all()

    def all_open(self) -> list[Todo]:
        """Every open task, its row locked until the commit.

        Returns:
            The tasks, the oldest first.
        """
        return (
            self.session.query(Todo)
            .filter(Todo.done_at.is_(None))
            .options(selectinload(Todo.blockers))
            .order_by(Todo.id)
            .with_for_update()
            .all()
        )

    def counts(self, user_id: str) -> dict[str, int]:
        """How many tasks each list of the admin page holds.

        Args:
            user_id: The admin looking at them.

        Returns:
            A count per view of ``TODO_VIEWS``, and ``reports``: the open reports.
        """
        still_open = Todo.done_at.is_(None)
        row = self.session.query(
            func.count().filter(still_open).label(TODO_VIEW_OPEN),
            func.count().filter(still_open, Todo.assignee_id.is_(None)).label(TODO_UNASSIGNED),
            func.count().filter(still_open, Todo.assignee_id == user_id).label(TODO_VIEW_MINE),
            func.count().filter(still_open, Todo.source == TODO_SOURCE_REPORT).label("reports"),
            func.count().filter(~still_open).label(TODO_DONE),
        ).one()
        return dict(row._mapping)

    def finishers(self) -> list[tuple[User, int]]:
        """Who finished tasks, and how many.

        Returns:
            ``(user, count)``, the most first.
        """
        count = func.count(Todo.id)
        return [
            (user, total)
            for user, total in self.session.query(User, count)
            .join(Todo, Todo.done_by_id == User.id)
            .filter(Todo.done_at.is_not(None))
            .group_by(User.id)
            .order_by(count.desc(), User.id)
        ]


class TodoReplyRepository(BaseRepository[TodoReplySetting]):
    """Data access for the admins' usual replies."""

    model_class = TodoReplySetting


class TodoTemplateRepository(BaseRepository[TodoTemplate]):
    """Data access for the templates of the common requests."""

    model_class = TodoTemplate

    def get_all_ordered(self) -> list[TodoTemplate]:
        """Every template.

        Returns:
            The templates, by name.
        """
        return self.session.query(TodoTemplate).order_by(TodoTemplate.name).all()


class TodoRecapRepository(BaseRepository[TodoRecap]):
    """Data access for the monthly counts of the deleted tasks."""

    model_class = TodoRecap

    def find(self, recap: TodoRecap) -> TodoRecap | None:
        """The saved count of the same month, source and admin.

        Args:
            recap: What to look for.

        Returns:
            The row, or None.
        """
        return (
            self.session.query(TodoRecap)
            .filter(
                TodoRecap.month == recap.month,
                TodoRecap.source == recap.source,
                TodoRecap.user_id.is_not_distinct_from(recap.user_id),
            )
            .first()
        )

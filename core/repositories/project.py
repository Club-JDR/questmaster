"""Project repository: the admins' projects and their types."""

from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import and_, case, func, or_
from sqlalchemy.orm import joinedload, selectinload

from config.constants import (
    PROJECT_ACTIVE,
    PROJECT_CLOSED_STATUSES,
    PROJECT_IDEA,
    PROJECT_OPEN_STATUSES,
    PROJECT_PAUSED,
    PROJECT_REQUEST_VALIDATION,
    PROJECT_VIEW_CLOSED,
    PROJECT_VIEW_MINE,
    PROJECT_VIEW_OPEN,
    PROJECT_VIEW_TO_ANSWER,
    PROJECT_VIEW_WAITING,
)
from core.models import (
    Project,
    ProjectInterest,
    ProjectKind,
    ProjectLog,
    ProjectMilestone,
    ProjectValidation,
    ProjectValidationAnswer,
    Todo,
    User,
)
from core.repositories.base import BaseRepository, Pagination, paginate_query

#: Open projects first those under way, then the ideas, then those on hold.
_STATUS_ORDER = {PROJECT_ACTIVE: 0, PROJECT_IDEA: 1, PROJECT_PAUSED: 2}


@dataclass(frozen=True)
class ProjectFilters:
    """Which projects to list.

    Attributes:
        view: One of ``PROJECT_VIEWS``.
        user_id: Whose projects ``PROJECT_VIEW_MINE`` lists: those they lead or follow.
        kind_id: Only those of that type.
        search: Text of the title or of a person's name.
    """

    view: str = PROJECT_VIEW_OPEN
    user_id: str | None = None
    kind_id: int | None = None
    search: str | None = None


class ProjectRepository(BaseRepository[Project]):
    """Data access for the admins' projects (query-only, no commits)."""

    model_class = Project

    def _detailed(self):
        """Projects with all the API shows of them, in a fixed number of queries."""
        return self.session.query(Project).options(
            joinedload(Project.kind),
            joinedload(Project.lead),
            joinedload(Project.created_by),
            selectinload(Project.milestones).joinedload(ProjectMilestone.lead),
            selectinload(Project.validations)
            .selectinload(ProjectValidation.answers)
            .joinedload(ProjectValidationAnswer.user),
            selectinload(Project.interests).joinedload(ProjectInterest.user),
            selectinload(Project.logs).joinedload(ProjectLog.user),
            selectinload(Project.tasks).joinedload(Todo.assignee),
            selectinload(Project.tasks).joinedload(Todo.done_by),
        )

    def get_detailed(self, project_id: int) -> Project | None:
        """A project, its type, people and log loaded.

        Args:
            project_id: The project.

        Returns:
            The project, or None.
        """
        return self._detailed().filter(Project.id == project_id).first()

    def get_locked(self, project_id: int) -> Project | None:
        """A project, its row locked until the commit: two admins never act at once.

        Args:
            project_id: The project.

        Returns:
            The project as it is now, or None.
        """
        return self.session.get(Project, project_id, with_for_update=True, populate_existing=True)

    def open_with_post(self) -> list[Project]:
        """The open projects whose post is opened, for the morning's reminders.

        Returns:
            Them, their milestones and interests loaded, the oldest first.
        """
        return (
            self.session.query(Project)
            .options(
                selectinload(Project.milestones),
                selectinload(Project.validations),
                selectinload(Project.interests),
            )
            .filter(Project.status.in_(PROJECT_OPEN_STATUSES), Project.post_id.isnot(None))
            .order_by(Project.id)
            .all()
        )

    def get_validation_locked(self, validation_id: int) -> ProjectValidation | None:
        """A validation, its row locked until the commit (answers come at once).

        Args:
            validation_id: The validation.

        Returns:
            The validation, or None.
        """
        return self.session.get(ProjectValidation, validation_id, with_for_update=True)

    def validations_due(self, today: date) -> list[int]:
        """The open validations whose day has passed.

        Args:
            today: Today, in Paris.

        Returns:
            Their ids, the oldest first.
        """
        rows = (
            self.session.query(ProjectValidation.id)
            .filter(
                ProjectValidation.kind == PROJECT_REQUEST_VALIDATION,
                ProjectValidation.closed_at.is_(None),
                ProjectValidation.due_on < today,
            )
            .order_by(ProjectValidation.id)
            .all()
        )
        return [row.id for row in rows]

    def by_post(self, post_id: str) -> Project | None:
        """The project of a post of the forum.

        Args:
            post_id: The post (a thread's id).

        Returns:
            The project, or None.
        """
        return self.session.query(Project).filter_by(post_id=post_id).first()

    def list_filtered(self, filters: ProjectFilters, page: int, per_page: int) -> Pagination:
        """A page of projects.

        Open ones: under way, then ideas, then on hold; by deadline (their last milestone's
        day), those without one last, the oldest first. Closed ones: the latest ended first.

        Args:
            filters: Which projects.
            page: Page number (1-based).
            per_page: Items per page.

        Returns:
            Pagination of projects, their type, people and log loaded.
        """
        query = self._detailed()
        if filters.view == PROJECT_VIEW_CLOSED:
            query = query.filter(Project.status.in_(PROJECT_CLOSED_STATUSES)).order_by(
                Project.ended_at.desc(), Project.id.desc()
            )
        else:
            rank = case(_STATUS_ORDER, value=Project.status)
            deadline = (
                self.session.query(func.max(ProjectMilestone.due_on))
                .filter(ProjectMilestone.project_id == Project.id)
                .correlate(Project)
                .scalar_subquery()
            )
            query = query.filter(Project.status.in_(PROJECT_OPEN_STATUSES)).order_by(
                rank, deadline.asc().nulls_last(), Project.created_at
            )
        if filters.view == PROJECT_VIEW_MINE:
            query = query.filter(self._followed_by(filters.user_id))
        if filters.view == PROJECT_VIEW_TO_ANSWER:
            query = query.filter(self._awaiting(filters.user_id))
        if filters.view == PROJECT_VIEW_WAITING:
            query = query.filter(Project.status == PROJECT_PAUSED)
        if filters.kind_id:
            query = query.filter(Project.kind_id == filters.kind_id)
        if filters.search:
            query = query.filter(self._matches(filters.search))
        return paginate_query(query, page, per_page)

    @staticmethod
    def _followed_by(user_id: str | None):
        """The SQL condition of a project an admin leads or is interested in."""
        return or_(
            Project.lead_id == user_id,
            Project.interests.any(ProjectInterest.user_id == user_id),
        )

    @staticmethod
    def _awaiting(user_id: str | None):
        """The SQL condition of a project whose open validation an admin has not answered."""
        return Project.validations.any(
            and_(
                ProjectValidation.closed_at.is_(None),
                ~ProjectValidation.answers.any(ProjectValidationAnswer.user_id == user_id),
            )
        )

    def count_awaiting(self, user_id: str) -> int:
        """How many open projects wait for an admin's answer to their validation.

        Args:
            user_id: The admin.

        Returns:
            The count, for the admin dashboard's badge.
        """
        return (
            self.session.query(func.count(Project.id))
            .filter(Project.status.in_(PROJECT_OPEN_STATUSES), self._awaiting(user_id))
            .scalar()
        )

    @staticmethod
    def _matches(search: str):
        """The SQL condition of a project containing a text."""
        named = User.name.icontains(search, autoescape=True)
        return or_(
            Project.title.icontains(search, autoescape=True),
            Project.lead.has(named),
            Project.interests.any(ProjectInterest.user.has(named)),
        )

    def counts(self, user_id: str) -> dict[str, int]:
        """How many projects each list of the admin page holds.

        Args:
            user_id: The admin looking at them.

        Returns:
            A count per view of ``PROJECT_VIEWS``.
        """
        still_open = Project.status.in_(PROJECT_OPEN_STATUSES)
        row = self.session.query(
            func.count().filter(still_open).label(PROJECT_VIEW_OPEN),
            func.count().filter(still_open, self._followed_by(user_id)).label(PROJECT_VIEW_MINE),
            func.count().filter(still_open, self._awaiting(user_id)).label(PROJECT_VIEW_TO_ANSWER),
            func.count().filter(Project.status == PROJECT_PAUSED).label(PROJECT_VIEW_WAITING),
            func.count().filter(~still_open).label(PROJECT_VIEW_CLOSED),
        ).one()
        return dict(row._mapping)

    def of_period(self, start: datetime, end: datetime) -> list[Project]:
        """The projects opened or ended within a period, for the statistics.

        Args:
            start: Its first instant.
            end: The instant after its last.

        Returns:
            The projects, their milestones loaded.
        """
        return (
            self.session.query(Project)
            .filter(
                or_(
                    and_(Project.created_at >= start, Project.created_at < end),
                    and_(Project.ended_at >= start, Project.ended_at < end),
                )
            )
            .options(selectinload(Project.milestones))
            .order_by(Project.id)
            .all()
        )

    def milestones_due(self, first: date, last: date) -> list[tuple[ProjectMilestone, int]]:
        """The milestones whose day falls within some days, with their project's type.

        Args:
            first: The first day.
            last: The last day.

        Returns:
            Each milestone and its project's type id.
        """
        rows = (
            self.session.query(ProjectMilestone, Project.kind_id)
            .join(Project, Project.id == ProjectMilestone.project_id)
            .filter(ProjectMilestone.due_on.between(first, last))
            .all()
        )
        return [(milestone, kind_id) for milestone, kind_id in rows]

    def first_opened(self) -> datetime | None:
        """When the first project was opened.

        Returns:
            Its creation, or None while there is none.
        """
        return self.session.query(func.min(Project.created_at)).scalar()

    def uses_kind(self, kind_id: int) -> bool:
        """Whether a type has projects.

        Args:
            kind_id: The type.

        Returns:
            True if one project at least is of that type.
        """
        return (
            self.session.query(Project.id).filter(Project.kind_id == kind_id).first() is not None
        )

    def admins(self) -> list[User]:
        """The members QuestMaster last saw holding the admin role.

        Returns:
            Them, by name.
        """
        return (
            self.session.query(User)
            .filter(User.admin_seen.is_(True))
            .order_by(func.lower(User.name), User.id)
            .all()
        )


class ProjectKindRepository(BaseRepository[ProjectKind]):
    """Data access for the types of project."""

    model_class = ProjectKind

    def get_all_ordered(self) -> list[ProjectKind]:
        """Every type.

        Returns:
            The types, by name.
        """
        return self.session.query(ProjectKind).order_by(func.lower(ProjectKind.name)).all()

    def by_name(self, name: str) -> ProjectKind | None:
        """A type by its name, whatever its case.

        Args:
            name: The name.

        Returns:
            The type, or None.
        """
        return (
            self.session.query(ProjectKind)
            .filter(func.lower(ProjectKind.name) == name.lower())
            .first()
        )

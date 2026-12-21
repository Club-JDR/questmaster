"""The milestones of the admins' projects: the steps they set themselves, each with its day.

A milestone may have its own person in charge, whom its reminders call; without one, they call
the project's. Moving its day lets it be recalled again. Only an open project's milestones
change; every change is in the project's log. The reminders themselves are
``project_reminder``'s.
"""

from dataclasses import dataclass
from datetime import date

from config.constants import (
    PROJECT_LOG_MILESTONE_ADDED,
    PROJECT_LOG_MILESTONE_CHANGED,
    PROJECT_LOG_MILESTONE_DONE,
    PROJECT_LOG_MILESTONE_REMOVED,
    PROJECT_LOG_MILESTONE_UNDONE,
    PROJECT_MILESTONE_TITLE_MAX_LENGTH,
    PROJECT_MILESTONES_MAX,
)
from core.exceptions import NotFoundError, ProjectStateError, ValidationError
from core.models import Project, ProjectMilestone
from core.services.project import ProjectService, log_change, required_text
from core.utils.timezone import now_utc


@dataclass(frozen=True)
class MilestoneDraft:
    """A milestone as an admin writes it.

    Attributes:
        title: What is to be done.
        due_on: Its day.
        lead_id: The admin in charge of it, if not the project's.
    """

    title: str | None
    due_on: date | None
    lead_id: str | None = None


def _day(value: date | None) -> date:
    """A milestone's day, which it must have."""
    if value is None:
        raise ValidationError("A milestone needs a day.", field="due_on")
    return value


class ProjectMilestoneService(ProjectService):
    """Add, change, check and remove the milestones of an open project."""

    def add_milestone(self, project_id: int, actor_id: str, draft: MilestoneDraft) -> Project:
        """Add a milestone to an open project.

        Args:
            project_id: The project.
            actor_id: The admin.
            draft: The milestone as written.

        Returns:
            The project.

        Raises:
            NotFoundError: If the project does not exist.
            ProjectStateError: ``PROJECT_CLOSED``, or ``PROJECT_TOO_MANY_MILESTONES``
                (``details.limit``).
            ValidationError: A missing or too long title, no day, or a person in charge who
                is no admin (``details.field``).
        """
        project = self._open(project_id)
        if len(project.milestones) >= PROJECT_MILESTONES_MAX:
            raise ProjectStateError(
                "Too many milestones.",
                code="PROJECT_TOO_MANY_MILESTONES",
                details={"limit": PROJECT_MILESTONES_MAX},
            )
        title = required_text(draft.title, "title", PROJECT_MILESTONE_TITLE_MAX_LENGTH)
        milestone = ProjectMilestone(
            title=title, due_on=_day(draft.due_on), lead_id=self._lead(draft.lead_id)
        )
        project.milestones.append(milestone)
        log_change(project, actor_id, PROJECT_LOG_MILESTONE_ADDED, title)
        return self._save(project, sync=False)

    def update_milestone(
        self, project_id: int, milestone_id: int, actor_id: str, changes: dict
    ) -> Project:
        """Change a milestone of an open project, or check it.

        Args:
            project_id: The project.
            milestone_id: The milestone.
            actor_id: The admin.
            changes: Any of ``title``, ``due_on``, ``lead_id`` (None: the project's) and
                ``done``.

        Returns:
            The project.

        Raises:
            NotFoundError: If the project or the milestone does not exist.
            ProjectStateError: ``PROJECT_CLOSED``.
            ValidationError: A missing or too long title, no day, or a person in charge who
                is no admin (``details.field``).
        """
        project = self._open(project_id)
        milestone = self._milestone(project, milestone_id)
        changed = False
        if "title" in changes:
            title = required_text(changes["title"], "title", PROJECT_MILESTONE_TITLE_MAX_LENGTH)
            changed, milestone.title = changed or title != milestone.title, title
        if "due_on" in changes and _day(changes["due_on"]) != milestone.due_on:
            milestone.due_on, changed = changes["due_on"], True
            # A new day: it is recalled again before it, and once more if it passes.
            milestone.soon_reminded = milestone.late_reminded = False
        if "lead_id" in changes:
            lead_id = self._lead(changes["lead_id"])
            changed, milestone.lead_id = changed or lead_id != milestone.lead_id, lead_id
        if changed:
            log_change(project, actor_id, PROJECT_LOG_MILESTONE_CHANGED, milestone.title)
        if "done" in changes:
            self._check(project, milestone, actor_id, bool(changes["done"]))
        return self._save(project, sync=False)

    def remove_milestone(self, project_id: int, milestone_id: int, actor_id: str) -> Project:
        """Remove a milestone of an open project.

        Args:
            project_id: The project.
            milestone_id: The milestone.
            actor_id: The admin.

        Returns:
            The project.

        Raises:
            NotFoundError: If the project or the milestone does not exist.
            ProjectStateError: ``PROJECT_CLOSED``.
        """
        project = self._open(project_id)
        milestone = self._milestone(project, milestone_id)
        project.milestones.remove(milestone)
        log_change(project, actor_id, PROJECT_LOG_MILESTONE_REMOVED, milestone.title)
        return self._save(project, sync=False)

    @staticmethod
    def _check(project: Project, milestone: ProjectMilestone, actor_id: str, done: bool) -> None:
        """Check a milestone, or uncheck it."""
        if done == (milestone.done_at is not None):
            return
        milestone.done_at, milestone.done_by_id = (now_utc(), actor_id) if done else (None, None)
        action = PROJECT_LOG_MILESTONE_DONE if done else PROJECT_LOG_MILESTONE_UNDONE
        log_change(project, actor_id, action, milestone.title)

    @staticmethod
    def _milestone(project: Project, milestone_id: int) -> ProjectMilestone:
        """A milestone of the project."""
        found = next((each for each in project.milestones if each.id == milestone_id), None)
        if found is None:
            raise NotFoundError(
                "Milestone not found", resource_type="ProjectMilestone", resource_id=milestone_id
            )
        return found

"""The validations of the admins' projects: a recap each admin answers.

An admin asks for one with a recap and a day; the bot posts it in the project's post with
three buttons (D'accord, Pas d'accord, Sans avis), calling the admins. Each admin answers there
or in QuestMaster, where a comment can be added; an answer changes while the validation is
open. Nothing is computed: the project's lead (any admin when it has none) closes it by writing
its conclusion, which the bot writes in the post. The day is a marker, never a close. One is
open at a time per project; it is recalled the day before its day to those who have not
answered (``project_reminder``).
"""

from dataclasses import dataclass
from datetime import date

from config.constants import (
    PROJECT_ANSWERS,
    PROJECT_COMMENT_MAX_LENGTH,
    PROJECT_CONCLUSION_MAX_LENGTH,
    PROJECT_LOG_VALIDATION_ANSWERED,
    PROJECT_LOG_VALIDATION_ASKED,
    PROJECT_LOG_VALIDATION_CLOSED,
    PROJECT_RECAP_MAX_LENGTH,
)
from core.exceptions import NotFoundError, ProjectStateError, UnauthorizedError, ValidationError
from core.extensions import db
from core.models import Project, ProjectValidation, ProjectValidationAnswer
from core.services.project import ProjectService, log_change, optional_text, required_text
from core.services.project_discord import (
    ANNOUNCE_PROJECT_STATUS_TASK,
    SYNC_PROJECT_VALIDATION_TASK,
)
from core.utils.project_message import is_closed
from core.utils.timezone import now_utc, to_local


@dataclass(frozen=True)
class ValidationAnswer:
    """An admin's answer.

    Attributes:
        choice: One of ``PROJECT_ANSWERS``.
        comment: What they add (None: none).
        keep_comment: Keep the comment they wrote before (a Discord button sends none).
    """

    choice: str | None
    comment: str | None = None
    keep_comment: bool = False


def open_validation(project: Project) -> ProjectValidation | None:
    """A project's validation still open, if any.

    Args:
        project: The project, its validations loaded.

    Returns:
        It, or None.
    """
    return next((v for v in project.validations if v.closed_at is None), None)


class ProjectValidationService(ProjectService):
    """Ask for, answer and close the validations of the admins' projects."""

    def ask(
        self, project_id: int, actor_id: str, recap: str | None, due_on: date | None
    ) -> Project:
        """Ask the admins to answer a recap of an open project, by a day.

        Args:
            project_id: The project.
            actor_id: The admin asking.
            recap: What is to be agreed.
            due_on: The day answers are expected by (today at the soonest).

        Returns:
            The project.

        Raises:
            NotFoundError: If the project does not exist.
            ProjectStateError: ``PROJECT_CLOSED``, ``PROJECT_VALIDATION_OPEN`` (``details.id``).
            ValidationError: A missing or too long recap, no day or a past one.
        """
        project = self._open(project_id)
        current = open_validation(project)
        if current is not None:
            raise ProjectStateError(
                "A validation is open.",
                code="PROJECT_VALIDATION_OPEN",
                details={"id": current.id},
            )
        if due_on is None or due_on < to_local(now_utc()).date():
            raise ValidationError("A validation needs a day to come.", field="due_on")
        validation = ProjectValidation(
            recap=required_text(recap, "recap", PROJECT_RECAP_MAX_LENGTH),
            due_on=due_on,
            asked_by_id=actor_id,
        )
        project.validations.append(validation)
        log_change(project, actor_id, PROJECT_LOG_VALIDATION_ASKED, due_on.isoformat())
        self.repo.add(project)  # flushed: the task names it
        self.outbox.enqueue(SYNC_PROJECT_VALIDATION_TASK, {"validation_id": validation.id})
        return self._save(project, sync=False)

    def answer(
        self, validation_id: int, actor_id: str, given: ValidationAnswer
    ) -> ProjectValidation:
        """Answer an open validation, or change one's answer.

        Args:
            validation_id: The validation.
            actor_id: The admin.
            given: The answer.

        Returns:
            The validation, its answers as they now are.

        Raises:
            NotFoundError: If it does not exist.
            ProjectStateError: ``PROJECT_VALIDATION_CLOSED``, ``PROJECT_CLOSED``.
            ValidationError: An unknown choice, or a comment too long.
        """
        if given.choice not in PROJECT_ANSWERS:
            raise ValidationError("Unknown answer.", field="choice")
        validation = self._validation(validation_id)
        if validation.closed_at is not None:
            raise ProjectStateError("This validation is closed.", code="PROJECT_VALIDATION_CLOSED")
        if is_closed(validation.project):
            raise ProjectStateError("This project has ended.", code="PROJECT_CLOSED")
        mine = next((a for a in validation.answers if a.user_id == actor_id), None)
        if mine is None:
            mine = ProjectValidationAnswer(user_id=actor_id)
            validation.answers.append(mine)
        mine.choice, mine.answered_at = given.choice, now_utc()
        if not given.keep_comment:
            mine.comment = optional_text(given.comment, "comment", PROJECT_COMMENT_MAX_LENGTH)
        log_change(validation.project, actor_id, PROJECT_LOG_VALIDATION_ANSWERED, given.choice)
        self.outbox.enqueue(SYNC_PROJECT_VALIDATION_TASK, {"validation_id": validation.id})
        db.session.commit()
        return validation

    def close(self, validation_id: int, actor_id: str, conclusion: str | None) -> Project:
        """Close a validation with its conclusion, written in the project's post.

        Args:
            validation_id: The validation.
            actor_id: The admin: the project's lead, or any admin when it has none.
            conclusion: What is concluded.

        Returns:
            The project.

        Raises:
            NotFoundError: If it does not exist.
            UnauthorizedError: ``PROJECT_NOT_LEAD``.
            ProjectStateError: ``PROJECT_VALIDATION_CLOSED``.
            ValidationError: A missing or too long conclusion.
        """
        validation = self._validation(validation_id)
        project = validation.project
        if project.lead_id and project.lead_id != actor_id:
            raise UnauthorizedError(
                "Only the project's lead closes its validation.", code="PROJECT_NOT_LEAD"
            )
        if validation.closed_at is not None:
            raise ProjectStateError("This validation is closed.", code="PROJECT_VALIDATION_CLOSED")
        conclusion = required_text(conclusion, "conclusion", PROJECT_CONCLUSION_MAX_LENGTH)
        validation.closed_at, validation.closed_by_id = now_utc(), actor_id
        validation.conclusion = conclusion
        log_change(project, actor_id, PROJECT_LOG_VALIDATION_CLOSED, conclusion)
        self.repo.add(project)
        self.outbox.enqueue(SYNC_PROJECT_VALIDATION_TASK, {"validation_id": validation.id})
        self.outbox.enqueue(
            ANNOUNCE_PROJECT_STATUS_TASK, {"project_id": project.id, "log_id": project.logs[-1].id}
        )
        return self._save(project, sync=False)

    def _validation(self, validation_id: int) -> ProjectValidation:
        """A validation, locked until the commit."""
        validation = self.repo.get_validation_locked(validation_id)
        if validation is None:
            raise NotFoundError(
                "Validation not found",
                resource_type="ProjectValidation",
                resource_id=validation_id,
            )
        return validation

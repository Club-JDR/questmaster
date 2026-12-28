"""The requests for the admins' opinion on their projects: a recap, a consultation or a validation.

A piece of news that takes no answer is no request: « Informer » shares it
(``ProjectProgressService.inform``). A request is posted with four
buttons (D'accord, Suggestion, Objection, Sans avis), calling the admins; each admin answers there
or in QuestMaster, where a comment can be added, and changes their answer while it is open. An
objection means « let's talk about it in the post »: it needs its reason, which the bot posts
there. The project's lead (any admin when it has none) closes a consultation by writing its
conclusion, which the bot writes in the post.

A validation is counted with the admins' decisions' rules (``count_outcome``), the majority, the
minimum and the early close of Paramètres › Votes des admins frozen when it is asked: D'accord and Suggestion
are for, Objection against, Sans avis not counted. It closes itself once its day has passed
(``close_due``, a job), or as soon as every admin QuestMaster saw has answered if so asked; its
lead may also close it before. Its conclusion is optional, and may be written once it closed.
One request is open at a time per project; it is recalled the day before its day to those who
have not answered (``project_reminder``).
"""

from dataclasses import dataclass
from datetime import date

from config.constants import (
    DECISION_ADOPTED,
    DECISION_MIN_VOTES,
    DECISION_TWO_THIRDS,
    PROJECT_AGAINST,
    PROJECT_ANSWERS,
    PROJECT_COMMENT_MAX_LENGTH,
    PROJECT_CONCLUSION_MAX_LENGTH,
    PROJECT_FOR,
    PROJECT_LOG_VALIDATION_ANSWERED,
    PROJECT_LOG_VALIDATION_ASKED,
    PROJECT_LOG_VALIDATION_CLOSED,
    PROJECT_LOG_VALIDATION_CONCLUDED,
    PROJECT_LOG_VALIDATION_COUNTED,
    PROJECT_OBJECTION,
    PROJECT_RECAP_MAX_LENGTH,
    PROJECT_REQUEST_KINDS,
    PROJECT_REQUEST_VALIDATION,
)
from core.exceptions import NotFoundError, ProjectStateError, UnauthorizedError, ValidationError
from core.extensions import db
from core.models import Project, ProjectValidation, ProjectValidationAnswer
from core.services.decision import count_outcome
from core.services.project import (
    ProjectService,
    log_change,
    open_validation,
    optional_text,
    required_text,
)
from core.services.project_discord import (
    ANNOUNCE_PROJECT_OBJECTION_TASK,
    ANNOUNCE_PROJECT_OUTCOME_TASK,
    ANNOUNCE_PROJECT_STATUS_TASK,
    SYNC_PROJECT_VALIDATION_TASK,
)
from core.services.setting import SettingsService
from core.utils.project_message import is_closed
from core.utils.timezone import now_utc, to_local


@dataclass(frozen=True)
class RequestDraft:
    """What a request asks.

    Attributes:
        kind: One of ``PROJECT_REQUEST_KINDS``.
        recap: What is to be agreed.
        due_on: The day answers are expected by.
    """

    kind: str | None
    recap: str | None
    due_on: date | None = None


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


def _check_closer(project: Project, actor_id: str) -> None:
    """Refuse anyone but a project's lead (when it has one), and an ended project: its
    requests closed with it, and its archived post takes no more."""
    if is_closed(project):
        raise ProjectStateError("This project has ended.", code="PROJECT_CLOSED")
    if project.lead_id and project.lead_id != actor_id:
        raise UnauthorizedError(
            "Only the project's lead closes its requests.", code="PROJECT_NOT_LEAD"
        )


def validated_frame(project: Project) -> ProjectValidation | None:
    """A project's « Cadre validé »: its latest validation counted as adopted.

    Args:
        project: The project, its validations loaded.

    Returns:
        That validation, or None.
    """
    adopted = [v for v in project.validations if v.outcome == DECISION_ADOPTED]
    return adopted[-1] if adopted else None


class ProjectValidationService(ProjectService):
    """Ask for, answer and close the validations of the admins' projects."""

    def ask(self, project_id: int, actor_id: str, draft: RequestDraft) -> Project:
        """Ask the admins' opinion on an open project.

        Args:
            project_id: The project.
            actor_id: The admin asking.
            draft: What is asked.

        Returns:
            The project.

        Raises:
            NotFoundError: If the project does not exist.
            ProjectStateError: ``PROJECT_CLOSED``, ``PROJECT_VALIDATION_OPEN`` (``details.id``).
            ValidationError: An unknown kind, a missing or too long recap, no day or a past one.
        """
        if draft.kind not in PROJECT_REQUEST_KINDS:
            raise ValidationError("Unknown kind of request.", field="kind")
        project = self._open(project_id)
        current = open_validation(project)
        if current is not None:
            raise ProjectStateError(
                "A request is open.", code="PROJECT_VALIDATION_OPEN", details={"id": current.id}
            )
        due_on = draft.due_on
        if due_on is None or due_on < to_local(now_utc()).date():
            raise ValidationError("A request needs a day to come.", field="due_on")
        validation = ProjectValidation(
            kind=draft.kind,
            recap=required_text(draft.recap, "recap", PROJECT_RECAP_MAX_LENGTH),
            due_on=due_on,
            asked_by_id=actor_id,
        )
        if draft.kind == PROJECT_REQUEST_VALIDATION:
            settings = SettingsService()
            validation.majority = settings.get_decision_majority()
            validation.min_votes = settings.get_decision_min_votes()
            validation.closes_early = settings.is_decision_closed_early()
        project.validations.append(validation)
        detail = f"{draft.kind} {due_on.isoformat()}"
        log_change(project, actor_id, PROJECT_LOG_VALIDATION_ASKED, detail)
        self.repo.add(project)  # flushed: the task names it
        self.outbox.enqueue(SYNC_PROJECT_VALIDATION_TASK, {"validation_id": validation.id})
        return self._save(project, sync=False)

    def answer(
        self, validation_id: int, actor_id: str, given: ValidationAnswer
    ) -> ProjectValidation:
        """Answer an open request, or change one's answer; an objection's reason is posted.

        Args:
            validation_id: The request.
            actor_id: The admin.
            given: The answer.

        Returns:
            The request, its answers as they now are.

        Raises:
            NotFoundError: If it does not exist.
            ProjectStateError: ``PROJECT_VALIDATION_CLOSED``, ``PROJECT_CLOSED``.
            ValidationError: An unknown choice, a comment too long, or ``PROJECT_OBJECTION_REASON``
                (an objection without its reason).
        """
        if given.choice not in PROJECT_ANSWERS:
            raise ValidationError("Unknown answer.", field="choice")
        validation = self._validation(validation_id)
        if validation.closed_at is not None:
            raise ProjectStateError("This request is closed.", code="PROJECT_VALIDATION_CLOSED")
        if is_closed(validation.project):
            raise ProjectStateError("This project has ended.", code="PROJECT_CLOSED")
        mine = next((a for a in validation.answers if a.user_id == actor_id), None)
        before = (mine.choice, mine.comment) if mine else (None, None)
        comment = before[1] if given.keep_comment else given.comment
        comment = optional_text(comment, "comment", PROJECT_COMMENT_MAX_LENGTH)
        if given.choice == PROJECT_OBJECTION and not comment:
            raise ValidationError(
                "An objection needs its reason.", field="comment", code="PROJECT_OBJECTION_REASON"
            )
        if mine is None:
            mine = ProjectValidationAnswer(user_id=actor_id)
            validation.answers.append(mine)
        mine.choice, mine.comment, mine.answered_at = given.choice, comment, now_utc()
        log_change(validation.project, actor_id, PROJECT_LOG_VALIDATION_ANSWERED, given.choice)
        self.outbox.enqueue(SYNC_PROJECT_VALIDATION_TASK, {"validation_id": validation.id})
        if mine.choice == PROJECT_OBJECTION and before != (mine.choice, mine.comment):
            self.outbox.enqueue(
                ANNOUNCE_PROJECT_OBJECTION_TASK,
                {"validation_id": validation.id, "user_id": actor_id},
            )
        if self._everyone_answered(validation):
            self._count(validation, None, None)
        db.session.commit()
        return validation

    def close(self, validation_id: int, actor_id: str, conclusion: str | None) -> Project:
        """Close a request: a consultation with its conclusion, a validation counted now, its
        conclusion optional; the bot writes it in the project's post.

        Args:
            validation_id: The request.
            actor_id: The admin: the project's lead, or any admin when it has none.
            conclusion: What is concluded.

        Returns:
            The project.

        Raises:
            NotFoundError: If it does not exist.
            UnauthorizedError: ``PROJECT_NOT_LEAD``.
            ProjectStateError: ``PROJECT_VALIDATION_CLOSED``, ``PROJECT_CLOSED`` (the project
                ended).
            ValidationError: A conclusion too long, or missing for a consultation.
        """
        validation = self._validation(validation_id)
        project = validation.project
        _check_closer(project, actor_id)
        if validation.closed_at is not None:
            raise ProjectStateError("This request is closed.", code="PROJECT_VALIDATION_CLOSED")
        if validation.kind == PROJECT_REQUEST_VALIDATION:
            text = optional_text(conclusion, "conclusion", PROJECT_CONCLUSION_MAX_LENGTH)
            self._count(validation, actor_id, text)
            return self._save(project, sync=False)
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

    def conclude(self, validation_id: int, actor_id: str, conclusion: str | None) -> Project:
        """Write the conclusion of a validation closed without one; the bot posts it.

        Args:
            validation_id: The validation.
            actor_id: The admin: the project's lead, or any admin when it has none.
            conclusion: What is concluded.

        Returns:
            The project.

        Raises:
            NotFoundError: If it does not exist.
            UnauthorizedError: ``PROJECT_NOT_LEAD``.
            ProjectStateError: ``PROJECT_NOT_CONCLUDABLE``: not a closed validation, or one
                already concluded; ``PROJECT_CLOSED``: the project ended.
            ValidationError: A missing or too long conclusion.
        """
        validation = self._validation(validation_id)
        project = validation.project
        _check_closer(project, actor_id)
        if validation.outcome is None or validation.conclusion:
            raise ProjectStateError(
                "Only a closed validation without a conclusion takes one.",
                code="PROJECT_NOT_CONCLUDABLE",
            )
        validation.conclusion = required_text(
            conclusion, "conclusion", PROJECT_CONCLUSION_MAX_LENGTH
        )
        log_change(project, actor_id, PROJECT_LOG_VALIDATION_CONCLUDED, validation.conclusion)
        self.repo.add(project)
        self.outbox.enqueue(SYNC_PROJECT_VALIDATION_TASK, {"validation_id": validation.id})
        self.outbox.enqueue(
            ANNOUNCE_PROJECT_STATUS_TASK, {"project_id": project.id, "log_id": project.logs[-1].id}
        )
        return self._save(project, sync=False)

    def close_due(self) -> int:
        """Close the validations whose day has passed, counted.

        Returns:
            How many.
        """
        closed = 0
        for validation_id in self.repo.validations_due(to_local(now_utc()).date()):
            validation = self._validation(validation_id)
            if validation.closed_at is None:
                self._count(validation, None, None)
                closed += 1
            db.session.commit()
        return closed

    def _everyone_answered(self, validation: ProjectValidation) -> bool:
        """Whether an open validation asked to close early has every admin's answer."""
        if validation.kind != PROJECT_REQUEST_VALIDATION or not validation.closes_early:
            return False
        admins = {admin.id for admin in self.repo.admins()}
        answered = {answer.user_id for answer in validation.answers}
        return bool(admins) and admins <= answered

    def _count(
        self, validation: ProjectValidation, actor_id: str | None, conclusion: str | None
    ) -> None:
        """Close a validation on its answers, its outcome to be posted."""
        choices = [answer.choice for answer in validation.answers]
        pour = sum(choice in PROJECT_FOR for choice in choices)
        against = sum(choice in PROJECT_AGAINST for choice in choices)
        majority = validation.majority or DECISION_TWO_THIRDS
        min_votes = validation.min_votes or DECISION_MIN_VOTES
        validation.outcome = count_outcome(pour, against, majority, min_votes)
        validation.closed_at, validation.closed_by_id = now_utc(), actor_id
        validation.conclusion = conclusion
        log_change(
            validation.project, actor_id, PROJECT_LOG_VALIDATION_COUNTED, validation.outcome
        )
        if conclusion:
            log_change(validation.project, actor_id, PROJECT_LOG_VALIDATION_CONCLUDED, conclusion)
        self.outbox.enqueue(SYNC_PROJECT_VALIDATION_TASK, {"validation_id": validation.id})
        self.outbox.enqueue(ANNOUNCE_PROJECT_OUTCOME_TASK, {"validation_id": validation.id})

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

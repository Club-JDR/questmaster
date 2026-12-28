"""The admins' projects: one per post of their projects' forum, followed in QuestMaster.

The admins discuss a project in its post; QuestMaster keeps what it is (its type, who is in
charge, who is interested, its deadline) and where it stands. Its steps are tasks of the
admins' todo, made from its card, dated or not: recalled in the admins' channel as any task,
and counted by the statistics when dated. Its deadline is recalled in its post
(``project_reminder``). A project is made here or with
``/projet``: the bot opens its post, or an admin brings in a post already opened (the forum's
posts from before QuestMaster are imported so, by hand).

The bot keeps the post's title and its tags, the project's type and status, through the
outbox (``project_discord``). Finishing or abandoning a project writes one line in its post,
who and the summary or the reason, and archives it; reopening it brings it back. Every change
is logged (who, what, when). Finishing it may finish its tasks still open, as the admin says.

The types are the admins' own: each one is a tag of the forum, made, renamed or removed with
it. A type with projects cannot be deleted.

Who may act is the callers' check (the admin role, on the API and on Discord). Who is in
charge is one of the admins QuestMaster saw last (``User.admin_seen``).
"""

import logging
from dataclasses import dataclass
from datetime import date

from sqlalchemy.exc import IntegrityError

from config.constants import (
    PROJECT_ACTIVE,
    PROJECT_DONE,
    PROJECT_DROPPED,
    PROJECT_IDEA,
    PROJECT_IDLE_DAYS_MAX,
    PROJECT_KIND_MAX_LENGTH,
    PROJECT_LOG_CREATED,
    PROJECT_LOG_DROPPED,
    PROJECT_LOG_DUE_REMOVED,
    PROJECT_LOG_DUE_SET,
    PROJECT_LOG_EDITED,
    PROJECT_LOG_FINISHED,
    PROJECT_LOG_IDLE_SET,
    PROJECT_LOG_IMPORTED,
    PROJECT_LOG_INTERESTED,
    PROJECT_LOG_KIND_SET,
    PROJECT_LOG_LEAD_REMOVED,
    PROJECT_LOG_LEAD_SET,
    PROJECT_LOG_REOPENED,
    PROJECT_LOG_STATUS_SET,
    PROJECT_LOG_TASK_ADDED,
    PROJECT_LOG_TASK_DONE,
    PROJECT_LOG_UNINTERESTED,
    PROJECT_MAX_KINDS,
    PROJECT_NOTE_MAX_LENGTH,
    PROJECT_OPENING_MAX_LENGTH,
    PROJECT_PAUSED,
    PROJECT_TITLE_MAX_LENGTH,
)
from core.exceptions import NotFoundError, ProjectStateError, ValidationError
from core.extensions import db
from core.models import (
    Project,
    ProjectInterest,
    ProjectKind,
    ProjectLog,
    ProjectValidation,
    Todo,
    User,
)
from core.repositories.base import Pagination
from core.repositories.project import ProjectFilters, ProjectKindRepository, ProjectRepository
from core.services.discord_outbox import DiscordOutboxService
from core.services.project_discord import (
    ANNOUNCE_PROJECT_STATUS_TASK,
    PROJECTS_FORUM_KEY,
    REMOVE_PROJECT_TAG_TASK,
    SYNC_PROJECT_KIND_TASK,
    SYNC_PROJECT_POST_TASK,
    SYNC_PROJECT_VALIDATION_TASK,
)
from core.services.setting import SettingsService
from core.utils.project_message import is_closed, post_id_from
from core.utils.timezone import now_utc

logger = logging.getLogger(__name__)


def open_validation(project: Project) -> ProjectValidation | None:
    """A project's request still open, if any.

    Args:
        project: The project, its validations loaded.

    Returns:
        That request, or None.
    """
    return next((v for v in project.validations if v.closed_at is None), None)


#: What ``update`` may change, and that the post then shows.
_SHOWN_ON_POST = ("title", "kind_id", "status")


@dataclass(frozen=True)
class ProjectDraft:
    """A project as an admin starts it.

    Attributes:
        title: What it is.
        kind_id: Its type.
        due_on: Its deadline, if any.
        opening: The first message of the post the bot opens (ignored with ``post``).
        idle_days: After how many days without a message in its post it is idle.
        lead_id: The admin in charge, if any.
        post: The post it is discussed in already, its id or link (None: the bot opens one).
    """

    title: str | None
    kind_id: int | None
    due_on: date | None = None
    opening: str | None = None
    idle_days: int | None = None
    lead_id: str | None = None
    post: str | None = None


def optional_text(value: str | None, field: str, limit: int) -> str | None:
    """A text trimmed, None when empty; refused when too long.

    Args:
        value: What was written.
        field: Its field, named in a refusal.
        limit: Its longest length.

    Returns:
        The text, or None.

    Raises:
        ValidationError: If it is too long (``details.limit``).
    """
    cleaned = (value or "").strip()
    if len(cleaned) > limit:
        raise ValidationError(f"The {field} is too long.", field=field, details={"limit": limit})
    return cleaned or None


def required_text(value: str | None, field: str, limit: int) -> str:
    """A text trimmed; refused when empty or too long.

    Args:
        value: What was written.
        field: Its field, named in a refusal.
        limit: Its longest length.

    Returns:
        The text.

    Raises:
        ValidationError: If it is empty or too long.
    """
    cleaned = optional_text(value, field, limit)
    if cleaned is None:
        raise ValidationError(f"The {field} is required.", field=field)
    return cleaned


def _idle_days(value: int | None) -> int | None:
    """An idle period in days, None when not given; refused out of 1 to a year."""
    if value is not None and not 1 <= value <= PROJECT_IDLE_DAYS_MAX:
        raise ValidationError(
            "The idle period is out of range.",
            field="idle_days",
            details={"limit": PROJECT_IDLE_DAYS_MAX},
        )
    return value


def post_url(project: Project) -> str | None:
    """The address of a project's post on Discord.

    Args:
        project: The project.

    Returns:
        The link, None while the post is not opened (or the server not set).
    """
    guild_id = SettingsService().get("DISCORD_GUILD_ID")
    if not (project.post_id and guild_id):
        return None
    return f"https://discord.com/channels/{guild_id}/{project.post_id}"


def _last_task(project: Project) -> Todo | None:
    """The open task of a project due the latest, if one has a day."""
    dated = [todo for todo in project.tasks if todo.done_at is None and todo.due_on]
    return max(dated, key=lambda todo: todo.due_on, default=None)


def log_change(
    project: Project, actor_id: str | None, action: str, detail: str | None = None
) -> None:
    """Add a line to a project's log.

    Args:
        project: The project.
        actor_id: Who acted (None: QuestMaster).
        action: What was done (one of ``PROJECT_ACTIONS``).
        detail: What it was about.
    """
    project.logs.append(ProjectLog(user_id=actor_id, action=action, detail=detail))


class ProjectService:
    """Start, change, end and list the admins' projects, and edit their types."""

    def __init__(self, repository=None, outbox=None):
        self.repo = repository or ProjectRepository()
        self.kinds = ProjectKindRepository()
        self.outbox = outbox or DiscordOutboxService()

    # -- Reads ----------------------------------------------------------------

    def get(self, project_id: int) -> Project:
        """A project with its type, people and log.

        Args:
            project_id: The project.

        Returns:
            The project.

        Raises:
            NotFoundError: If it does not exist.
        """
        return self._found(self.repo.get_detailed(project_id), project_id)

    def list_paginated(self, filters: ProjectFilters, page: int, per_page: int) -> Pagination:
        """A page of projects.

        Args:
            filters: Which projects.
            page: Page number (1-based).
            per_page: Items per page.

        Returns:
            Pagination of projects.
        """
        return self.repo.list_filtered(filters, page, per_page)

    def counts(self, user_id: str) -> dict[str, int]:
        """How many projects each list holds.

        Args:
            user_id: The admin looking at them.

        Returns:
            A count per view of ``PROJECT_VIEWS``.
        """
        return self.repo.counts(user_id)

    def by_post(self, post_id: str) -> Project | None:
        """The project of a post of the forum.

        Args:
            post_id: The post.

        Returns:
            The project, or None.
        """
        return self.repo.by_post(post_id)

    def admins(self) -> list[User]:
        """Who may be in charge of a project: the admins QuestMaster saw last.

        Returns:
            Them, by name.
        """
        return self.repo.admins()

    def list_kinds(self) -> list[ProjectKind]:
        """The types of project.

        Returns:
            Them, by name.
        """
        return self.kinds.get_all_ordered()

    @staticmethod
    def forum_id() -> str | None:
        """The projects' forum, if one is set.

        Returns:
            Its Discord id, or None.
        """
        return SettingsService().get(PROJECTS_FORUM_KEY)

    # -- Projects -------------------------------------------------------------

    def create(self, draft: ProjectDraft, actor_id: str) -> Project:
        """Start a project: the bot opens its post, or takes the one given.

        Args:
            draft: The project as written.
            actor_id: The admin starting it.

        Returns:
            The project, an idea.

        Raises:
            ValidationError: A missing title or type, a text too long, an idle period out of
                range, a lead who is no admin (``details.field``), or ``PROJECT_BAD_POST``.
            ProjectStateError: ``PROJECT_NO_FORUM``, or ``PROJECT_POST_KNOWN`` (``details.id``).
        """
        if not self.forum_id():
            raise ProjectStateError("No projects' forum is set.", code="PROJECT_NO_FORUM")
        post_id = self._new_post(draft.post)
        project = Project(
            title=required_text(draft.title, "title", PROJECT_TITLE_MAX_LENGTH),
            kind=self._kind(draft.kind_id),
            idle_days=_idle_days(draft.idle_days),
            opening=None
            if post_id
            else optional_text(draft.opening, "opening", PROJECT_OPENING_MAX_LENGTH),
            lead_id=self._lead(draft.lead_id),
            created_by_id=actor_id,
            post_id=post_id,
            due_on=draft.due_on,
        )
        log_change(project, actor_id, PROJECT_LOG_IMPORTED if post_id else PROJECT_LOG_CREATED)
        try:
            self.repo.add(project)
        except IntegrityError:  # two admins bring in the same post, or an account just deleted
            db.session.rollback()
            self._new_post(draft.post)
            raise
        return self._save(project)

    def update(self, project_id: int, actor_id: str, changes: dict) -> Project:
        """Change an open project: title, type, idle period, lead, deadline or status.

        A new deadline is recalled again. Putting it on hold and resuming it, with their words,
        are ``ProjectProgressService``'s.

        Args:
            project_id: The project.
            actor_id: The admin.
            changes: Any of ``title``, ``kind_id``, ``lead_id`` (None removes it),
                ``idle_days``, ``due_on`` (None removes it), ``status`` (an idea or under way:
                ending is ``finish``/``drop``).

        Returns:
            The project.

        Raises:
            NotFoundError: If it, or the type, does not exist.
            ProjectStateError: ``PROJECT_CLOSED``, ``PROJECT_ON_HOLD`` (its status changed
                while it is on hold), or ``PROJECT_DEADLINE_BEFORE_TASK`` (an open task is due
                after the new deadline: ``details.due_on`` and ``details.title``).
            ValidationError: A missing or too long title, an idle period out of range, a lead
                who is no admin, or a status neither an idea nor under way (``details.field``).
        """
        project = self._open(project_id)
        for field, apply in (
            ("title", self._set_title),
            ("kind_id", self._set_kind),
            ("idle_days", self._set_idle),
            ("lead_id", self._set_lead),
            ("due_on", self._set_due),
            ("status", self._set_status),
        ):
            if field in changes:
                apply(project, actor_id, changes[field])
        if any(field in changes for field in _SHOWN_ON_POST):
            self.outbox.enqueue(SYNC_PROJECT_POST_TASK, {"project_id": project.id})
        return self._save(project, sync=False)

    def finish(
        self,
        project_id: int,
        actor_id: str,
        note: str | None = None,
        finish_tasks: bool = False,
    ) -> Project:
        """Finish a project: its post says so and is archived.

        Args:
            project_id: The project.
            actor_id: The admin.
            note: A summary, if any.
            finish_tasks: Finish its tasks still open too (their messages leave the admins'
                channel); else they stay in the todo.

        Returns:
            The project.

        Raises:
            NotFoundError: If it does not exist.
            ProjectStateError: ``PROJECT_CLOSED``.
            ValidationError: A summary too long.
        """
        note = optional_text(note, "note", PROJECT_NOTE_MAX_LENGTH)
        project = self._open(project_id)
        if finish_tasks:
            self._finish_tasks(project, actor_id)
        return self._end(project, actor_id, PROJECT_DONE, note)

    def drop(self, project_id: int, actor_id: str, reason: str | None) -> Project:
        """Abandon a project, for a reason: its post says so and is archived.

        Args:
            project_id: The project.
            actor_id: The admin.
            reason: Why.

        Returns:
            The project.

        Raises:
            NotFoundError: If it does not exist.
            ProjectStateError: ``PROJECT_CLOSED``.
            ValidationError: A missing or too long reason.
        """
        reason = required_text(reason, "note", PROJECT_NOTE_MAX_LENGTH)
        return self._end(self._open(project_id), actor_id, PROJECT_DROPPED, reason)

    def reopen(self, project_id: int, actor_id: str) -> Project:
        """Reopen an ended project, under way again; its post comes back.

        Args:
            project_id: The project.
            actor_id: The admin.

        Returns:
            The project.

        Raises:
            NotFoundError: If it does not exist.
            ProjectStateError: ``PROJECT_NOT_CLOSED``.
        """
        project = self._locked(project_id)
        if not is_closed(project):
            raise ProjectStateError("This project is open.", code="PROJECT_NOT_CLOSED")
        project.status, project.ended_at, project.end_note = PROJECT_ACTIVE, None, None
        log_change(project, actor_id, PROJECT_LOG_REOPENED)
        self._announce(project)
        return self._save(project)

    def set_interest(self, project_id: int, actor_id: str, interested: bool) -> Project:
        """Say one is interested in an open project, or no longer.

        Args:
            project_id: The project.
            actor_id: The admin.
            interested: Whether they are.

        Returns:
            The project.

        Raises:
            NotFoundError: If it does not exist.
            ProjectStateError: ``PROJECT_CLOSED``.
        """
        project = self._open(project_id)
        mine = next((each for each in project.interests if each.user_id == actor_id), None)
        if interested and mine is None:
            project.interests.append(ProjectInterest(user_id=actor_id))
            log_change(project, actor_id, PROJECT_LOG_INTERESTED)
        elif not interested and mine is not None:
            project.interests.remove(mine)
            log_change(project, actor_id, PROJECT_LOG_UNINTERESTED)
        return self._save(project, sync=False)

    # -- Types ----------------------------------------------------------------

    def create_kind(self, name: str | None) -> ProjectKind:
        """Add a type of project; its tag is made on the forum.

        Args:
            name: Its name.

        Returns:
            The type.

        Raises:
            ValidationError: A missing, too long or taken name (``PROJECT_KIND_TAKEN``).
            ProjectStateError: ``PROJECT_TOO_MANY_KINDS`` (``details.limit``).
        """
        if len(self.kinds.get_all_ordered()) >= PROJECT_MAX_KINDS:
            raise ProjectStateError(
                "Too many types.",
                code="PROJECT_TOO_MANY_KINDS",
                details={"limit": PROJECT_MAX_KINDS},
            )
        kind = ProjectKind(name=self._free_name(name))
        self.kinds.add(kind)
        self.outbox.enqueue(SYNC_PROJECT_KIND_TASK, {"kind_id": kind.id})
        db.session.commit()
        return kind

    def rename_kind(self, kind_id: int, name: str | None) -> ProjectKind:
        """Rename a type; its tag follows, on every post that carries it.

        Args:
            kind_id: The type.
            name: Its new name.

        Returns:
            The type.

        Raises:
            NotFoundError: If it does not exist.
            ValidationError: A missing, too long or taken name (``PROJECT_KIND_TAKEN``).
        """
        kind = self._kind(kind_id)
        kind.name = self._free_name(name, kind)
        self.outbox.enqueue(SYNC_PROJECT_KIND_TASK, {"kind_id": kind.id})
        db.session.commit()
        return kind

    def delete_kind(self, kind_id: int) -> None:
        """Delete a type no project has; its tag leaves the forum.

        Args:
            kind_id: The type.

        Raises:
            NotFoundError: If it does not exist.
            ProjectStateError: ``PROJECT_KIND_USED``.
        """
        kind = self._kind(kind_id)
        if self.repo.uses_kind(kind.id):
            raise ProjectStateError("Projects have this type.", code="PROJECT_KIND_USED")
        if kind.tag_id:
            self.outbox.enqueue(REMOVE_PROJECT_TAG_TASK, {"tag_id": kind.tag_id})
        self.kinds.delete(kind)
        db.session.commit()

    # -- Changes of a project ---------------------------------------------------

    @staticmethod
    def _set_title(project: Project, actor_id: str, value: str | None) -> None:
        title = required_text(value, "title", PROJECT_TITLE_MAX_LENGTH)
        if title != project.title:
            project.title = title
            log_change(project, actor_id, PROJECT_LOG_EDITED, title)

    def _set_kind(self, project: Project, actor_id: str, value: int | None) -> None:
        kind = self._kind(value)
        if kind.id != project.kind_id:
            project.kind = kind
            log_change(project, actor_id, PROJECT_LOG_KIND_SET, kind.name)

    @staticmethod
    def _set_idle(project: Project, actor_id: str, value: int | None) -> None:
        days = _idle_days(value)
        if days is None:
            raise ValidationError("The idle period is required.", field="idle_days")
        if days != project.idle_days:
            project.idle_days, project.idle_reminded_at = days, None
            log_change(project, actor_id, PROJECT_LOG_IDLE_SET, str(days))

    def _set_lead(self, project: Project, actor_id: str, value: str | None) -> None:
        lead_id = self._lead(value)
        if lead_id != project.lead_id:
            project.lead_id = lead_id
            if lead_id:
                log_change(project, actor_id, PROJECT_LOG_LEAD_SET, lead_id)
            else:
                log_change(project, actor_id, PROJECT_LOG_LEAD_REMOVED)

    @staticmethod
    def _set_due(project: Project, actor_id: str, value: date | None) -> None:
        """A new deadline, refused before the day of one of its open tasks."""
        if value == project.due_on:
            return
        last = _last_task(project)
        if value and last is not None and last.due_on > value:
            raise ProjectStateError(
                "One of its open tasks is due after this deadline.",
                code="PROJECT_DEADLINE_BEFORE_TASK",
                details={"due_on": last.due_on.isoformat(), "title": last.title},
            )
        # A new day: recalled again before it, and once more if it passes.
        project.due_on, project.due_soon_reminded, project.due_late_reminded = value, False, False
        if value:
            log_change(project, actor_id, PROJECT_LOG_DUE_SET, value.isoformat())
        else:
            log_change(project, actor_id, PROJECT_LOG_DUE_REMOVED)

    @staticmethod
    def _set_status(project: Project, actor_id: str, value: str | None) -> None:
        """An idea or under way; on hold and back, with their words, go through their own
        buttons, and ending through ``finish``/``drop``."""
        if value == project.status:
            return
        if value not in (PROJECT_IDEA, PROJECT_ACTIVE):
            raise ValidationError("Not a status set here.", field="status")
        if project.status == PROJECT_PAUSED:
            raise ProjectStateError("Resume this project first.", code="PROJECT_ON_HOLD")
        project.status = value
        log_change(project, actor_id, PROJECT_LOG_STATUS_SET, value)

    # -- Helpers --------------------------------------------------------------

    def _new_post(self, post: str | None) -> str | None:
        """The id of a post to bring in, refused when not one or already a project's."""
        if not (post or "").strip():
            return None
        post_id = post_id_from(post)
        if post_id is None:
            raise ValidationError(
                "This is no Discord post.", field="post", code="PROJECT_BAD_POST"
            )
        known = self.repo.by_post(post_id)
        if known:
            raise ProjectStateError(
                "This post already is a project.",
                code="PROJECT_POST_KNOWN",
                details={"id": known.id},
            )
        return post_id

    def _kind(self, kind_id: int | None) -> ProjectKind:
        """A type, which must exist."""
        if kind_id is None:
            raise ValidationError("The type is required.", field="kind_id")
        kind = self.kinds.get_by_id(kind_id)
        if kind is None:
            raise NotFoundError("Type not found", resource_type="ProjectKind", resource_id=kind_id)
        return kind

    def _lead(self, user_id: str | None) -> str | None:
        """Who is to be in charge: one of the admins, or nobody."""
        if not user_id:
            return None
        if not any(admin.id == user_id for admin in self.repo.admins()):
            raise ValidationError(
                "Only an admin can be in charge.", field="lead_id", code="PROJECT_LEAD_NOT_ADMIN"
            )
        return user_id

    def _free_name(self, name: str | None, kind: ProjectKind | None = None) -> str:
        """A type's name, refused when another type has it."""
        cleaned = required_text(name, "name", PROJECT_KIND_MAX_LENGTH)
        other = self.kinds.by_name(cleaned)
        if other is not None and other is not kind:
            raise ValidationError(
                "Another type has this name.", field="name", code="PROJECT_KIND_TAKEN"
            )
        return cleaned

    def _end(self, project: Project, actor_id: str, status: str, note: str | None) -> Project:
        """Finish or abandon an open project, locked (no check of the note)."""
        project.status, project.ended_at, project.end_note = status, now_utc(), note
        project.waiting_for = None
        action = PROJECT_LOG_FINISHED if status == PROJECT_DONE else PROJECT_LOG_DROPPED
        log_change(project, actor_id, action, note)
        self._close_open_request(project, actor_id)
        self._announce(project)
        return self._save(project)

    def _finish_tasks(self, project: Project, actor_id: str) -> None:
        """Finish a project's tasks still open, each in its log and the project's."""
        # Imported here: the todo's service links its new tasks through this one.
        from core.services.todo import TodoService

        tasks = TodoService(outbox=self.outbox)
        for todo in project.tasks:
            if todo.done_at is None:
                tasks.close_for_project(todo, actor_id)
                log_change(project, actor_id, PROJECT_LOG_TASK_DONE, todo.title)

    def _close_open_request(self, project: Project, actor_id: str) -> None:
        """Close, uncounted, the request an ending project still waits on.

        Its day has not come and what it asks ends with the project: a count would mean
        nothing. Its message loses its buttons before the post is archived (queued first:
        a message of an archived post takes no edit).
        """
        request = open_validation(project)
        if request is None:
            return
        request.closed_at, request.closed_by_id = now_utc(), actor_id
        self.outbox.enqueue(SYNC_PROJECT_VALIDATION_TASK, {"validation_id": request.id})

    def _announce(self, project: Project) -> None:
        """Queue the line of the project's last change in its post (flushed for its id)."""
        self.repo.add(project)
        self.outbox.enqueue(
            ANNOUNCE_PROJECT_STATUS_TASK,
            {"project_id": project.id, "log_id": project.logs[-1].id},
        )

    @staticmethod
    def _found(project: Project | None, project_id: int) -> Project:
        if project is None:
            raise NotFoundError(
                "Project not found", resource_type="Project", resource_id=project_id
            )
        return project

    def _locked(self, project_id: int) -> Project:
        """The project, locked until the commit."""
        return self._found(self.repo.get_locked(project_id), project_id)

    def link_task(
        self, todo: Todo, project_id: int, actor_id: str, move_deadline: bool = False
    ) -> None:
        """Make a new task serve an open project, in the caller's transaction (no commit).

        The task gets the project's link; the project's log, the task's title.

        Args:
            todo: The task, not saved yet.
            project_id: The project.
            actor_id: Who creates the task.
            move_deadline: Move the project's deadline to the task's day, if it is later.

        Raises:
            NotFoundError: No such project.
            ProjectStateError: ``PROJECT_CLOSED``: it has ended; ``TASK_AFTER_DEADLINE``: the
                task is due after its deadline (``details.due_on``) and it is not to move.
        """
        project = self._open(project_id)
        self.fit_task(project, actor_id, todo.due_on, move_deadline)
        log_change(project, actor_id, PROJECT_LOG_TASK_ADDED, todo.title)
        link = {"kind": "project", "url": f"/admin/projets/?projet={project.id}"}
        todo.links = [*(todo.links or []), link]
        todo.project = project

    def fit_task(
        self, project: Project, actor_id: str, due_on: date | None, move_deadline: bool
    ) -> None:
        """Keep a task of an open project within its deadline (no commit).

        Args:
            project: The project, locked.
            actor_id: Who sets the task's day.
            due_on: The task's day (None: no day, always fits).
            move_deadline: Move the deadline to that day rather than refuse it.

        Raises:
            ProjectStateError: ``TASK_AFTER_DEADLINE``: that day is after the deadline
                (``details.due_on``) and it is not to move.
        """
        if due_on is None or project.due_on is None or due_on <= project.due_on:
            return
        if not move_deadline:
            raise ProjectStateError(
                "The task is due after its project's deadline.",
                code="TASK_AFTER_DEADLINE",
                details={"due_on": project.due_on.isoformat()},
            )
        self._set_due(project, actor_id, due_on)

    def _open(self, project_id: int) -> Project:
        """The project, locked until the commit; refused once ended."""
        project = self._locked(project_id)
        if is_closed(project):
            raise ProjectStateError("This project has ended.", code="PROJECT_CLOSED")
        return project

    def _save(self, project: Project, *, sync: bool = True) -> Project:
        """Commit a project, the update of its post queued with it unless said otherwise."""
        self.repo.add(project)
        if sync:
            self.outbox.enqueue(SYNC_PROJECT_POST_TASK, {"project_id": project.id})
        db.session.commit()
        last = project.logs[-1]
        logger.info(f"Project {project.id}: {last.action} by {last.user_id}")
        return project

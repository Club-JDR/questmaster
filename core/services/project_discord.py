"""The admins' projects on Discord: the outbox's executors for their forum and its posts.

Each project is a post of the projects' forum (setting ``PROJECTS_FORUM_ID``). The bot opens
it, or takes one an admin opened, and keeps its title and its tags: the project's type and
status. A type is a tag of the forum, created or renamed with it; the statuses' tags are made
the first time a post needs them. A post ends archived, never locked: a message reopens it
on Discord, which reopens nothing in QuestMaster.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from config.constants import (
    PROJECT_LOG_REMINDED_LATE,
    PROJECT_LOG_REMINDED_SOON,
    PROJECT_LOG_REMINDED_VALIDATION,
    PROJECT_OBJECTION,
    PROJECT_OPEN_STATUSES,
    PROJECT_PAUSED,
    PROJECT_REQUEST_LABELS,
)
from core.exceptions import DiscordAPIError
from core.extensions import db
from core.models import Project, ProjectKind, ProjectLog, ProjectValidation, Todo
from core.services.todo_dependency import is_blocked
from core.utils.project_message import (
    called_ids,
    is_closed,
    objection_message,
    opening_message,
    outcome_message,
    post_name,
    reminder_message,
    status_line,
    tag_names,
    task_reminder_message,
    validation_message,
)

if TYPE_CHECKING:
    from core.services.discord import DiscordService

logger = logging.getLogger(__name__)

#: The setting naming the forum.
PROJECTS_FORUM_KEY = "PROJECTS_FORUM_ID"
#: Opens a project's post, or brings its title, tags and archiving up to date.
SYNC_PROJECT_POST_TASK = "sync_project_post"
#: Writes in a project's post the line of a change of its log: its end or reopening, its putting
#: on hold or resuming, a piece of news, a request's conclusion.
ANNOUNCE_PROJECT_STATUS_TASK = "announce_project_status"
#: Makes or renames the forum's tag of a type.
SYNC_PROJECT_KIND_TASK = "sync_project_kind"
#: Takes off the forum the tag of a deleted type.
REMOVE_PROJECT_TAG_TASK = "remove_project_tag"
#: Writes a reminder in a project's post: its deadline near or past, a validation awaited, or a
#: post idle.
REMIND_PROJECT_TASK = "remind_project"
#: Recalls, in its project's post, a task kept out of the admins' channel.
REMIND_PROJECT_STEP_TASK = "remind_project_step"
#: Posts a request for the admins' opinion in its project's post, or brings its message up to
#: date.
SYNC_PROJECT_VALIDATION_TASK = "sync_project_validation"
#: Writes in a project's post an admin's objection to its request, with its reason.
ANNOUNCE_PROJECT_OBJECTION_TASK = "announce_project_objection"
#: Writes in a project's post the outcome of its validation, once counted.
ANNOUNCE_PROJECT_OUTCOME_TASK = "announce_project_outcome"
#: What Discord wants back of each tag a forum keeps.
_TAG_FIELDS = ("id", "name", "moderated", "emoji_id", "emoji_name")


def _forum_id() -> str | None:
    from core.services.setting import SettingsService

    return SettingsService().get(PROJECTS_FORUM_KEY)


def _same(name: str, other: str | None) -> bool:
    return name.casefold() == (other or "").casefold()


class _ForumTags:
    """The tags a forum offers, read once, those missing added in one change."""

    def __init__(self, discord: DiscordService, forum_id: str):
        self.discord, self.forum_id = discord, forum_id
        self.tags: list[dict] = discord.get_channel(forum_id).get("available_tags") or []
        self.changed = False

    def _find(self, name: str, tag_id: str | None = None) -> dict | None:
        by_id = next((tag for tag in self.tags if tag_id and tag.get("id") == tag_id), None)
        return by_id or next((tag for tag in self.tags if _same(name, tag.get("name"))), None)

    def want(self, name: str, tag_id: str | None = None) -> None:
        """Have a tag of that name: the one of that id renamed, else one made."""
        tag = self._find(name, tag_id)
        if tag is None:
            self.tags.append({"name": name})
            self.changed = True
        elif tag.get("name") != name:
            tag["name"] = name
            self.changed = True

    def drop(self, tag_id: str) -> None:
        """Have no tag of that id."""
        kept = [tag for tag in self.tags if tag.get("id") != tag_id]
        self.changed = self.changed or len(kept) != len(self.tags)
        self.tags = kept

    def save(self) -> None:
        """Send the forum its tags, if they changed; their new ids come back."""
        if not self.changed:
            return
        kept = [{key: tag[key] for key in _TAG_FIELDS if key in tag} for tag in self.tags]
        forum = self.discord.modify_channel(self.forum_id, available_tags=kept)
        self.tags, self.changed = forum.get("available_tags") or [], False

    def id_of(self, name: str, tag_id: str | None = None) -> str | None:
        """The id of the tag of that name (of that id first), once saved."""
        tag = self._find(name, tag_id)
        return tag.get("id") if tag else None


def _project_tags(discord: DiscordService, forum_id: str, project: Project) -> list[str]:
    """The ids of the tags a project's post carries, made on the forum if missing."""
    kind_name, status_name = tag_names(project)
    tags = _ForumTags(discord, forum_id)
    tags.want(kind_name, project.kind.tag_id)
    tags.want(status_name)
    tags.save()
    project.kind.tag_id = tags.id_of(kind_name, project.kind.tag_id)
    return [tag for tag in (project.kind.tag_id, tags.id_of(status_name)) if tag]


def _post_in_forum(discord: DiscordService, project: Project, forum_id: str) -> bool:
    """Whether a project's post still is a post of the forum (an admin may delete it)."""
    try:
        post = discord.get_channel(project.post_id)
    except DiscordAPIError as e:
        if e.status_code != 404:
            raise
        logger.warning(f"Post of project {project.id} was deleted; nothing to update")
        return False
    if post.get("parent_id") != forum_id:
        logger.warning(f"Post of project {project.id} is not in the projects' forum; left as is")
        return False
    return True


def sync_project_post(discord: DiscordService, payload: dict) -> None:
    """Open a project's post, or bring its title, tags and archiving up to date.

    Args:
        discord: The Discord service.
        payload: ``project_id``.
    """
    project = db.session.get(Project, payload["project_id"])
    if project is None:
        logger.info(f"Project {payload['project_id']} no longer exists; nothing to do")
        return
    forum_id = _forum_id()
    if not forum_id:
        logger.warning(f"No projects' forum configured; post of project {project.id} not synced")
        return
    if project.post_id and not _post_in_forum(discord, project, forum_id):
        return
    tags = _project_tags(discord, forum_id, project)
    if project.post_id is None:
        post = discord.create_forum_post(
            forum_id, post_name(project), opening_message(project), tags
        )
        project.post_id = post["id"]
        logger.info(f"Project {project.id}: post {project.post_id} opened")
    else:
        # An archived post takes no other change: it is brought back first.
        discord.modify_channel(
            project.post_id, name=post_name(project), applied_tags=tags, archived=False
        )
    if is_closed(project):
        discord.modify_channel(project.post_id, archived=True)


def announce_project_status(discord: DiscordService, payload: dict) -> None:
    """Write in a project's post the line of a change (``status_line``); an ended one's post is
    archived.

    Args:
        discord: The Discord service.
        payload: ``project_id`` and ``log_id``, the line of that change.
    """
    project = db.session.get(Project, payload["project_id"])
    entry = db.session.get(ProjectLog, payload["log_id"])
    message = status_line(entry) if entry else None
    if project is None or not project.post_id or message is None:
        logger.info(f"Project {payload['project_id']}: no post or no line; nothing written")
        return
    try:
        # Writing in an archived post brings it back.
        discord.create_message(project.post_id, **message)
    except DiscordAPIError as e:
        if e.status_code != 404:
            raise
        logger.warning(f"Post of project {project.id} was deleted; its line is not written")
        return
    if is_closed(project):
        discord.modify_channel(project.post_id, archived=True)


def sync_project_kind(discord: DiscordService, payload: dict) -> None:
    """Make the forum's tag of a type, or rename it as the type now is.

    Args:
        discord: The Discord service.
        payload: ``kind_id``.
    """
    kind = db.session.get(ProjectKind, payload["kind_id"])
    forum_id = _forum_id()
    if kind is None or not forum_id:
        logger.info(f"Project type {payload['kind_id']}: gone, or no forum; no tag")
        return
    tags = _ForumTags(discord, forum_id)
    tags.want(kind.name, kind.tag_id)
    tags.save()
    kind.tag_id = tags.id_of(kind.name, kind.tag_id)


def remove_project_tag(discord: DiscordService, payload: dict) -> None:
    """Take off the forum the tag of a deleted type.

    Args:
        discord: The Discord service.
        payload: ``tag_id``.
    """
    forum_id = _forum_id()
    if not forum_id:
        return
    tags = _ForumTags(discord, forum_id)
    tags.drop(payload["tag_id"])
    tags.save()


def _subject(payload: dict, project: Project | None) -> tuple[object, bool]:
    """What a reminder is about, and whether it still applies (a deadline it no longer has)."""
    if payload.get("milestone_id"):  # queued before the milestones became tasks
        return None, False
    if payload.get("validation_id"):
        validation = db.session.get(ProjectValidation, payload["validation_id"])
        return validation, validation is not None and validation.closed_at is None
    if payload["action"] in (PROJECT_LOG_REMINDED_SOON, PROJECT_LOG_REMINDED_LATE):
        return None, project is not None and project.due_on is not None
    return None, True


def _unanswered(validation: ProjectValidation) -> list[str]:
    """The admins QuestMaster saw who have not answered a validation."""
    from core.repositories.project import ProjectRepository

    answered = {answer.user_id for answer in validation.answers}
    return [admin.id for admin in ProjectRepository().admins() if admin.id not in answered]


def remind_project(discord: DiscordService, payload: dict) -> None:
    """Write a reminder in a project's post, calling whom it concerns, unless it no longer
    applies (the project paused or ended, its deadline removed, the validation closed, or
    answered by every admin).

    Args:
        discord: The Discord service.
        payload: ``project_id``, ``action`` (``PROJECT_LOG_REMINDED_*``) and, for a
            validation's, ``validation_id``.
    """
    from core.services.setting import SettingsService

    project = db.session.get(Project, payload["project_id"])
    subject, applies = _subject(payload, project)
    live = project is not None and project.status in PROJECT_OPEN_STATUSES
    if not (live and applies) or project.status == PROJECT_PAUSED or not project.post_id:
        logger.info(f"Project {payload['project_id']}: reminder no longer due")
        return
    if payload["action"] == PROJECT_LOG_REMINDED_VALIDATION:
        ids = _unanswered(subject)
        if not ids:
            logger.info(f"Project {project.id}: every admin answered; no reminder")
            return
    else:
        ids = called_ids(project)
    role_id = SettingsService().get("DISCORD_ADMIN_ROLE_ID")
    message = reminder_message(project, payload["action"], subject, (ids, role_id))
    try:
        # Writing in a post Discord archived for inactivity brings it back.
        discord.create_message(project.post_id, **message)
    except DiscordAPIError as e:
        if e.status_code != 404:
            raise
        logger.warning(f"Post of project {project.id} was deleted; its reminder is not written")


def remind_project_step(discord: DiscordService, payload: dict) -> None:
    """Recall a project's task kept out of the admins' channel in its project's post, calling
    who took it (else whom the project's reminders call), unless it no longer applies (the
    task done, posted in the channel meanwhile, undated or waiting on an open task, its
    project paused or ended).

    Args:
        discord: The Discord service.
        payload: ``todo_id``.
    """
    from core.services.setting import SettingsService

    todo = db.session.get(Todo, payload["todo_id"])
    project = todo.project if todo is not None else None
    waiting = (
        todo is not None
        and todo.done_at is None
        and not todo.in_channel
        and todo.due_on
        and not is_blocked(todo)
    )
    live = project is not None and project.status in PROJECT_OPEN_STATUSES
    if not (waiting and live) or project.status == PROJECT_PAUSED or not project.post_id:
        logger.info(f"Todo {payload['todo_id']}: reminder in its project's post no longer due")
        return
    ids = [todo.assignee_id] if todo.assignee_id else called_ids(project)
    role_id = SettingsService().get("DISCORD_ADMIN_ROLE_ID")
    try:
        discord.create_message(project.post_id, **task_reminder_message(todo, (ids, role_id)))
    except DiscordAPIError as e:
        if e.status_code != 404:
            raise
        logger.warning(f"Post of project {project.id} was deleted; task {todo.id} not recalled")


def sync_project_validation(discord: DiscordService, payload: dict) -> None:
    """Post a request in its project's post, calling the admins, or edit its message.

    Args:
        discord: The Discord service.
        payload: ``validation_id``.
    """
    from core.services.setting import SettingsService

    validation = db.session.get(ProjectValidation, payload["validation_id"])
    if validation is None or not validation.project.post_id:
        logger.info(f"Validation {payload['validation_id']}: gone, or no post; nothing sent")
        return
    post_id, message = validation.project.post_id, validation_message(validation)
    if validation.message_id:
        try:
            discord.update_message(
                validation.message_id,
                post_id,
                embeds=message["embeds"],
                components=message["components"],
            )
            return
        except DiscordAPIError as e:
            if e.status_code != 404:
                raise
            logger.info(f"Message of validation {validation.id} was deleted; posted again")
    if validation.closed_at is not None:
        return  # its closing line says it all
    role_id = SettingsService().get("DISCORD_ADMIN_ROLE_ID")
    if role_id:
        label = PROJECT_REQUEST_LABELS[validation.kind].lower()
        message = {
            **message,
            "content": f"<@&{role_id}> Une {label} vous attend.",
            "allowed_mentions": {"parse": [], "roles": [role_id]},
        }
    try:
        sent = discord.create_message(post_id, **message)
    except DiscordAPIError as e:
        if e.status_code != 404:
            raise
        logger.warning(f"Post of project {validation.project_id} was deleted; no validation")
        return
    validation.message_id = sent["id"]


def announce_project_objection(discord: DiscordService, payload: dict) -> None:
    """Write in a project's post an admin's objection, with its reason, unless they changed
    their answer since or the request closed.

    Args:
        discord: The Discord service.
        payload: ``validation_id`` and ``user_id``, the admin objecting.
    """
    validation = db.session.get(ProjectValidation, payload["validation_id"])
    mine = next(
        (a for a in validation.answers if a.user_id == payload["user_id"]) if validation else (),
        None,
    )
    still = mine is not None and mine.choice == PROJECT_OBJECTION and validation.closed_at is None
    if not still or not validation.project.post_id:
        logger.info(f"Validation {payload['validation_id']}: objection gone; nothing written")
        return
    try:
        discord.create_message(validation.project.post_id, **objection_message(validation, mine))
    except DiscordAPIError as e:
        if e.status_code != 404:
            raise
        logger.warning(f"Post of project {validation.project_id} was deleted; no objection")


def announce_project_outcome(discord: DiscordService, payload: dict) -> None:
    """Write in a project's post the outcome of its validation, once counted.

    Args:
        discord: The Discord service.
        payload: ``validation_id``.
    """
    validation = db.session.get(ProjectValidation, payload["validation_id"])
    if validation is None or validation.outcome is None or not validation.project.post_id:
        logger.info(
            f"Validation {payload['validation_id']}: no outcome or no post; nothing written"
        )
        return
    try:
        # Writing in an archived post brings it back.
        discord.create_message(validation.project.post_id, **outcome_message(validation))
    except DiscordAPIError as e:
        if e.status_code != 404:
            raise
        logger.warning(f"Post of project {validation.project_id} was deleted; no outcome")

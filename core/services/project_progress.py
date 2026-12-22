"""Where an admins' project stands, told in its post: put on hold, resumed, or a piece of news.

**Mettre en attente** puts an open project « En attente » (the paused status, its forum tag)
with what it waits for, required; **Reprendre** puts it back under way, with a message if one
is written. **Informer** shares a piece of news, on hold or not. Each one is a line the bot
writes in the project's post, under the admin's name, and a line of the project's log: the
card's log tells the story without rereading the post's discussion.

On hold, a project gets no reminder (``project_reminder``); the bot's lines are no activity
against idleness, which counts only the admins' messages in the post.
"""

from config.constants import (
    PROJECT_ACTIVE,
    PROJECT_INFO_MAX_LENGTH,
    PROJECT_LOG_INFORMED,
    PROJECT_LOG_ON_HOLD,
    PROJECT_LOG_RESUMED,
    PROJECT_NOTE_MAX_LENGTH,
    PROJECT_PAUSED,
)
from core.exceptions import ProjectStateError
from core.models import Project
from core.services.project import ProjectService, log_change, optional_text, required_text


class ProjectProgressService(ProjectService):
    """Put the admins' projects on hold, resume them, and share their news."""

    def put_on_hold(self, project_id: int, actor_id: str, reason: str | None) -> Project:
        """Put an open project « En attente », saying what it waits for, in its post too.

        Args:
            project_id: The project.
            actor_id: The admin.
            reason: What it waits for.

        Returns:
            The project.

        Raises:
            NotFoundError: If it does not exist.
            ProjectStateError: ``PROJECT_CLOSED``, or ``PROJECT_ON_HOLD`` (it already is).
            ValidationError: A missing or too long reason (``note``).
        """
        reason = required_text(reason, "note", PROJECT_NOTE_MAX_LENGTH)
        project = self._open(project_id)
        if project.status == PROJECT_PAUSED:
            raise ProjectStateError("This project is on hold.", code="PROJECT_ON_HOLD")
        project.status, project.waiting_for = PROJECT_PAUSED, reason
        log_change(project, actor_id, PROJECT_LOG_ON_HOLD, reason)
        self._announce(project)
        return self._save(project)

    def resume(self, project_id: int, actor_id: str, message: str | None = None) -> Project:
        """Put a project on hold back under way, with a message if any, in its post too.

        Args:
            project_id: The project.
            actor_id: The admin.
            message: What they add, if anything.

        Returns:
            The project.

        Raises:
            NotFoundError: If it does not exist.
            ProjectStateError: ``PROJECT_CLOSED``, or ``PROJECT_NOT_ON_HOLD``.
            ValidationError: A message too long (``note``).
        """
        message = optional_text(message, "note", PROJECT_NOTE_MAX_LENGTH)
        project = self._open(project_id)
        if project.status != PROJECT_PAUSED:
            raise ProjectStateError("This project is not on hold.", code="PROJECT_NOT_ON_HOLD")
        project.status, project.waiting_for = PROJECT_ACTIVE, None
        log_change(project, actor_id, PROJECT_LOG_RESUMED, message)
        self._announce(project)
        return self._save(project)

    def inform(self, project_id: int, actor_id: str, news: str | None) -> Project:
        """Share a piece of news of an open project: posted in its post, kept in its log.

        Args:
            project_id: The project.
            actor_id: The admin.
            news: What they share.

        Returns:
            The project.

        Raises:
            NotFoundError: If it does not exist.
            ProjectStateError: ``PROJECT_CLOSED``.
            ValidationError: A missing or too long text (``note``).
        """
        news = required_text(news, "note", PROJECT_INFO_MAX_LENGTH)
        project = self._open(project_id)
        log_change(project, actor_id, PROJECT_LOG_INFORMED, news)
        self._announce(project)
        return self._save(project, sync=False)

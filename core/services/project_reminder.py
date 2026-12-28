"""The reminders of the admins' projects, written by the bot in each project's post.

Once a day, at the hour the admins set (Paramètres, 10 h until changed), the scheduler's job
reads who last wrote in each open project's post (bot messages don't count) and queues:

- a project's deadline two days before it, then once the day after it passes (its steps, tasks
  of the todo, are recalled in the admins' channel);
- an open validation's the day before its day, calling only the admins who have not answered
  (the outbox reads who when it sends it);
- a project's when nobody wrote in its post for its idle period, asking whether it goes on;
  then none before another period.

A paused project gets none. The job runs every hour and does nothing but at the hour set: the
deadline's flags and the project's last idle reminder keep a second run from repeating one. The text is written when the outbox sends it, from the project as it then is.
"""

import logging
from datetime import date, datetime, timedelta

from config.constants import (
    PROJECT_DEADLINE_SOON_DAYS,
    PROJECT_IDLE_READ_LIMIT,
    PROJECT_LOG_REMINDED_IDLE,
    PROJECT_LOG_REMINDED_LATE,
    PROJECT_LOG_REMINDED_SOON,
    PROJECT_LOG_REMINDED_VALIDATION,
    PROJECT_PAUSED,
)
from core.exceptions import DiscordAPIError
from core.extensions import db
from core.models import Project, ProjectValidation
from core.repositories.project import ProjectRepository
from core.services.discord import DiscordService
from core.services.discord_outbox import DiscordOutboxService
from core.services.project import log_change
from core.services.project_discord import REMIND_PROJECT_TASK
from core.services.setting import SettingsService
from core.utils.timezone import now_utc, to_local

logger = logging.getLogger(__name__)


def _parsed(stamp: str | None) -> datetime | None:
    """A Discord timestamp (ISO 8601), None when missing or unreadable."""
    try:
        return datetime.fromisoformat(stamp) if stamp else None
    except ValueError:
        return None


def deadline_reminder(project: Project, day: date) -> str | None:
    """Which reminder a project's deadline is due today, if any.

    Args:
        project: The project.
        day: Today, in Paris.

    Returns:
        ``PROJECT_LOG_REMINDED_SOON`` or ``_LATE``, or None (no deadline).
    """
    if project.due_on is None:
        return None
    if project.due_on < day:
        return None if project.due_late_reminded else PROJECT_LOG_REMINDED_LATE
    soon = (project.due_on - day).days <= PROJECT_DEADLINE_SOON_DAYS
    return PROJECT_LOG_REMINDED_SOON if soon and not project.due_soon_reminded else None


def validation_due(validation: ProjectValidation, day: date) -> bool:
    """Whether an open validation is due its reminder today: the day before its day (or its
    day itself, the hour missed), once.

    Args:
        validation: The validation.
        day: Today, in Paris.

    Returns:
        True when it is.
    """
    if validation.closed_at is not None or validation.reminded:
        return False
    return 0 <= (validation.due_on - day).days <= 1


def is_idle(project: Project, now: datetime) -> bool:
    """Whether a project's post is due its idle reminder.

    Args:
        project: The project, ``last_message_at`` read.
        now: The current instant.

    Returns:
        True when nobody wrote there for its idle period, and the bot has not asked since
        (or not for another period).
    """
    period = timedelta(days=project.idle_days)
    activity = max(filter(None, (project.last_message_at, project.created_at)))
    if now - activity < period:
        return False
    asked = project.idle_reminded_at
    return asked is None or asked < activity or now - asked >= period


class ProjectReminderService:
    """Queue the day's reminders of the admins' projects."""

    def __init__(self, repository=None, outbox=None, discord=None):
        self.repo = repository or ProjectRepository()
        self.outbox = outbox or DiscordOutboxService()
        self.discord = discord or DiscordService()

    def remind_if_due(self, now: datetime | None = None) -> int:
        """Queue the day's reminders, at the hour the admins set only.

        Args:
            now: The current instant (now by default).

        Returns:
            How many reminders were queued.
        """
        now = now or now_utc()
        if to_local(now).hour != SettingsService().get_project_reminder_hour():
            return 0
        return self.remind(now)

    def remind(self, now: datetime | None = None) -> int:
        """Read who last wrote in each open project's post, and queue the reminders due.

        Args:
            now: The current instant (now by default).

        Returns:
            How many reminders were queued.
        """
        now = now or now_utc()
        day, queued = to_local(now).date(), 0
        for project in self.repo.open_with_post():
            self._read_activity(project)
            if project.status != PROJECT_PAUSED:
                queued += self._remind_project(project, now, day)
        db.session.commit()
        return queued

    def _remind_project(self, project: Project, now: datetime, day: date) -> int:
        """Queue one project's reminders due: its deadline's, its requests', its sleep's."""
        queued = 0
        action = deadline_reminder(project, day)
        if action:
            project.due_soon_reminded = True
            project.due_late_reminded = action == PROJECT_LOG_REMINDED_LATE
            queued += self._queue(project, action)
        for validation in project.validations:
            if validation_due(validation, day):
                validation.reminded = True
                queued += self._queue(project, PROJECT_LOG_REMINDED_VALIDATION, validation)
        if is_idle(project, now):
            project.idle_reminded_at = now
            queued += self._queue(project, PROJECT_LOG_REMINDED_IDLE)
        return queued

    def _read_activity(self, project: Project) -> None:
        """Keep when someone last wrote in the project's post; left as is when Discord fails."""
        try:
            messages = self.discord.list_messages(project.post_id, PROJECT_IDLE_READ_LIMIT)
        except DiscordAPIError as exc:
            logger.warning(f"Could not read the post of project {project.id}: {exc}")
            return
        human = next((m for m in messages if not (m.get("author") or {}).get("bot")), None)
        written = _parsed(human.get("timestamp")) if human else None
        if written and (project.last_message_at is None or written > project.last_message_at):
            project.last_message_at = written

    def _queue(
        self,
        project: Project,
        action: str,
        subject: ProjectValidation | None = None,
    ) -> int:
        """Log a reminder on the project and queue it; one queued."""
        payload = {"project_id": project.id, "action": action}
        if subject is not None:
            detail, payload["validation_id"] = subject.due_on.isoformat(), subject.id
        elif action in (PROJECT_LOG_REMINDED_SOON, PROJECT_LOG_REMINDED_LATE):
            detail = project.due_on.isoformat()
        else:
            detail = str(project.idle_days)
        log_change(project, None, action, detail)
        self.outbox.enqueue(REMIND_PROJECT_TASK, payload)
        return 1

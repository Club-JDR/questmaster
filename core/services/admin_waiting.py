"""What waits for an admin: the counts of the admin dashboard and of the menus' badges."""

from dataclasses import dataclass
from datetime import timedelta

from config.constants import TODO_UNASSIGNED, TODO_VIEW_MINE
from core.models import User
from core.permissions import DISCORD_TASK_MANAGE, GRATITUDE_MANAGE, MODERATION_MANAGE
from core.repositories.decision import DecisionRepository
from core.repositories.discord_task import DiscordTaskRepository
from core.repositories.gratitude import GratitudeLetterRepository
from core.repositories.infraction import InfractionRepository
from core.repositories.project import ProjectRepository
from core.repositories.todo import TodoRepository
from core.utils.timezone import now_utc

RECENT_INFRACTION_DAYS = 7


@dataclass(frozen=True)
class AdminWaiting:
    """What waits for an admin; None where the user may not open the section.

    Attributes:
        todos_mine: Open todo tasks assigned to the user.
        todos_unassigned: Open todo tasks assigned to nobody.
        decisions_to_vote: Open decisions the user has not voted on.
        projects_to_answer: Open projects whose validation the user has not answered.
        letters_to_moderate: Gratitude letters neither approved nor rejected.
        discord_tasks_failed: Failed tasks of the Discord outbox.
        infractions_recent: Infractions issued over the last ``RECENT_INFRACTION_DAYS`` days.
    """

    todos_mine: int | None = None
    todos_unassigned: int | None = None
    decisions_to_vote: int | None = None
    projects_to_answer: int | None = None
    letters_to_moderate: int | None = None
    discord_tasks_failed: int | None = None
    infractions_recent: int | None = None


class AdminWaitingService:
    """Counts what waits for an admin, each one only for those who may open its section."""

    def __init__(self):
        self.todos = TodoRepository()
        self.decisions = DecisionRepository()
        self.projects = ProjectRepository()
        self.letters = GratitudeLetterRepository()
        self.tasks = DiscordTaskRepository()
        self.infractions = InfractionRepository()

    def waiting(self, user: User) -> AdminWaiting:
        """What waits for a user in the admin sections they may open.

        The todo, the decisions and the projects are the admins' (no capability opens them);
        the rest follows the section's capability.

        Args:
            user: The user, roles and capabilities loaded.

        Returns:
            The counts, None for a section the user may not open.
        """
        now = now_utc()
        counts: dict[str, int] = {}
        if user.is_admin:
            todos = self.todos.counts(user.id)
            counts["todos_mine"] = todos[TODO_VIEW_MINE]
            counts["todos_unassigned"] = todos[TODO_UNASSIGNED]
            counts["decisions_to_vote"] = self.decisions.count_unvoted(user.id, now)
            counts["projects_to_answer"] = self.projects.count_awaiting(user.id)
        if user.has_permission(GRATITUDE_MANAGE):
            counts["letters_to_moderate"] = self.letters.count_to_moderate()
        if user.has_permission(DISCORD_TASK_MANAGE):
            counts["discord_tasks_failed"] = self.tasks.count_with_status("failed")
        if user.has_permission(MODERATION_MANAGE):
            since = now - timedelta(days=RECENT_INFRACTION_DAYS)
            counts["infractions_recent"] = self.infractions.count_since(since)
        return AdminWaiting(**counts)

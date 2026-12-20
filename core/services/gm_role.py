"""The GM role on Discord: asked for, given or taken by oneself (``/role-mj``).

A setting says how members get it (``GM_ROLE_MODES``): given by the staff only, on request
(a task of the admins' todo, with a « Donner le rôle » button), or at once. The admins and
the holders of ``gm_role.grant`` give it whatever the setting. It always needs the player
role, checked again when the role is given on Discord (a request may wait for days); nothing
else is checked. Taking it back is done by hand on Discord.

Callers pass the member's current Discord roles, which every interaction carries: no call to
Discord, and a role given a moment ago counts.
"""

import logging
from collections.abc import Collection

from config.constants import GM_ROLE_GIVEN, GM_ROLE_REQUEST
from core.exceptions import UnauthorizedError
from core.extensions import db
from core.models import Todo, User
from core.permissions import GM_ROLE_GRANT
from core.repositories.user import UserRepository
from core.services.discord_outbox import GIVE_GM_ROLE_TASK, DiscordOutboxService
from core.services.setting import SettingsService
from core.services.todo import TodoService
from core.utils.logger import sanitize_log_value

logger = logging.getLogger(__name__)


def _refusal(message: str, code: str) -> UnauthorizedError:
    return UnauthorizedError(message, code=code, action="gm_role")


class GmRoleService:
    """Ask for the GM role, and give it."""

    def __init__(self, repository=None, outbox=None, todos=None):
        self.repo = repository or UserRepository()
        self.outbox = outbox or DiscordOutboxService()
        self.todos = todos or TodoService()
        self.settings = SettingsService()

    def ask(self, user: User, roles: Collection[str]) -> bool:
        """Ask for the role for oneself.

        Args:
            user: Who asks, with live permissions.
            roles: Their current Discord roles.

        Returns:
            True when the role is given, False when the admins got a task about it.

        Raises:
            UnauthorizedError: ``NOT_A_PLAYER``, ``ALREADY_GM``, ``GM_ROLE_GIVEN_ONLY`` (the
                setting leaves it to the staff) or ``GM_ROLE_PENDING`` (already asked).
        """
        self._check_roles(roles)
        mode = self.settings.get_gm_role_mode()
        if not user.has_permission(GM_ROLE_GRANT):
            if mode == GM_ROLE_GIVEN:
                raise _refusal("The staff gives this role.", "GM_ROLE_GIVEN_ONLY")
            if mode == GM_ROLE_REQUEST:
                self._request(user)
                return False
        self._give(user.id, user.id)
        return True

    def give(self, user_id: str, roles: Collection[str], actor: User) -> None:
        """Give the role to a member; their request, if any, is finished.

        Args:
            user_id: The member, whose account exists.
            roles: Their current Discord roles.
            actor: Who gives it, with live permissions.

        Raises:
            NotFoundError: If the member does not exist.
            UnauthorizedError: ``GM_ROLE_NOT_GRANTER``, ``NOT_A_PLAYER`` or ``ALREADY_GM``.
        """
        if not actor.has_permission(GM_ROLE_GRANT):
            raise _refusal("Only the staff gives this role.", "GM_ROLE_NOT_GRANTER")
        self._check_roles(roles)
        self._give(user_id, actor.id)

    def accept(self, todo_id: int, actor_id: str) -> Todo:
        """Give the role a task asks for, and finish the task.

        Args:
            todo_id: The task.
            actor_id: The admin.

        Returns:
            The finished task.

        Raises:
            NotFoundError: If the task does not exist.
            TodoStateError: ``TODO_DONE``, or ``TODO_NO_GM_ROLE`` (it asks for no role, or
                the account was deleted).
        """
        todo = self.todos.open_gm_request(todo_id)
        user_id = todo.created_by_id
        self.outbox.enqueue(GIVE_GM_ROLE_TASK, {"user_id": user_id})
        self.todos.finish_gm_request(todo, actor_id)
        db.session.commit()
        self._log(user_id, actor_id)
        return todo

    # -- Helpers --------------------------------------------------------------

    def _check_roles(self, roles: Collection[str]) -> None:
        if self.settings.get("DISCORD_PLAYER_ROLE_ID") not in roles:
            raise _refusal("The player role comes first.", "NOT_A_PLAYER")
        if self.settings.get("DISCORD_GM_ROLE_ID") in roles:
            raise _refusal("They already have the GM role.", "ALREADY_GM")

    def _request(self, user: User) -> None:
        """Give the admins the task of answering, one at a time for each member."""
        self.repo.get_for_update(user.id)  # two commands at once: a single task
        if self.todos.gm_request_of(user.id):
            raise _refusal("The admins have not answered yet.", "GM_ROLE_PENDING")
        self.todos.add_gm_request(user)
        db.session.commit()
        logger.info(f"User {sanitize_log_value(user.id)} asked for the GM role")

    def _give(self, user_id: str, actor_id: str) -> None:
        self.repo.get_by_id_or_404(user_id)
        self.outbox.enqueue(GIVE_GM_ROLE_TASK, {"user_id": user_id})
        todo = self.todos.gm_request_of(user_id)
        if todo:
            self.todos.finish_gm_request(todo, actor_id)
        db.session.commit()
        self._log(user_id, actor_id)

    @staticmethod
    def _log(user_id: str, actor_id: str) -> None:
        logger.info(
            f"GM role given to user {sanitize_log_value(user_id)} "
            f"by user {sanitize_log_value(actor_id)}"
        )

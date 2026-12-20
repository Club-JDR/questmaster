"""The admins' tasks on Discord: buttons, forms, « Ajouter à la todo » on a message.

Discord posts a click, a sent form or that command to the interactions endpoint, signed, with the
member's current roles: the admin role is checked on each one, without a call to Discord.
The answer is the HTTP response itself: the message as the task now is, a form, or a
refusal only the member sees. The outbox updates the message too (a change made elsewhere
meanwhile, the removal of a finished task's message).
"""

import logging
import re
from collections.abc import Callable
from datetime import date, datetime

from config.constants import (
    TODO_MAX_STEPS,
    TODO_ORIGIN_MESSAGE,
    TODO_QUOTE_CACHE_TIMEOUT,
    TODO_STEP_MAX_LENGTH,
    USER_PLACEHOLDER_NAME,
)
from core.exceptions import NotFoundError, TodoStateError, ValidationError
from core.extensions import cache
from core.models import Todo, User
from core.services.gm_role import GmRoleService
from core.services.setting import SettingsService
from core.services.todo import TodoDraft, TodoEnding, TodoOrigin, TodoReply, TodoService
from core.services.user import UserService
from core.utils.todo_message import (
    ACTION_ADD,
    ACTION_COMMENT,
    ACTION_FINISH,
    ACTION_GM_ROLE,
    ACTION_STEPS,
    ACTION_TAKE,
    COMMENT_INPUT,
    DUE_INPUT,
    REPLY_GIF,
    REPLY_INPUT,
    REPLY_TEXT_INPUT,
    REPLY_YES,
    STEPS_INPUT,
    TAKE_INPUT,
    TITLE_INPUT,
    TODO_PREFIX,
    add_modal,
    can_reply,
    comment_modal,
    reply_modal,
    steps_modal,
    todo_message,
    todo_url,
)

logger = logging.getLogger(__name__)

#: Name of the message command (the Apps menu of a message), registered by ``qm/cli.py``.
ADD_COMMAND = "Ajouter à la todo"

# Discord interaction request types, the type of a message command, then response types.
APPLICATION_COMMAND = 2
MESSAGE_COMPONENT = 3
MODAL_SUBMIT = 5
MESSAGE_COMMAND = 3
_CHANNEL_MESSAGE = 4
_UPDATE_MESSAGE = 7
_MODAL = 9
_EPHEMERAL = 64

# User-facing strings (French: the services' messages never reach Discord)
MSG_NOT_ADMIN = "Seul·es les admins peuvent agir sur ces tâches."
MSG_GONE = "Cette tâche n'existe plus."
MSG_UNKNOWN = "Action inconnue."
MSG_REFUSED = "Une erreur est survenue : rien n'a été enregistré."
MSG_NO_TEXT = "(message sans texte)"
MSG_BAD_DAY = (
    "Date limite illisible : il faut JJ/MM/AAAA. La tâche n'a pas été créée, recommencez."
)
MSG_BAD_TASK = (
    f"Il faut un titre, et au plus {TODO_MAX_STEPS} sous-tâches de {TODO_STEP_MAX_LENGTH} "
    "caractères. La tâche n'a pas été créée, recommencez."
)
_QUOTE_CACHE_KEY = "todo:quote:{}"
_STATE_MESSAGES = {
    "TODO_DONE": "Cette tâche est déjà terminée.",
    "TODO_ALREADY_TAKEN": (
        "Quelqu'un d'autre a déjà pris cette tâche. Elle se reprend depuis QuestMaster."
    ),
    "TODO_NO_GM_ROLE": "Cette personne n'a plus de compte : le rôle n'a pas été donné.",
}


def _private(message: str) -> dict:
    return {"type": _CHANNEL_MESSAGE, "data": {"content": message, "flags": _EPHEMERAL}}


def _known(todo: Todo) -> dict:
    state = "terminée" if todo.done_at else "en cours" if todo.assignee_id else "à prendre"
    return _private(f"Ce message est déjà [dans la todo]({todo_url(todo)}), {state}.")


def _updated(todo: Todo) -> dict:
    # The change answers the reminder the message may carry: its text goes.
    return {"type": _UPDATE_MESSAGE, "data": {"content": "", **todo_message(todo)}}


def _modal(form: dict) -> dict:
    return {"type": _MODAL, "data": form}


def _inputs(payload: dict) -> list[dict]:
    """The filled-in inputs of a sent form, out of their labels."""
    return [row.get("component") or {} for row in payload["data"].get("components") or []]


def _ticked(payload: dict) -> set[int] | None:
    """Ids of the subtasks ticked in a sent form, None when it showed none."""
    groups = [
        field.get("values") or []
        for field in _inputs(payload)
        if (field.get("custom_id") or "").startswith(f"{STEPS_INPUT}-")
    ]
    return {int(value) for values in groups for value in values} if groups else None


def _boxes(payload: dict, custom_id: str) -> list[str]:
    """The boxes ticked in a group of a sent form."""
    return next(
        (f.get("values") or [] for f in _inputs(payload) if f.get("custom_id") == custom_id), []
    )


def _excerpt(message: dict) -> str:
    """A message's text, its mentions and custom emojis readable outside Discord."""
    names = {
        str(user["id"]): user.get("global_name") or user.get("username")
        for user in message.get("mentions") or []
    }
    text = re.sub(
        r"<@!?(\d+)>",
        lambda found: f"@{names.get(found[1]) or USER_PLACEHOLDER_NAME}",
        message.get("content") or "",
    )
    return re.sub(r"<a?(:\w+:)\d+>", r"\1", text).strip()


def _pictures(message: dict) -> list[dict]:
    """The pictures attached to a message: name and address, which lasts a day."""
    return [
        {"name": file["filename"], "url": file["url"]}
        for file in message.get("attachments") or []
        if (file.get("content_type") or "").startswith("image/")
    ]


def _day(raw: str | None) -> date | None:
    """A ``JJ/MM/AAAA`` day, None when empty.

    Raises:
        ValueError: If it is not one.
    """
    cleaned = (raw or "").strip()
    return datetime.strptime(cleaned, "%d/%m/%Y").date() if cleaned else None


def _text(payload: dict, custom_id: str) -> str | None:
    """A text input of a sent form."""
    return next(
        (field.get("value") for field in _inputs(payload) if field.get("custom_id") == custom_id),
        None,
    )


class TodoInteractionService:
    """Answer the clicks and forms of the tasks' messages, and « Ajouter à la todo »."""

    def __init__(self, todo_service=None, user_service=None):
        self.todos = todo_service or TodoService()
        self.users = user_service or UserService()
        self.gm_roles = GmRoleService(outbox=self.todos.outbox, todos=self.todos)

    @staticmethod
    def handles(payload: dict) -> bool:
        """Whether an interaction is about the admins' tasks.

        Args:
            payload: The interaction from Discord.

        Returns:
            True for one this service answers.
        """
        data = payload.get("data") or {}
        if payload.get("type") == APPLICATION_COMMAND:
            return data.get("type") == MESSAGE_COMMAND and data.get("name") == ADD_COMMAND
        custom_id = data.get("custom_id") or ""
        return payload.get("type") in (MESSAGE_COMPONENT, MODAL_SUBMIT) and custom_id.startswith(
            f"{TODO_PREFIX}:"
        )

    def handle(self, payload: dict) -> dict:
        """Do what a click, a sent form or the message command asks.

        Args:
            payload: The (signature-checked) interaction from Discord.

        Returns:
            The interaction response.
        """
        if not self._is_admin(payload):
            return _private(MSG_NOT_ADMIN)
        if payload["type"] == APPLICATION_COMMAND:
            return self._ask_add(payload)
        _, action, target = payload["data"]["custom_id"].split(":", 2)
        if action == ACTION_ADD:
            return self._add(target, payload)
        handlers: dict[tuple[int, str], Callable[[int, dict], dict]] = {
            (MESSAGE_COMPONENT, ACTION_TAKE): self._take,
            (MESSAGE_COMPONENT, ACTION_FINISH): self._ask_finish,
            (MESSAGE_COMPONENT, ACTION_STEPS): self._ask_steps,
            (MESSAGE_COMPONENT, ACTION_COMMENT): self._ask_comment,
            (MESSAGE_COMPONENT, ACTION_GM_ROLE): self._give_gm_role,
            (MODAL_SUBMIT, ACTION_FINISH): self._finish,
            (MODAL_SUBMIT, ACTION_STEPS): self._tick,
            (MODAL_SUBMIT, ACTION_COMMENT): self._comment,
        }
        handler = handlers.get((payload["type"], action))
        if handler is None:
            return _private(MSG_UNKNOWN)
        try:
            return handler(int(target), payload)
        except NotFoundError:
            return _private(MSG_GONE)
        except TodoStateError as exc:
            return _private(_STATE_MESSAGES.get(exc.code, MSG_REFUSED))
        except ValidationError as exc:
            logger.warning(f"Todo {target}: '{action}' from Discord refused: {exc}")
            return _private(MSG_REFUSED)

    @staticmethod
    def _is_admin(payload: dict) -> bool:
        role_id = SettingsService().get("DISCORD_ADMIN_ROLE_ID")
        return bool(role_id) and role_id in ((payload.get("member") or {}).get("roles") or [])

    def _actor(self, payload: dict) -> str:
        """Id of the admin acting, their account created if needed."""
        member = payload["member"]["user"]
        user: User = self.users.get_or_create(
            str(member["id"]),
            name=member.get("global_name") or member.get("username") or USER_PLACEHOLDER_NAME,
            username=member.get("username"),
        )[0]
        self.users.record_activity(user)
        return user.id

    # -- Clicks ---------------------------------------------------------------

    def _take(self, todo_id: int, payload: dict) -> dict:
        return _updated(self.todos.take(todo_id, self._actor(payload)))

    def _give_gm_role(self, todo_id: int, payload: dict) -> dict:
        return _updated(self.gm_roles.accept(todo_id, self._actor(payload)))

    def _ask_finish(self, todo_id: int, payload: dict) -> dict:
        """Finish at once, or ask about the reply and the subtasks left first."""
        todo = self.todos.get(todo_id)
        if todo.done_at is None and can_reply(todo):
            proposed = self.todos.proposed_reply(self._actor(payload))
            return _modal(reply_modal(todo, proposed.text, proposed.gif))
        try:
            return _updated(self.todos.finish(todo_id, self._actor(payload)))
        except TodoStateError as exc:
            if exc.code != "TODO_STEPS_LEFT":
                raise
            return _modal(steps_modal(self.todos.get(todo_id), finishing=True))

    def _ask_add(self, payload: dict) -> dict:
        """Ask what is to be done of a member's message, unless it already is a task."""
        data = payload["data"]
        message = data["resolved"]["messages"][data["target_id"]]
        known = self.todos.by_message(str(message["id"]))
        if known:
            return _known(known)
        author = message.get("author") or {}
        name = author.get("global_name") or author.get("username") or USER_PLACEHOLDER_NAME
        text = _excerpt(message)
        template = self.todos.templates.match(TODO_ORIGIN_MESSAGE, text)
        # Discord says nothing of the message with the sent form: its id carries what is
        # needed of it (100 characters at most; a name has 32), the cache its text and pictures.
        kept = {"text": text or None, "pictures": _pictures(message)}
        cache.set(_QUOTE_CACHE_KEY.format(message["id"]), kept, timeout=TODO_QUOTE_CACHE_TIMEOUT)
        template_id = template.id if template else 0
        target = f"{payload['channel_id']}:{message['id']}:{template_id}:{name[:32]}"
        steps = template.steps if template else ()
        form = add_modal(f"{TODO_PREFIX}:{ACTION_ADD}:{target}", text or MSG_NO_TEXT, steps)
        return _modal(form)

    def _ask_steps(self, todo_id: int, _payload: dict) -> dict:
        todo = self.todos.get(todo_id)
        # The last subtask was removed, the message not yet updated.
        return _modal(steps_modal(todo)) if todo.steps else _updated(todo)

    def _ask_comment(self, todo_id: int, _payload: dict) -> dict:
        return _modal(comment_modal(self.todos.get(todo_id)))

    # -- Sent forms -----------------------------------------------------------

    def _finish(self, todo_id: int, payload: dict) -> dict:
        asked = _boxes(payload, REPLY_INPUT)
        reply = TodoReply(_text(payload, REPLY_TEXT_INPUT), gif=REPLY_GIF in asked)
        ending = TodoEnding(
            _ticked(payload), force=True, reply=reply if REPLY_YES in asked else None
        )
        return _updated(self.todos.finish(todo_id, self._actor(payload), ending))

    def _add(self, target: str, payload: dict) -> dict:
        """Make a task of the member's message the form was about."""
        channel_id, message_id, template_id, author = target.split(":", 3)
        kept = cache.get(_QUOTE_CACHE_KEY.format(message_id)) or {}
        pictures = tuple(kept.get("pictures", ()))
        try:
            draft = TodoDraft(
                title=_text(payload, TITLE_INPUT),
                due_on=_day(_text(payload, DUE_INPUT)),
                steps=tuple((_text(payload, STEPS_INPUT) or "").splitlines()),
                take=TAKE_INPUT in _boxes(payload, TAKE_INPUT),
                origin=TodoOrigin(channel_id, message_id, author, kept.get("text"), pictures),
                template_id=int(template_id),
            )
        except ValueError:
            return _private(MSG_BAD_DAY)
        try:
            todo = self.todos.create(draft, self._actor(payload))
        except TodoStateError as exc:  # another admin was faster
            return _known(self.todos.get(exc.details["id"]))
        except ValidationError:
            return _private(MSG_BAD_TASK)
        return _private(f"Tâche créée : [{todo.title}]({todo_url(todo)})")

    def _tick(self, todo_id: int, payload: dict) -> dict:
        return _updated(
            self.todos.set_steps(todo_id, self._actor(payload), _ticked(payload) or ())
        )

    def _comment(self, todo_id: int, payload: dict) -> dict:
        text = _text(payload, COMMENT_INPUT)
        return _updated(self.todos.comment(todo_id, self._actor(payload), text))

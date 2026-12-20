"""What Discord shows of an admin task: its message in the admins' channel, and its modals.

People are written as mentions from their ids alone: no user is loaded, and an embed's
mentions notify nobody.
"""

from collections.abc import Iterable
from datetime import date, datetime, time
from urllib.parse import urlsplit

from config.constants import (
    DISCORD_BUTTON_STYLE_LINK,
    DISCORD_BUTTON_STYLE_PRIMARY,
    DISCORD_BUTTON_STYLE_SECONDARY,
    DISCORD_BUTTON_STYLE_SUCCESS,
    DISCORD_CHECKBOX_GROUP_MAX,
    DISCORD_COMPONENT_ACTION_ROW,
    DISCORD_COMPONENT_BUTTON,
    DISCORD_COMPONENT_CHECKBOX_GROUP,
    DISCORD_COMPONENT_LABEL,
    DISCORD_COMPONENT_TEXT_INPUT,
    DISCORD_EMBED_DESCRIPTION_MAX,
    EMBED_COLOR_BLUE,
    EMBED_COLOR_DEFAULT,
    EMBED_COLOR_RED,
    EMBED_COLOR_YELLOW,
    FORMER_MEMBER_NAME,
    TODO_BUTTON_PERSON,
    TODO_BUTTON_TASK,
    TODO_COMMENT_MAX_LENGTH,
    TODO_LOG_COMMENTED,
    TODO_LOG_DEPARTED,
    TODO_LOG_RETURNED,
    TODO_REPLY_MAX_LENGTH,
    TODO_SOURCE_AGE,
    TODO_SOURCE_AGE_REQUEST,
    TODO_SOURCE_DEPARTURE,
    TODO_SOURCE_GM_ROLE,
    TODO_SOURCE_MANUAL,
    TODO_SOURCE_MESSAGE,
    TODO_SOURCE_REPORT,
    TODO_SOURCE_SYSTEM,
    TODO_TITLE_MAX_LENGTH,
)
from config.settings import Settings
from core.models import Todo, TodoLog, User
from core.utils.timezone import now_utc, to_local, to_utc

#: Prefix of the ``custom_id`` of a task's buttons and modals: ``todo:<action>:<id>``.
TODO_PREFIX = "todo"
ACTION_TAKE = "take"
ACTION_FINISH = "finish"
ACTION_STEPS = "steps"
ACTION_COMMENT = "comment"
ACTION_ADD = "add"
ACTION_GM_ROLE = "gm-role"
#: ``custom_id`` of the forms' fields.
COMMENT_INPUT = "comment"
STEPS_INPUT = "steps"
TITLE_INPUT = "title"
DUE_INPUT = "due"
TAKE_INPUT = "take"
REPLY_INPUT = "reply"
REPLY_TEXT_INPUT = "reply-text"
#: Values of the reply's checkboxes.
REPLY_YES = "yes"
REPLY_GIF = "gif"

_TEXT_STYLE_SHORT = 1
_TEXT_STYLE_PARAGRAPH = 2
#: A label takes 45 characters.
_LABEL_LENGTH = 45
_STEPS_TEXT_LENGTH = 2000
#: What a message quotes of each of the last comments.
_COMMENT_LENGTH = 200
_COMMENTS_SHOWN = 2

_SOURCES = {
    TODO_SOURCE_MANUAL: ("Créée à la main", EMBED_COLOR_DEFAULT),
    TODO_SOURCE_MESSAGE: ("Message Discord", EMBED_COLOR_BLUE),
    TODO_SOURCE_REPORT: ("Signalement", EMBED_COLOR_YELLOW),
    TODO_SOURCE_SYSTEM: ("Alerte QuestMaster", EMBED_COLOR_YELLOW),
    TODO_SOURCE_DEPARTURE: ("Départ du serveur", EMBED_COLOR_YELLOW),
    TODO_SOURCE_AGE: ("Rappel annuel", EMBED_COLOR_DEFAULT),
    TODO_SOURCE_AGE_REQUEST: ("Âge à valider", EMBED_COLOR_YELLOW),
    TODO_SOURCE_GM_ROLE: ("Demande du rôle MJ", EMBED_COLOR_BLUE),
}


_LINKS = {
    "game": "Voir l'annonce",
    "channel": "Ouvrir le salon",
    "member": "Modérer la personne",
    "member_games": "Voir ses parties",
    "member_page": "Ouvrir sa fiche",
    "thanks": "Voir les remerciements",
    "message": "Voir le message",
    "discord_tasks": "Ouvrir les tâches Discord",
    "system": "Compléter le système",
}
#: What Discord shows as a picture; any other address is a page it previews by itself.
_PICTURES = (".gif", ".webp", ".png", ".jpg", ".jpeg")


def _absolute(url: str) -> str:
    """An address Discord can open: ours may be a path."""
    return f"{Settings.QUESTMASTER_BASE_URL}{url}" if url.startswith("/") else url


def can_reply(todo: Todo) -> bool:
    """Whether finishing a task can answer the member's message it was made from.

    Args:
        todo: The task.

    Returns:
        True while that message got no answer.
    """
    return todo.origin_message_id is not None and todo.reply is None


def todo_url(todo: Todo) -> str:
    """The address of a task on QuestMaster.

    Args:
        todo: The task.

    Returns:
        The admin page's URL, that task unfolded.
    """
    return f"{Settings.QUESTMASTER_BASE_URL}/admin/todo/?tache={todo.id}"


def today() -> date:
    """The current day in Paris, the one deadlines are compared to.

    Returns:
        The day.
    """
    return to_local(now_utc()).date()


def _clip(text: str, length: int) -> str:
    return text if len(text) <= length else text[: length - 1] + "…"


def _deadline(due_on: date) -> str:
    """A deadline as Discord's own relative time, right whenever the message is read."""
    stamp = int(to_utc(datetime.combine(due_on, time(23, 59))).timestamp())
    return f"<t:{stamp}:D> (<t:{stamp}:R>)"


def _state(todo: Todo) -> str:
    if todo.done_at is not None:
        return f"Terminée par <@{todo.done_by_id}>" if todo.done_by_id else "Terminée"
    return f"Prise par <@{todo.assignee_id}>" if todo.assignee_id else "À prendre"


def _presence(todo: Todo) -> str:
    """For a departure's task: whether the person has come back since."""
    moves = [e.action for e in todo.logs if e.action in (TODO_LOG_DEPARTED, TODO_LOG_RETURNED)]
    back = bool(moves) and moves[-1] == TODO_LOG_RETURNED
    return "↩️ **De retour sur le serveur.**" if back else ""


def _comment_line(comment: TodoLog) -> str:
    author = f"<@{comment.user_id}>" if comment.user_id else FORMER_MEMBER_NAME
    text = " ".join((comment.detail or "").split())
    return f"💬 {author} : {_clip(text, _COMMENT_LENGTH)}"


def task_button(todo: Todo) -> dict | None:
    """An open task's own button, its address complete.

    Args:
        todo: The task.

    Returns:
        ``label`` and ``url`` (a QuestMaster path or a full address); None without one, once
        finished, or when it needs the person reported and they have no account.
    """
    if todo.button is None or todo.done_at is not None:
        return None
    url = todo.button["url"].replace(TODO_BUTTON_TASK, str(todo.id))
    if TODO_BUTTON_PERSON in url:
        member = next((link for link in todo.links if link["kind"] == "member"), None)
        if member is None:
            return None
        url = url.replace(TODO_BUTTON_PERSON, member["url"].rsplit("/", 1)[-1])
    return {"label": todo.button["label"], "url": url}


def asks_gm_role(todo: Todo) -> bool:
    """Whether a task can give its author the GM role they asked for.

    Args:
        todo: The task.

    Returns:
        True for an open request whose author still has an account.
    """
    return (
        todo.source == TODO_SOURCE_GM_ROLE
        and todo.done_at is None
        and todo.created_by_id is not None
    )


def _quote(todo: Todo) -> str:
    """What the task quotes: a member's message as a quote, unless the title says it all."""
    body = todo.body or ""
    if todo.source != TODO_SOURCE_MESSAGE:
        return body
    return "" if body == todo.title else "\n".join(f"> {line}" for line in body.splitlines())


def _embed(todo: Todo) -> dict:
    """The task itself: quote, deadline, subtasks, who has it, the last comments."""
    source, color = _SOURCES[todo.source]
    if todo.origin_author:
        source = f"{source} de {todo.origin_author}"
    overdue = todo.done_at is None and todo.due_on is not None and todo.due_on < today()
    author = f" · <@{todo.created_by_id}>" if todo.created_by_id else ""
    comments = [entry for entry in todo.logs if entry.action == TODO_LOG_COMMENTED]
    button = task_button(todo)
    shown_links = [link for link in todo.links if not button or link["url"] != button["url"]]
    blocks = [
        _presence(todo),
        f"**Date limite :** {_deadline(todo.due_on)}" if todo.due_on else "",
        "\n".join(f"{'☑' if step.done else '☐'} {step.label}" for step in todo.steps),
        f"{_state(todo)} · {source}{author}",
        " · ".join(f"[{_LINKS[link['kind']]}]({_absolute(link['url'])})" for link in shown_links),
        "\n".join(_comment_line(comment) for comment in comments[-_COMMENTS_SHOWN:]),
    ]
    rest = "\n\n".join(block for block in blocks if block)
    body = _clip(_quote(todo), max(DISCORD_EMBED_DESCRIPTION_MAX - len(rest) - 2, 1))
    return {
        "title": todo.title,
        "url": todo_url(todo),
        "color": EMBED_COLOR_RED if overdue else color,
        "description": _clip(f"{body}\n\n{rest}" if body else rest, DISCORD_EMBED_DESCRIPTION_MAX),
    }


def _custom_id(action: str, todo: Todo) -> str:
    return f"{TODO_PREFIX}:{action}:{todo.id}"


def _buttons(todo: Todo) -> list[dict]:
    """The open task's buttons: a row of five at most, then its own."""
    actions = [
        (ACTION_TAKE, "Je prends", DISCORD_BUTTON_STYLE_PRIMARY, todo.assignee_id is None),
        (ACTION_FINISH, "Terminé", DISCORD_BUTTON_STYLE_SUCCESS, True),
        (ACTION_STEPS, "Sous-tâches", DISCORD_BUTTON_STYLE_SECONDARY, bool(todo.steps)),
        (ACTION_COMMENT, "Commenter", DISCORD_BUTTON_STYLE_SECONDARY, True),
    ]
    buttons = [
        {
            "type": DISCORD_COMPONENT_BUTTON,
            "style": style,
            "label": label,
            "custom_id": _custom_id(action, todo),
        }
        for action, label, style, shown in actions
        if shown
    ]
    buttons.append(
        {
            "type": DISCORD_COMPONENT_BUTTON,
            "style": DISCORD_BUTTON_STYLE_LINK,
            "label": "Ouvrir dans QM",
            "url": todo_url(todo),
        }
    )
    rows = [buttons]
    own = task_button(todo)
    if own:
        link = {"type": DISCORD_COMPONENT_BUTTON, "style": DISCORD_BUTTON_STYLE_LINK}
        rows.append([{**link, "label": own["label"], "url": _absolute(own["url"])}])
    if asks_gm_role(todo):
        give = {
            "type": DISCORD_COMPONENT_BUTTON,
            "style": DISCORD_BUTTON_STYLE_SUCCESS,
            "label": "Donner le rôle",
            "custom_id": _custom_id(ACTION_GM_ROLE, todo),
        }
        rows.append([give])
    return [{"type": DISCORD_COMPONENT_ACTION_ROW, "components": row} for row in rows]


def todo_message(todo: Todo) -> dict:
    """A task's message, as it is now.

    Args:
        todo: The task.

    Returns:
        Its ``embeds`` and ``components`` (no button once finished).
    """
    return {
        "embeds": [_embed(todo)],
        "components": [] if todo.done_at is not None else _buttons(todo),
    }


def reminder_text(todo: Todo) -> str:
    """Why a task is recalled, worded when the reminder is sent.

    Args:
        todo: An open task.

    Returns:
        « Rappel : date limite demain. »…
    """
    now = today()
    if todo.due_on is None:
        idle = (now - to_local(todo.changed_at).date()).days
        why = f"aucun changement depuis {idle} jours"
    elif todo.due_on < now:
        why = "date limite dépassée"
    else:
        days = (todo.due_on - now).days
        when = {0: "aujourd'hui", 1: "demain"}.get(days, f"dans {days} jours")
        why = f"date limite {when}"
    return f"Rappel : {why}."


def reply_picture(todo: Todo) -> str | None:
    """The address of the picture a reply sends.

    Args:
        todo: A finished task, with its ``reply``.

    Returns:
        A full address; None without a GIF, or when its address is a page.
    """
    gif = todo.reply.get("gif")
    return _absolute(gif) if gif and urlsplit(gif).path.lower().endswith(_PICTURES) else None


def reply_message(todo: Todo, admin: User | None, attached: str | None = None) -> dict:
    """The answer to the member's message, under the admin's name and avatar.

    A bot can't post as someone else and reply at once: the embed's author names them.

    Args:
        todo: A finished task, with its ``reply``.
        admin: Who finished it.
        attached: Name of the picture's file sent along, None to leave Discord fetch it.

    Returns:
        Its ``content`` (a GIF's page, which Discord previews) and ``embeds``.
    """
    text, gif = todo.reply.get("text"), todo.reply.get("gif")
    embed: dict = {}
    if admin:
        embed["author"] = {"name": admin.name, "icon_url": _absolute(admin.avatar)}
    if text:
        embed["description"] = text
    picture = reply_picture(todo)
    if picture:
        embed["image"] = {"url": f"attachment://{attached}" if attached else picture}
    if embed:
        embed["color"] = EMBED_COLOR_DEFAULT
    return {
        "content": gif if gif and not picture else None,
        "embeds": [embed] if embed else None,
    }


def reply_failed_text(todo: Todo) -> str:
    """What the admin is told when the member's message could not be answered.

    Args:
        todo: The finished task.

    Returns:
        The message, for the admins' channel.
    """
    who = f"<@{todo.done_by_id}> " if todo.done_by_id else ""
    return (
        f"{who}[« {todo.title} »]({todo_url(todo)}) est terminée, mais le membre n'a pas reçu la "
        "réponse : son message a été supprimé, ou son salon n'est pas accessible au bot."
    )


def _labelled(label: str, component: dict) -> dict:
    return {
        "type": DISCORD_COMPONENT_LABEL,
        "label": _clip(label, _LABEL_LENGTH),
        "component": component,
    }


def _text_input(custom_id: str, length: int, value: str = "", **options) -> dict:
    """A text field, of several lines and optional unless said otherwise."""
    field = {
        "type": DISCORD_COMPONENT_TEXT_INPUT,
        "custom_id": custom_id,
        "style": _TEXT_STYLE_PARAGRAPH,
        "max_length": length,
        "required": False,
        **options,
    }
    return {**field, "value": _clip(value, length)} if value else field


def _checkboxes(custom_id: str, options: list[dict]) -> dict:
    """Boxes to tick, or not."""
    return {
        "type": DISCORD_COMPONENT_CHECKBOX_GROUP,
        "custom_id": custom_id,
        "required": False,
        "min_values": 0,
        "max_values": len(options),
        "options": options,
    }


def _step_groups(todo: Todo, label: str) -> list[dict]:
    """A task's subtasks, ten at most in each group of checkboxes."""
    size = DISCORD_CHECKBOX_GROUP_MAX
    groups = []
    for start in range(0, len(todo.steps), size):
        options = [
            {"value": str(step.id), "label": step.label, "default": step.done}
            for step in todo.steps[start : start + size]
        ]
        boxes = _checkboxes(f"{STEPS_INPUT}-{start}", options)
        groups.append(_labelled("Suite" if start else label, boxes))
    return groups


def steps_modal(todo: Todo, *, finishing: bool = False) -> dict:
    """The form ticking a task's subtasks.

    Args:
        todo: The task, with subtasks.
        finishing: Whether sending it also finishes the task.

    Returns:
        The modal: checkbox groups of ten subtasks at most each.
    """
    action, title, label = (
        (ACTION_FINISH, "Terminer la tâche ?", "Il reste des sous-tâches")
        if finishing
        else (ACTION_STEPS, "Sous-tâches", "Sous-tâches")
    )
    return {
        "custom_id": _custom_id(action, todo),
        "title": title,
        "components": _step_groups(todo, label),
    }


def reply_modal(todo: Todo, text: str | None, gif: str | None) -> dict:
    """The form finishing a task made from a member's message.

    Args:
        todo: The task.
        text: The admin's usual message, if any.
        gif: The GIF they would send, if any.

    Returns:
        The modal: the subtasks if some are left, then the reply.
    """
    left = any(not step.done for step in todo.steps)
    boxes = [{"value": REPLY_YES, "label": "Répondre à son message", "default": True}]
    if gif:
        boxes.append({"value": REPLY_GIF, "label": "Envoyer le GIF", "default": True})
    return {
        "custom_id": _custom_id(ACTION_FINISH, todo),
        "title": "Terminer et répondre",
        "components": [
            *(_step_groups(todo, "Il reste des sous-tâches") if left else []),
            _labelled(f"Prévenir {todo.origin_author}", _checkboxes(REPLY_INPUT, boxes)),
            _labelled(
                "Message (facultatif)",
                _text_input(REPLY_TEXT_INPUT, TODO_REPLY_MAX_LENGTH, text or ""),
            ),
        ],
    }


def add_modal(custom_id: str, excerpt: str, steps: Iterable[str] = ()) -> dict:
    """The form making a task of a member's message.

    Args:
        custom_id: Which message it is.
        excerpt: Its text.
        steps: The subtasks to propose.

    Returns:
        The modal, the title filled from the message.
    """
    first_line = next(iter(excerpt.splitlines()), "")
    take = [{"value": TAKE_INPUT, "label": "Je la prends tout de suite"}]
    return {
        "custom_id": custom_id,
        "title": "Ajouter à la todo",
        "components": [
            _labelled(
                "Titre",
                _text_input(
                    TITLE_INPUT,
                    TODO_TITLE_MAX_LENGTH,
                    first_line,
                    style=_TEXT_STYLE_SHORT,
                    required=True,
                ),
            ),
            _labelled(
                "Date limite (JJ/MM/AAAA, facultatif)",
                _text_input(DUE_INPUT, 10, style=_TEXT_STYLE_SHORT),
            ),
            _labelled(
                "Sous-tâches, une par ligne",
                _text_input(STEPS_INPUT, _STEPS_TEXT_LENGTH, "\n".join(steps)),
            ),
            _labelled("Qui s'en occupe ?", _checkboxes(TAKE_INPUT, take)),
        ],
    }


def comment_modal(todo: Todo) -> dict:
    """The form commenting a task.

    Args:
        todo: The task.

    Returns:
        The modal, with its text input.
    """
    text = _text_input(COMMENT_INPUT, TODO_COMMENT_MAX_LENGTH, required=True)
    return {
        "custom_id": _custom_id(ACTION_COMMENT, todo),
        "title": "Commenter",
        "components": [_labelled("Commentaire, visible par les admins", text)],
    }

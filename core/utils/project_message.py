"""What Discord shows of an admin project: its post's opening, its tags, the lines of its end,
of its putting on hold and resuming, of its news and of its tasks added or finished, its
requests for the admins' opinion (a message with the answers' buttons), an objection's reason,
its reminders, those of its tasks kept out of the admins' channel included.

People are written as mentions from their ids alone. Only a reminder notifies: it allows the
mentions of the people it calls, every other message none.
"""

import re
from datetime import date, datetime, time

from config.constants import (
    DECISION_ADOPTED,
    DECISION_REJECTED,
    DISCORD_BUTTON_STYLE_DANGER,
    DISCORD_BUTTON_STYLE_PRIMARY,
    DISCORD_BUTTON_STYLE_SECONDARY,
    DISCORD_BUTTON_STYLE_SUCCESS,
    DISCORD_MESSAGE_MAX_LENGTH,
    DISCORD_NAME_MAX,
    EMBED_COLOR_BLUE,
    EMBED_COLOR_DEFAULT,
    EMBED_COLOR_GREEN,
    EMBED_COLOR_RED,
    EMBED_COLOR_YELLOW,
    FORMER_MEMBER_NAME,
    PROJECT_AGAINST,
    PROJECT_AGREE,
    PROJECT_ANSWER_LABELS,
    PROJECT_DONE,
    PROJECT_DROPPED,
    PROJECT_FOR,
    PROJECT_LOG_DROPPED,
    PROJECT_LOG_FINISHED,
    PROJECT_LOG_INFORMED,
    PROJECT_LOG_ON_HOLD,
    PROJECT_LOG_REMINDED_LATE,
    PROJECT_LOG_REMINDED_SOON,
    PROJECT_LOG_REMINDED_VALIDATION,
    PROJECT_LOG_REOPENED,
    PROJECT_LOG_RESUMED,
    PROJECT_LOG_TASK_ADDED,
    PROJECT_LOG_TASK_DONE,
    PROJECT_LOG_VALIDATION_CLOSED,
    PROJECT_LOG_VALIDATION_CONCLUDED,
    PROJECT_NO_OPINION,
    PROJECT_OBJECTION,
    PROJECT_REQUEST_LABELS,
    PROJECT_REQUEST_VALIDATION,
    PROJECT_STATUS_LABELS,
    PROJECT_SUGGESTION,
)
from config.settings import Settings
from core.models import (
    Project,
    ProjectLog,
    ProjectValidation,
    ProjectValidationAnswer,
    Todo,
)
from core.utils.decision_message import MAJORITY_WORDS, votes_words
from core.utils.discord_components import action_button, button_row, clip
from core.utils.timezone import to_utc
from core.utils.todo_message import today, todo_url

#: A post's id, alone or ending a Discord link (``…/channels/<guild>/<post>``).
_POST_ID = re.compile(r"(?:^|/)(\d{17,21})/?$")

_NO_MENTION = {"parse": []}

#: ``custom_id`` of a request's buttons: ``projet:answer-<choice>:<validation id>``; the
#: objection's opens a form asking its reason.
ANSWER_ACTION = "answer"
_ANSWER_STYLES = {
    PROJECT_AGREE: DISCORD_BUTTON_STYLE_SUCCESS,
    PROJECT_SUGGESTION: DISCORD_BUTTON_STYLE_PRIMARY,
    PROJECT_OBJECTION: DISCORD_BUTTON_STYLE_DANGER,
    PROJECT_NO_OPINION: DISCORD_BUTTON_STYLE_SECONDARY,
}
#: A counted validation's outcome: its word and its colour.
_OUTCOMES = {
    DECISION_ADOPTED: ("validée", EMBED_COLOR_GREEN),
    DECISION_REJECTED: ("rejetée", EMBED_COLOR_RED),
}
_NO_QUORUM = ("sans suite, faute de votes", EMBED_COLOR_YELLOW)
_REQUEST_TITLES = {kind: f"{label} demandée" for kind, label in PROJECT_REQUEST_LABELS.items()}


def project_url(project: Project) -> str:
    """The address of a project on QuestMaster.

    Args:
        project: The project.

    Returns:
        The admin page's URL, that project open.
    """
    return f"{Settings.QUESTMASTER_BASE_URL}/admin/projets/?projet={project.id}"


def post_id_from(value: str | None) -> str | None:
    """A post's id, from itself or from its Discord link.

    Args:
        value: What was typed or pasted.

    Returns:
        The id, or None when it holds none.
    """
    found = _POST_ID.search((value or "").strip())
    return found[1] if found else None


def is_closed(project: Project) -> bool:
    """Whether a project ended, finished or abandoned.

    Args:
        project: The project.

    Returns:
        True once ended.
    """
    return project.status in (PROJECT_DONE, PROJECT_DROPPED)


def tag_names(project: Project) -> list[str]:
    """The tags a project's post carries: its type, then its status.

    Args:
        project: The project, its type loaded.

    Returns:
        Their names.
    """
    return [project.kind.name, PROJECT_STATUS_LABELS[project.status]]


def post_name(project: Project) -> str:
    """A project's post title.

    Args:
        project: The project.

    Returns:
        Its title, cut to what Discord allows.
    """
    return clip(project.title, DISCORD_NAME_MAX)


def opening_message(project: Project) -> dict:
    """The first message of the post the bot opens for a project made in QuestMaster.

    Args:
        project: The project.

    Returns:
        Its ``content`` (who proposes it, what they wrote, the link to QuestMaster) and
        ``allowed_mentions``.
    """
    head = f"Proposé par <@{project.created_by_id}>" if project.created_by_id else "Projet"
    link = f"[Suivi du projet dans QuestMaster]({project_url(project)})"
    room = DISCORD_MESSAGE_MAX_LENGTH - len(head) - len(link) - 6
    body = clip((project.opening or "").strip(), room)
    content = f"{head} :\n\n{body}\n\n{link}" if body else f"{head}.\n\n{link}"
    return {"content": content, "allowed_mentions": _NO_MENTION}


def status_line(entry: ProjectLog) -> dict | None:
    """The line the bot writes in a project's post when it ends, reopens, is put on hold or
    resumed, when an admin shares a piece of news, closes a request, adds or finishes a task.

    Args:
        entry: The log line of that change.

    Returns:
        The message (``content``, ``allowed_mentions``), or None for any other change.
    """
    who = f"<@{entry.user_id}>" if entry.user_id else "un·e admin"
    note = (entry.detail or "").strip()
    lines = {
        PROJECT_LOG_FINISHED: f"✅ Projet terminé par {who}",
        PROJECT_LOG_DROPPED: f"🛑 Projet abandonné par {who}",
        PROJECT_LOG_REOPENED: f"🔁 Projet rouvert par {who}",
        PROJECT_LOG_ON_HOLD: f"⏳ Projet mis en attente par {who}. Il attend",
        PROJECT_LOG_RESUMED: f"▶️ Projet repris par {who}",
        PROJECT_LOG_INFORMED: f"📣 Info de {who}",
        PROJECT_LOG_VALIDATION_CLOSED: f"🗳️ Demande d'avis close par {who}. Conclusion",
        PROJECT_LOG_VALIDATION_CONCLUDED: f"🗳️ Conclusion de la validation, par {who}",
    }
    tasks = {
        PROJECT_LOG_TASK_ADDED: f"📝 Tâche « {note} » ajoutée par {who}.",
        PROJECT_LOG_TASK_DONE: f"✅ Tâche « {note} » terminée par {who}.",
    }
    if entry.action in tasks:
        return {
            "content": clip(tasks[entry.action], DISCORD_MESSAGE_MAX_LENGTH),
            "allowed_mentions": _NO_MENTION,
        }
    if entry.action not in lines:
        return None
    text = lines[entry.action] + (f" : {note}" if note else ".")
    if entry.action in (PROJECT_LOG_FINISHED, PROJECT_LOG_DROPPED):
        text += " Le post est archivé ; un message le rouvre, pas le projet."
    return {"content": clip(text, DISCORD_MESSAGE_MAX_LENGTH), "allowed_mentions": _NO_MENTION}


def _day(day: date) -> str:
    """A day as Discord's own relative time, right whenever the message is read."""
    stamp = int(to_utc(datetime.combine(day, time(23, 59))).timestamp())
    return f"<t:{stamp}:D> (<t:{stamp}:R>)"


def called_ids(project: Project) -> list[str]:
    """Who a deadline's or an idle post's reminder calls: the project's person in charge, else
    the admins interested in it.

    Args:
        project: The project, its interests loaded.

    Returns:
        Their Discord ids, empty when nobody (the admin role is then called).
    """
    if project.lead_id:
        return [project.lead_id]
    return [interest.user_id for interest in project.interests]


def _reminder_text(project: Project, action: str, subject) -> str:
    """What a reminder says, about the deadline, a validation or the post itself."""
    if action == PROJECT_LOG_REMINDED_SOON:
        return f"⏰ Échéance du projet le {_day(project.due_on)}."
    if action == PROJECT_LOG_REMINDED_LATE:
        return (
            f"⚠️ Échéance du projet dépassée (prévue le {_day(project.due_on)}). "
            "On le termine ou on décale l'échéance ?"
        )
    if action == PROJECT_LOG_REMINDED_VALIDATION:
        return (
            f"🗳️ {PROJECT_REQUEST_LABELS[subject.kind]} attendue pour le {_day(subject.due_on)} : "
            "il manque votre réponse, avec les boutons de sa demande."
        )
    return (
        f"💤 Plus aucun message ici depuis {project.idle_days} jours ou plus. "
        "On continue, on met en attente ou on abandonne ?"
    )


def reminder_message(
    project: Project, action: str, subject, called: tuple[list[str], str | None]
) -> dict:
    """A reminder in a project's post, calling who it concerns.

    Args:
        project: The project.
        action: Which one (``PROJECT_LOG_REMINDED_*``).
        subject: The validation it is about (None for the deadline or an idle post).
        called: The Discord ids to call, and the admin role, called when there are none.

    Returns:
        The message (``content``, ``allowed_mentions`` of the people or the role called).
    """
    link = f"[Ouvrir dans QuestMaster]({project_url(project)})"
    return _called_message(_reminder_text(project, action, subject), link, called)


def task_reminder_message(todo: Todo, called: tuple[list[str], str | None]) -> dict:
    """A reminder of a project's task kept out of the admins' channel, in its project's post.

    Args:
        todo: The task, open and dated.
        called: The Discord ids to call, and the admin role, called when there are none.

    Returns:
        The message (``content``, ``allowed_mentions`` of the people or the role called).
    """
    if todo.due_on < today():
        text = f"⚠️ Tâche « {todo.title} » : date limite dépassée ({_day(todo.due_on)})."
    else:
        text = f"⏰ Tâche « {todo.title} » : date limite {_day(todo.due_on)}."
    return _called_message(text, f"[Ouvrir dans QuestMaster]({todo_url(todo)})", called)


def _called_message(text: str, link: str, called: tuple[list[str], str | None]) -> dict:
    """A reminder's text after the mentions of whom it calls, its link under it."""
    ids, admin_role_id = called
    if ids:
        mentions, allowed = " ".join(f"<@{user_id}>" for user_id in ids), {"users": ids}
    elif admin_role_id:
        mentions, allowed = f"<@&{admin_role_id}>", {"roles": [admin_role_id]}
    else:
        mentions, allowed = "", _NO_MENTION
    content = f"{mentions} {text}".strip() + f"\n{link}"
    return {"content": clip(content, DISCORD_MESSAGE_MAX_LENGTH), "allowed_mentions": allowed}


def answer_custom_id(choice: str, validation_id: int) -> str:
    """The ``custom_id`` of a validation's answer button.

    Args:
        choice: One of ``PROJECT_ANSWERS``.
        validation_id: The validation.

    Returns:
        ``projet:answer-<choice>:<id>``.
    """
    return f"projet:{ANSWER_ACTION}-{choice}:{validation_id}"


def _answers(validation: ProjectValidation) -> str:
    """A line for each choice: how many answers, and whose, with their comments."""
    lines = []
    for choice, label in PROJECT_ANSWER_LABELS.items():
        mine = [a for a in validation.answers if a.choice == choice]
        names = [
            (f"<@{a.user_id}>" if a.user_id else FORMER_MEMBER_NAME)
            + (f" ({clip(' '.join(a.comment.split()), 120)})" if a.comment else "")
            for a in mine
        ]
        lines.append(f"**{label} ({len(mine)})**" + (f" : {', '.join(names)}" if names else ""))
    return "\n".join(lines)


def validation_message(validation: ProjectValidation) -> dict:
    """A request's message in its project's post, as it is now.

    Args:
        validation: The request, its answers loaded.

    Returns:
        Its ``embeds`` and ``components`` (the answers' buttons while it is open), with no
        mention allowed.
    """
    asked = f"<@{validation.asked_by_id}>" if validation.asked_by_id else FORMER_MEMBER_NAME
    link = f"[Ouvrir dans QuestMaster]({project_url(validation.project)})"
    open_now = validation.closed_at is None
    parts = [validation.recap, _answers(validation), _state(validation)]
    parts += [f"Demandée par {asked}", link]
    color = EMBED_COLOR_BLUE if open_now else EMBED_COLOR_DEFAULT
    if validation.outcome:
        color = _OUTCOMES.get(validation.outcome, _NO_QUORUM)[1]
    embed = {
        "title": _REQUEST_TITLES[validation.kind],
        "description": clip("\n\n".join(parts), 4000),
        "color": color,
    }
    buttons = [
        action_button(answer_custom_id(choice, validation.id), label, _ANSWER_STYLES[choice])
        for choice, label in PROJECT_ANSWER_LABELS.items()
    ]
    return {
        "embeds": [embed],
        "components": [button_row(buttons)] if open_now else [],
        "allowed_mentions": _NO_MENTION,
    }


def _rule(validation: ProjectValidation) -> str:
    """How a validation is counted, and when it closes."""
    early = " ou dès que tous les admins ont répondu" if validation.closes_early else ""
    return (
        f"Close d'elle-même après cette date{early}. Validée si D'accord et Suggestion "
        f"réunissent {MAJORITY_WORDS.get(validation.majority, MAJORITY_WORDS['two_thirds'])} "
        "(Pour : D'accord et Suggestion ; Contre : Objection ; Sans avis ne compte pas), avec "
        f"{votes_words(validation.min_votes)} pour ou contre au minimum."
    )


def outcome_words(validation: ProjectValidation) -> str:
    """A counted validation's outcome and tally, in a sentence.

    Args:
        validation: The validation, closed and counted.

    Returns:
        « **Validée** : 3 pour, 1 contre. »
    """
    choices = [answer.choice for answer in validation.answers]
    pour = sum(choice in PROJECT_FOR for choice in choices)
    against = sum(choice in PROJECT_AGAINST for choice in choices)
    word = _OUTCOMES.get(validation.outcome, _NO_QUORUM)[0]
    return f"**{word[0].upper()}{word[1:]}** : {pour} pour, {against} contre."


def _state(validation: ProjectValidation) -> str:
    """Until when it waits for answers, or how it closed and what was concluded."""
    if validation.closed_at is None:
        state = (
            f"**Réponses attendues pour le** {_day(validation.due_on)}. Une réponse se change tant "
            "que la demande est ouverte ; une objection dit sa raison, qui est discutée ici ; un "
            "commentaire s'ajoute depuis QuestMaster."
        )
        if validation.kind == PROJECT_REQUEST_VALIDATION:
            state += " " + _rule(validation)
        return state
    closer = f"<@{validation.closed_by_id}>" if validation.closed_by_id else None
    if validation.outcome is None and not validation.conclusion:
        return "**Close avec la fin du projet**, sans décompte."
    if validation.outcome is None:
        return f"**Close par** {closer or FORMER_MEMBER_NAME}. **Conclusion :** {validation.conclusion}"
    state = outcome_words(validation) + (f" Close par {closer}." if closer else "")
    if validation.conclusion:
        state += f" **Conclusion :** {validation.conclusion}"
    return state


def outcome_message(validation: ProjectValidation) -> dict:
    """The line the bot writes in a project's post once a validation is counted.

    Args:
        validation: The validation, closed and counted.

    Returns:
        The message (``content``, ``allowed_mentions``: nobody).
    """
    text = f"🗳️ Validation close. {outcome_words(validation)}"
    if validation.conclusion:
        text += f" Conclusion : {validation.conclusion}"
    return {"content": clip(text, DISCORD_MESSAGE_MAX_LENGTH), "allowed_mentions": _NO_MENTION}


def objection_message(validation: ProjectValidation, answer: ProjectValidationAnswer) -> dict:
    """An admin's objection in the project's post, its reason opening the discussion there.

    Args:
        validation: The request objected to.
        answer: The objection, its reason in its comment.

    Returns:
        The message (``content``, ``allowed_mentions``): it calls who asked, unless they object.
    """
    asker = validation.asked_by_id
    called = asker if asker and asker != answer.user_id else None
    who = f"<@{answer.user_id}>" if answer.user_id else FORMER_MEMBER_NAME
    kind = PROJECT_REQUEST_LABELS[validation.kind].lower()
    head = f"<@{called}> " if called else ""
    content = (
        f"{head}✋ Objection de {who} à la {kind} : « {answer.comment} »\n"
        "Discutons-en ici. L'objection se lève en changeant sa réponse."
    )
    allowed = {"parse": [], "users": [called]} if called else _NO_MENTION
    return {"content": clip(content, DISCORD_MESSAGE_MAX_LENGTH), "allowed_mentions": allowed}

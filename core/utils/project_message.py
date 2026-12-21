"""What Discord shows of an admin project: its post's opening, its tags, the lines of its end,
its validations (a message with the answers' buttons), its reminders.

People are written as mentions from their ids alone. Only a reminder notifies: it allows the
mentions of the people it calls, every other message none.
"""

import re
from datetime import date, datetime, time

from config.constants import (
    DISCORD_BUTTON_STYLE_DANGER,
    DISCORD_BUTTON_STYLE_SECONDARY,
    DISCORD_BUTTON_STYLE_SUCCESS,
    DISCORD_MESSAGE_MAX_LENGTH,
    DISCORD_NAME_MAX,
    EMBED_COLOR_BLUE,
    EMBED_COLOR_DEFAULT,
    FORMER_MEMBER_NAME,
    PROJECT_AGREE,
    PROJECT_ANSWER_LABELS,
    PROJECT_DISAGREE,
    PROJECT_DONE,
    PROJECT_DROPPED,
    PROJECT_LOG_DROPPED,
    PROJECT_LOG_FINISHED,
    PROJECT_LOG_REMINDED_LATE,
    PROJECT_LOG_REMINDED_SOON,
    PROJECT_LOG_REMINDED_VALIDATION,
    PROJECT_LOG_REOPENED,
    PROJECT_LOG_VALIDATION_CLOSED,
    PROJECT_NO_OPINION,
    PROJECT_STATUS_LABELS,
)
from config.settings import Settings
from core.models import Project, ProjectLog, ProjectMilestone, ProjectValidation
from core.utils.discord_components import action_button, button_row, clip
from core.utils.timezone import to_utc

#: A post's id, alone or ending a Discord link (``…/channels/<guild>/<post>``).
_POST_ID = re.compile(r"(?:^|/)(\d{17,21})/?$")

_NO_MENTION = {"parse": []}

#: ``custom_id`` of a validation's buttons: ``projet:answer-<choice>:<validation id>``.
ANSWER_ACTION = "answer"
_ANSWER_STYLES = {
    PROJECT_AGREE: DISCORD_BUTTON_STYLE_SUCCESS,
    PROJECT_DISAGREE: DISCORD_BUTTON_STYLE_DANGER,
    PROJECT_NO_OPINION: DISCORD_BUTTON_STYLE_SECONDARY,
}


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
    """The line the bot writes in a project's post when it ends or reopens.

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
        PROJECT_LOG_VALIDATION_CLOSED: f"🗳️ Validation close par {who}. Conclusion",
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


def called_ids(project: Project, milestone: ProjectMilestone | None = None) -> list[str]:
    """Who a milestone's or an idle post's reminder calls: the milestone's person in charge,
    else the project's, else the admins interested in it.

    Args:
        project: The project, its interests loaded.
        milestone: The milestone it is about, if any.

    Returns:
        Their Discord ids, empty when nobody (the admin role is then called).
    """
    lead_id = (milestone.lead_id if milestone else None) or project.lead_id
    if lead_id:
        return [lead_id]
    return [interest.user_id for interest in project.interests]


def _reminder_text(project: Project, action: str, subject) -> str:
    """What a reminder says, about a milestone, a validation or the post itself."""
    if action == PROJECT_LOG_REMINDED_SOON:
        return f"⏰ Jalon « {subject.title} » pour le {_day(subject.due_on)}."
    if action == PROJECT_LOG_REMINDED_LATE:
        return (
            f"⚠️ Jalon « {subject.title} » dépassé (prévu le {_day(subject.due_on)}). "
            "On le coche ou on le décale ?"
        )
    if action == PROJECT_LOG_REMINDED_VALIDATION:
        return (
            f"🗳️ Validation attendue pour le {_day(subject.due_on)} : il manque votre réponse, "
            "avec les boutons de sa demande."
        )
    return (
        f"💤 Plus aucun message ici depuis {project.idle_days} jours ou plus. "
        "On continue, on met en pause ou on abandonne ?"
    )


def reminder_message(
    project: Project, action: str, subject, called: tuple[list[str], str | None]
) -> dict:
    """A reminder in a project's post, calling who it concerns.

    Args:
        project: The project.
        action: Which one (``PROJECT_LOG_REMINDED_*``).
        subject: The milestone or the validation it is about (None for an idle post).
        called: The Discord ids to call, and the admin role, called when there are none.

    Returns:
        The message (``content``, ``allowed_mentions`` of the people or the role called).
    """
    ids, admin_role_id = called
    if ids:
        mentions, allowed = " ".join(f"<@{user_id}>" for user_id in ids), {"users": ids}
    elif admin_role_id:
        mentions, allowed = f"<@&{admin_role_id}>", {"roles": [admin_role_id]}
    else:
        mentions, allowed = "", _NO_MENTION
    link = f"[Ouvrir dans QuestMaster]({project_url(project)})"
    content = f"{mentions} {_reminder_text(project, action, subject)}".strip() + f"\n{link}"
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
    """A validation's message in its project's post, as it is now.

    Args:
        validation: The validation, its answers loaded.

    Returns:
        Its ``embeds`` and ``components`` (the answers' buttons while it is open), with no
        mention allowed.
    """
    asked = f"<@{validation.asked_by_id}>" if validation.asked_by_id else FORMER_MEMBER_NAME
    if validation.closed_at is None:
        state = (
            f"**Réponses attendues pour le** {_day(validation.due_on)}. Une réponse se change tant "
            "que la validation est ouverte ; un commentaire s'ajoute depuis QuestMaster."
        )
    else:
        closer = f"<@{validation.closed_by_id}>" if validation.closed_by_id else FORMER_MEMBER_NAME
        state = f"**Close par** {closer}. **Conclusion :** {validation.conclusion}"
    link = f"[Ouvrir dans QuestMaster]({project_url(validation.project)})"
    embed = {
        "title": "Validation demandée",
        "description": clip(
            "\n\n".join(
                [validation.recap, _answers(validation), state, f"Demandée par {asked}", link]
            ),
            4000,
        ),
        "color": EMBED_COLOR_BLUE if validation.closed_at is None else EMBED_COLOR_DEFAULT,
    }
    buttons = [
        action_button(answer_custom_id(choice, validation.id), label, _ANSWER_STYLES[choice])
        for choice, label in PROJECT_ANSWER_LABELS.items()
    ]
    open_now = validation.closed_at is None
    return {
        "embeds": [embed],
        "components": [button_row(buttons)] if open_now else [],
        "allowed_mentions": _NO_MENTION,
    }

"""What Discord shows of a decision: its form, its message, its result.

People are written as mentions from their ids alone, and an embed's mentions notify nobody.
"""

from datetime import datetime

from config.constants import (
    DECISION_ABSTAIN,
    DECISION_ADOPTED,
    DECISION_AGAINST,
    DECISION_CANCELLED,
    DECISION_DETAIL_MAX_LENGTH,
    DECISION_FOR,
    DECISION_LINK_MAX_LENGTH,
    DECISION_MAX_DAYS,
    DECISION_MIN_HOURS,
    DECISION_MIN_VOTES,
    DECISION_NO_QUORUM,
    DECISION_REJECTED,
    DECISION_SIMPLE,
    DECISION_SUBJECT_MAX_LENGTH,
    DECISION_THREE_QUARTERS,
    DECISION_TWO_THIRDS,
    DECISION_UNANIMITY,
    DISCORD_BUTTON_STYLE_DANGER,
    DISCORD_BUTTON_STYLE_SECONDARY,
    DISCORD_BUTTON_STYLE_SUCCESS,
    EMBED_COLOR_BLUE,
    EMBED_COLOR_DEFAULT,
    EMBED_COLOR_GREEN,
    EMBED_COLOR_RED,
    EMBED_COLOR_YELLOW,
    FORMER_MEMBER_NAME,
)
from core.models import Decision, DecisionEdit
from core.utils.discord_components import action_button, button_row, labelled, text_input
from core.utils.timezone import to_local

#: Prefix of the ``custom_id`` of a decision's buttons and forms: ``decision:<action>:<id>``.
DECISION_PREFIX = "decision"
ACTION_NEW = "new"
ACTION_CLOSE = "close"
ACTION_CANCEL = "cancel"
#: The same, confirmed.
ACTION_CLOSE_YES = "close-yes"
ACTION_CANCEL_YES = "cancel-yes"
#: ``custom_id`` of the form's fields.
SUBJECT_INPUT = "subject"
DETAIL_INPUT = "detail"
LINK_INPUT = "link"
END_INPUT = "end"
END_FORMAT = "%d/%m/%Y %H:%M"

_CHOICES = {DECISION_FOR: "Pour", DECISION_AGAINST: "Contre", DECISION_ABSTAIN: "NSPP"}
_STYLES = {
    DECISION_FOR: DISCORD_BUTTON_STYLE_SUCCESS,
    DECISION_AGAINST: DISCORD_BUTTON_STYLE_DANGER,
    DECISION_ABSTAIN: DISCORD_BUTTON_STYLE_SECONDARY,
}
_OUTCOMES = {
    DECISION_ADOPTED: ("Décision actée", EMBED_COLOR_GREEN),
    DECISION_REJECTED: ("Décision rejetée", EMBED_COLOR_RED),
    DECISION_NO_QUORUM: ("Décision sans suite", EMBED_COLOR_YELLOW),
    DECISION_CANCELLED: ("Vote annulé", EMBED_COLOR_DEFAULT),
}

#: A decision's fields, as an edit names them.
_FIELDS = {
    "subject": "le sujet",
    "detail": "ce qui est décidé",
    "link": "le lien",
    "ends_at": "la fin du vote",
    "outcome": "le résultat",
}

#: What adopts a vote, in words: also a validation of an admins' project.
MAJORITY_WORDS = {
    DECISION_SIMPLE: "plus de la moitié des votes Pour ou Contre",
    DECISION_TWO_THIRDS: "au moins 2/3 des votes Pour ou Contre",
    DECISION_THREE_QUARTERS: "au moins 3/4 des votes Pour ou Contre",
    DECISION_UNANIMITY: "tous les votes Pour ou Contre",
}


def votes_words(count: int | None) -> str:
    """A vote's minimum of votes for or against, in words: also a validation's.

    Args:
        count: The minimum; the default when a vote kept none.

    Returns:
        « 3 votes », « 1 vote ».
    """
    count = count or DECISION_MIN_VOTES
    return f"{count} vote{'s' if count > 1 else ''}"


def _custom_id(action: str, decision_id: int) -> str:
    return f"{DECISION_PREFIX}:{action}:{decision_id}"


def _moment(value: datetime) -> str:
    """An instant in the reader's own time zone, and how far it is."""
    stamp = int(value.timestamp())
    return f"<t:{stamp}:f> (<t:{stamp}:R>)"


def _tally(decision: Decision) -> str:
    """A line for each choice: how many votes, and whose."""
    lines = []
    for choice, label in _CHOICES.items():
        voters = [
            f"<@{vote.user_id}>" if vote.user_id else FORMER_MEMBER_NAME
            for vote in decision.votes
            if vote.choice == choice
        ]
        names = f" : {', '.join(voters)}" if voters else ""
        lines.append(f"**{label} ({len(voters)})**{names}")
    return "\n".join(lines)


def _state(decision: Decision) -> str:
    if decision.outcome is None:
        early = ", ou dès que tous les admins ont voté" if decision.closes_early else ""
        return (
            f"**Fin du vote :** {_moment(decision.ends_at)}{early}\n"
            f"**Actée si** Pour réunit {MAJORITY_WORDS[decision.majority]}, "
            f"avec {votes_words(decision.min_votes)} au minimum."
        )
    label, _color = _OUTCOMES[decision.outcome]
    return f"**{label}** {_moment(decision.closed_at)}"


def _person(user_id: str | None) -> str:
    return f"<@{user_id}>" if user_id else FORMER_MEMBER_NAME


def _edited(edit: DecisionEdit) -> str:
    """Who edited a decision, when, and why if they said."""
    why = f" : {edit.reason}" if edit.reason else ""
    stamp = int(edit.created_at.timestamp())
    return f"**Modifiée par** {_person(edit.user_id)} <t:{stamp}:f>{why}"


def _last_edit(decision: Decision) -> str:
    """The latest edit of a decision, and how many there were."""
    if not decision.edits:
        return ""
    more = len(decision.edits) - 1
    others = f"\n({more} autre{'s' if more > 1 else ''} avant, sur QuestMaster)" if more else ""
    return _edited(decision.edits[-1]) + others


def _buttons(decision: Decision) -> list[dict]:
    """The open decision's buttons: the votes, then what its author alone may do."""
    votes = [
        action_button(_custom_id(choice, decision.id), label, _STYLES[choice])
        for choice, label in _CHOICES.items()
    ]
    own = [
        action_button(_custom_id(ACTION_CLOSE, decision.id), "Clore maintenant"),
        action_button(_custom_id(ACTION_CANCEL, decision.id), "Annuler le vote"),
    ]
    return [button_row(votes), button_row(own)]


def decision_message(decision: Decision) -> dict:
    """A decision's message, as it is now.

    Args:
        decision: The decision.

    Returns:
        Its ``embeds`` and ``components`` (no button once closed).
    """
    link = f"[Voir le message]({decision.link})" if decision.link else ""
    blocks = [
        decision.detail,
        link,
        _tally(decision),
        _state(decision),
        f"Proposée par {_person(decision.created_by_id)}",
        _last_edit(decision),
    ]
    embed = {
        "title": decision.subject,
        "description": "\n\n".join(block for block in blocks if block),
        "color": _OUTCOMES[decision.outcome][1] if decision.outcome else EMBED_COLOR_BLUE,
    }
    return {"embeds": [embed], "components": [] if decision.outcome else _buttons(decision)}


def result_message(decision: Decision) -> dict:
    """The answer to a decision's message once the vote is over.

    Args:
        decision: A closed decision.

    Returns:
        Its ``embeds``: the outcome and the counts.
    """
    label, color = _OUTCOMES[decision.outcome]
    lines = [_tally(decision)]
    if decision.outcome == DECISION_NO_QUORUM:
        lines.append(f"Il faut au moins {votes_words(decision.min_votes)} Pour ou Contre.")
    embed = {
        "title": f"{label} : {decision.subject}",
        "description": "\n\n".join(lines),
        "color": color,
    }
    return {"embeds": [embed]}


def edit_message(decision: Decision, edit: DecisionEdit) -> dict:
    """The answer to a decision's message once an edit cleared its votes or changed its outcome.

    The result is the one the edit left, not the decision's as it is when the outbox sends it: a
    later correction has its own answer. The tally is shown only while it is still that result's.

    Args:
        decision: The decision.
        edit: The edit.

    Returns:
        Its ``embeds``.
    """
    fields = [_FIELDS[change["field"]] for change in edit.changes if change["field"] in _FIELDS]
    changed = f"Modifié : {', '.join(fields)}." if fields else ""
    outcome = next((c for c in edit.changes if c["field"] == "outcome"), None)
    if edit.reset_votes:
        title, color = f"Décision modifiée : {decision.subject}", EMBED_COLOR_BLUE
        lines = ["**Les votes sont remis à zéro : votez à nouveau.**", changed]
    else:
        after = outcome["after"] if outcome else decision.outcome
        label, color = _OUTCOMES[after]
        title = f"Résultat corrigé : {decision.subject}"
        old = _OUTCOMES[outcome["before"]][0] if outcome and outcome["before"] else "Aucun"
        tally = _tally(decision) if decision.outcome == after else ""
        lines = [f"{old} → **{label}**", tally, changed]
    lines.append(_edited(edit))
    return {
        "embeds": [
            {"title": title, "description": "\n\n".join(filter(None, lines)), "color": color}
        ]
    }


def new_modal(ends_at: datetime) -> dict:
    """The form asking for a decision.

    Args:
        ends_at: The end to propose.

    Returns:
        The modal.
    """
    end = to_local(ends_at).strftime(END_FORMAT)
    subject = text_input(SUBJECT_INPUT, DECISION_SUBJECT_MAX_LENGTH, short=True, required=True)
    detail = text_input(DETAIL_INPUT, DECISION_DETAIL_MAX_LENGTH, required=True)
    link = text_input(LINK_INPUT, DECISION_LINK_MAX_LENGTH, short=True)
    end_field = text_input(END_INPUT, len(end), end, short=True, required=True)
    return {
        "custom_id": _custom_id(ACTION_NEW, 0),
        "title": "Demander une décision",
        "components": [
            labelled("Sujet", subject),
            labelled("Ce qui est décidé si c'est acté", detail),
            labelled("Lien du message (facultatif)", link),
            labelled(
                f"Fin du vote (entre {DECISION_MIN_HOURS} h et {DECISION_MAX_DAYS} jours)",
                end_field,
            ),
        ],
    }


def confirm_buttons(action: str, decision_id: int) -> list[dict]:
    """The button confirming that the author closes or cancels their decision.

    Args:
        action: ``ACTION_CLOSE`` or ``ACTION_CANCEL``.
        decision_id: The decision.

    Returns:
        A Discord ``components`` list.
    """
    confirmed, label = (
        (ACTION_CLOSE_YES, "Oui, clore le vote")
        if action == ACTION_CLOSE
        else (ACTION_CANCEL_YES, "Oui, annuler le vote")
    )
    button = action_button(_custom_id(confirmed, decision_id), label, DISCORD_BUTTON_STYLE_DANGER)
    return [button_row([button])]

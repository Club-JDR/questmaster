"""The admins' decisions on Discord: ``/decision``, its form, and the buttons of its message.

Answered inline, as the tasks' buttons are (``todo_interaction``): the admin role is checked on
each interaction from the roles Discord signs, without a call to Discord.
"""

import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from config.constants import (
    DECISION_CHOICES,
    DECISION_DEFAULT_DAYS,
    DECISION_DETAIL_MAX_LENGTH,
    DECISION_MAX_DAYS,
    DECISION_MIN_HOURS,
    DECISION_SUBJECT_MAX_LENGTH,
)
from core.exceptions import NotFoundError, UnauthorizedError, ValidationError
from core.services.decision import DecisionDraft, DecisionService
from core.services.interaction_actor import interaction_actor_id, is_admin_interaction
from core.services.user import UserService
from core.utils.decision_message import (
    ACTION_CANCEL,
    ACTION_CANCEL_YES,
    ACTION_CLOSE,
    ACTION_CLOSE_YES,
    ACTION_NEW,
    DECISION_PREFIX,
    DETAIL_INPUT,
    END_FORMAT,
    END_INPUT,
    LINK_INPUT,
    SUBJECT_INPUT,
    confirm_buttons,
    decision_message,
    new_modal,
)
from core.utils.discord_interaction import (
    APPLICATION_COMMAND,
    MESSAGE_COMPONENT,
    MODAL_SUBMIT,
    form_text,
    modal_answer,
    private_answer,
    update_answer,
)
from core.utils.timezone import now_utc, to_utc

logger = logging.getLogger(__name__)

#: Name of the slash command, registered by ``qm/cli.py``.
DECISION_COMMAND = "decision"

# User-facing strings (French: the services' messages never reach Discord)
MSG_NOT_ADMIN = "Seul·es les admins peuvent demander une décision et voter."
MSG_NO_CHANNEL = (
    "Le salon des décisions n'est pas réglé (Administration › Paramètres) : rien n'a été posté."
)
MSG_GONE = "Cette décision n'existe plus."
MSG_CLOSED = "Le vote est terminé : rien n'a changé."
MSG_NOT_AUTHOR = "Seule la personne qui a demandé la décision peut clore ou annuler le vote."
MSG_UNKNOWN = "Action inconnue."
MSG_REFUSED = "Une erreur est survenue : rien n'a été enregistré."
MSG_CONFIRM_CLOSE = "Clore le vote maintenant ? Le résultat sera calculé avec les votes actuels."
MSG_CONFIRM_CANCEL = "Annuler le vote ? Aucune décision ne sera prise."
MSG_DONE_CLOSE = "Vote clos : le résultat arrive dans quelques secondes."
MSG_DONE_CANCEL = "Vote annulé."
_FIELD_MESSAGES = {
    "subject": f"Il faut un sujet de {DECISION_SUBJECT_MAX_LENGTH} caractères au maximum.",
    "detail": f"Dites ce qui est décidé, en {DECISION_DETAIL_MAX_LENGTH} caractères au maximum.",
    "link": "Le lien doit être une adresse https://.",
    "ends_at": (
        f"La fin du vote doit s'écrire JJ/MM/AAAA HH:MM, entre {DECISION_MIN_HOURS} heures et "
        f"{DECISION_MAX_DAYS} jours après maintenant."
    ),
}


def _refused_form(field: str | None, detail: str | None) -> dict:
    """Why a form is refused, with its longest text: Discord does not keep it."""
    why = _FIELD_MESSAGES.get(field or "", MSG_REFUSED)
    lines = [f"{why} Rien n'a été posté, relancez `/decision`."]
    if detail:
        lines.append(f"Votre texte, à recopier :\n{detail[:DECISION_DETAIL_MAX_LENGTH]}")
    return private_answer("\n\n".join(lines))


class DecisionInteractionService:
    """Answer ``/decision``, its form and the clicks on a decision's message."""

    def __init__(self, decision_service=None, user_service=None):
        self.decisions = decision_service or DecisionService()
        self.users = user_service or UserService()

    @staticmethod
    def handles(payload: dict) -> bool:
        """Whether an interaction is about the decisions.

        Args:
            payload: The interaction from Discord.

        Returns:
            True for one this service answers.
        """
        data = payload.get("data") or {}
        if payload.get("type") == APPLICATION_COMMAND:
            return data.get("name") == DECISION_COMMAND
        custom_id = data.get("custom_id") or ""
        return payload.get("type") in (MESSAGE_COMPONENT, MODAL_SUBMIT) and custom_id.startswith(
            f"{DECISION_PREFIX}:"
        )

    def handle(self, payload: dict) -> dict:
        """Do what the command, its form or a click asks.

        Args:
            payload: The (signature-checked) interaction from Discord.

        Returns:
            The interaction response.
        """
        if not is_admin_interaction(payload):
            return private_answer(MSG_NOT_ADMIN)
        if payload["type"] == APPLICATION_COMMAND:
            return self._ask()
        _, action, target = payload["data"]["custom_id"].split(":", 2)
        if payload["type"] == MODAL_SUBMIT:
            return self._create(payload) if action == ACTION_NEW else private_answer(MSG_UNKNOWN)
        try:
            return self._click(action, int(target), interaction_actor_id(self.users, payload))
        except NotFoundError:
            return private_answer(MSG_GONE)
        except UnauthorizedError:
            return private_answer(MSG_NOT_AUTHOR)
        except ValidationError as exc:
            return private_answer(MSG_CLOSED if exc.code == "DECISION_CLOSED" else MSG_REFUSED)

    def _ask(self) -> dict:
        """Show the form, unless there is nowhere to post."""
        if self.decisions.channel_id() is None:
            return private_answer(MSG_NO_CHANNEL)
        return modal_answer(new_modal(now_utc() + timedelta(days=DECISION_DEFAULT_DAYS)))

    def _create(self, payload: dict) -> dict:
        detail = form_text(payload, DETAIL_INPUT)
        try:
            typed = (form_text(payload, END_INPUT) or "").strip()
            ends_at = to_utc(datetime.strptime(typed, END_FORMAT))
        except ValueError, OverflowError:
            return _refused_form("ends_at", detail)
        draft = DecisionDraft(
            subject=form_text(payload, SUBJECT_INPUT),
            detail=detail,
            ends_at=ends_at,
            link=form_text(payload, LINK_INPUT),
        )
        try:
            self.decisions.create(draft, interaction_actor_id(self.users, payload))
        except ValidationError as exc:
            if exc.code == "DECISIONS_NO_CHANNEL":
                return private_answer(MSG_NO_CHANNEL)
            return _refused_form(exc.field, detail)
        return private_answer(
            f"Décision demandée : elle arrive dans <#{self.decisions.channel_id()}>."
        )

    def _click(self, action: str, decision_id: int, user_id: str) -> dict:
        if action in DECISION_CHOICES:
            decision = self.decisions.vote(decision_id, user_id, action)
            return update_answer(decision_message(decision))
        questions = {ACTION_CLOSE: MSG_CONFIRM_CLOSE, ACTION_CANCEL: MSG_CONFIRM_CANCEL}
        if action in questions:
            self.decisions.check_author(decision_id, user_id)
            return private_answer(questions[action], confirm_buttons(action, decision_id))
        confirmed: dict[str, tuple[Callable, str]] = {
            ACTION_CLOSE_YES: (self.decisions.close, MSG_DONE_CLOSE),
            ACTION_CANCEL_YES: (self.decisions.cancel, MSG_DONE_CANCEL),
        }
        if action not in confirmed:
            return private_answer(MSG_UNKNOWN)
        act, done = confirmed[action]
        act(decision_id, user_id)
        # The private question itself: the outbox updates the decision's message.
        return update_answer({"content": done, "components": []})

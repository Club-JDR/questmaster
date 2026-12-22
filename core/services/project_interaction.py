"""The admins' projects on Discord: ``/projet``, its forms, and the buttons of a request.

Run in a post of the projects' forum, ``/projet`` brings that post into QuestMaster (the posts
from before it are imported so); anywhere else, it starts a project whose post the bot opens.
A request's buttons record the clicker's answer and show the message as it now is; the
objection's first asks its reason in a form, then does the same.

Answered inline, as the tasks' and the decisions' are: the admin role is checked on each
interaction from the roles Discord signs, without a call to Discord.
"""

import logging

from config.constants import PROJECT_ANSWERS, PROJECT_OBJECTION
from core.exceptions import NotFoundError, ProjectStateError, ValidationError
from core.services.interaction_actor import interaction_actor_id, is_admin_interaction
from core.services.project import ProjectDraft, ProjectService
from core.services.project_validation import ProjectValidationService, ValidationAnswer
from core.services.user import UserService
from core.utils.discord_interaction import (
    APPLICATION_COMMAND,
    MESSAGE_COMPONENT,
    MODAL_SUBMIT,
    form_text,
    form_values,
    modal_answer,
    parse_day,
    private_answer,
    update_answer,
)
from core.utils.project_message import ANSWER_ACTION, project_url, validation_message
from core.utils.project_modal import (
    ACTION_IMPORT,
    ACTION_NEW,
    ACTION_OBJECTION,
    DUE_INPUT,
    KIND_INPUT,
    LEAD_INPUT,
    LEAD_ME,
    OPENING_INPUT,
    PROJECT_PREFIX,
    REASON_INPUT,
    TITLE_INPUT,
    import_modal,
    new_modal,
    objection_modal,
)

logger = logging.getLogger(__name__)

#: Name of the slash command, registered by ``qm/cli.py``.
PROJECT_COMMAND = "projet"

# User-facing strings (French: the services' messages never reach Discord)
MSG_NOT_ADMIN = "Seul·es les admins peuvent suivre un projet."
MSG_NO_FORUM = (
    "Le forum des projets n'est pas réglé (Administration › Paramètres) : rien n'a été fait."
)
MSG_NO_KIND = "Aucun type de projet : ajoutez-en un sur la page des projets de QuestMaster."
MSG_UNKNOWN = "Action inconnue."
MSG_BAD_DAY = "Échéance illisible : il faut JJ/MM/AAAA. Rien n'a été fait, relancez `/projet`."
MSG_REFUSED = "Il faut un titre et un type. Rien n'a été fait, relancez `/projet`."
MSG_GONE_KIND = "Ce type de projet n'existe plus. Rien n'a été fait, relancez `/projet`."
MSG_VALIDATION_GONE = "Cette demande n'existe plus."
MSG_VALIDATION_CLOSED = "La demande est close : votre réponse n'a pas été enregistrée."
MSG_NO_REASON = "Une objection dit sa raison : votre réponse n'a pas été enregistrée."
MSG_PROJECT_ENDED = "Le projet est terminé ou abandonné : votre réponse n'a pas été enregistrée."


def _known(project) -> dict:
    return private_answer(f"Ce post est déjà [un projet suivi]({project_url(project)}).")


class ProjectInteractionService:
    """Answer ``/projet`` and the forms it opens."""

    def __init__(self, project_service=None, user_service=None, validation_service=None):
        self.projects = project_service or ProjectService()
        self.users = user_service or UserService()
        self.validations = validation_service or ProjectValidationService()

    @staticmethod
    def handles(payload: dict) -> bool:
        """Whether an interaction is about the projects.

        Args:
            payload: The interaction from Discord.

        Returns:
            True for one this service answers.
        """
        data = payload.get("data") or {}
        if payload.get("type") == APPLICATION_COMMAND:
            return data.get("name") == PROJECT_COMMAND
        custom_id = data.get("custom_id") or ""
        return payload.get("type") in (MESSAGE_COMPONENT, MODAL_SUBMIT) and custom_id.startswith(
            f"{PROJECT_PREFIX}:"
        )

    def handle(self, payload: dict) -> dict:
        """Open the form ``/projet`` asks for, or do what a sent one says.

        Args:
            payload: The (signature-checked) interaction from Discord.

        Returns:
            The interaction response.
        """
        if not is_admin_interaction(payload):
            return private_answer(MSG_NOT_ADMIN)
        if payload["type"] == MESSAGE_COMPONENT:
            return self._answer(payload)
        custom_id = payload["data"].get("custom_id") or ""
        if custom_id.startswith(f"{PROJECT_PREFIX}:{ACTION_OBJECTION}:"):
            return self._object(payload)
        forum_id = self.projects.forum_id()
        if not forum_id:
            return private_answer(MSG_NO_FORUM)
        if payload["type"] == APPLICATION_COMMAND:
            return self._ask(payload, forum_id)
        _, action, post_id = payload["data"]["custom_id"].split(":", 2)
        if action not in (ACTION_NEW, ACTION_IMPORT):
            return private_answer(MSG_UNKNOWN)
        return self._create(payload, post_id if action == ACTION_IMPORT else None)

    def _answer(self, payload: dict) -> dict:
        """Record the answer a request's button gives, the comment kept; the objection's asks
        its reason first."""
        _, action, target = payload["data"]["custom_id"].split(":", 2)
        kind, _, choice = action.partition("-")
        if kind != ANSWER_ACTION or choice not in PROJECT_ANSWERS:
            return private_answer(MSG_UNKNOWN)
        if choice == PROJECT_OBJECTION:
            return modal_answer(objection_modal(int(target)))
        return self._record(payload, int(target), ValidationAnswer(choice, keep_comment=True))

    def _object(self, payload: dict) -> dict:
        """Record the objection a sent form gives, with its reason."""
        target = payload["data"]["custom_id"].rsplit(":", 1)[1]
        given = ValidationAnswer(PROJECT_OBJECTION, form_text(payload, REASON_INPUT))
        return self._record(payload, int(target), given)

    def _record(self, payload: dict, validation_id: int, given: ValidationAnswer) -> dict:
        """Record an answer, and show the request's message as it now is."""
        try:
            validation = self.validations.answer(
                validation_id, interaction_actor_id(self.users, payload), given
            )
        except NotFoundError:
            return private_answer(MSG_VALIDATION_GONE)
        except ProjectStateError as exc:
            closed = exc.code == "PROJECT_VALIDATION_CLOSED"
            return private_answer(MSG_VALIDATION_CLOSED if closed else MSG_PROJECT_ENDED)
        except ValidationError:
            return private_answer(MSG_NO_REASON)
        message = validation_message(validation)
        return update_answer({"embeds": message["embeds"], "components": message["components"]})

    def _ask(self, payload: dict, forum_id: str) -> dict:
        """The form of the post it is run in, if one of the forum's, else of a new project."""
        kinds = self.projects.list_kinds()
        if not kinds:
            return private_answer(MSG_NO_KIND)
        channel = payload.get("channel") or {}
        post_id = str(payload.get("channel_id") or channel.get("id") or "")
        if channel.get("parent_id") != forum_id:
            return modal_answer(new_modal(kinds))
        known = self.projects.by_post(post_id)
        if known:
            return _known(known)
        return modal_answer(import_modal(post_id, channel.get("name") or "", kinds))

    def _create(self, payload: dict, post_id: str | None) -> dict:
        """Start the project a sent form describes."""
        actor_id = interaction_actor_id(self.users, payload)
        try:
            kind_id = int(next(iter(form_values(payload, KIND_INPUT)), "0")) or None
            draft = ProjectDraft(
                title=form_text(payload, TITLE_INPUT),
                kind_id=kind_id,
                due_on=parse_day(form_text(payload, DUE_INPUT)),
                opening=form_text(payload, OPENING_INPUT),
                lead_id=actor_id if LEAD_ME in form_values(payload, LEAD_INPUT) else None,
                post=post_id,
            )
        except ValueError:
            return private_answer(MSG_BAD_DAY)
        try:
            project = self.projects.create(draft, actor_id)
        except ProjectStateError as exc:
            if exc.code == "PROJECT_POST_KNOWN":
                return _known(self.projects.get(exc.details["id"]))
            return private_answer(MSG_NO_FORUM)
        except NotFoundError:
            return private_answer(MSG_GONE_KIND)
        except ValidationError as exc:
            logger.warning(f"/projet refused: {exc}")
            return private_answer(MSG_REFUSED)
        where = "Ce post est suivi" if post_id else "Le bot ouvre son post dans le forum"
        return private_answer(f"Projet créé : [{project.title}]({project_url(project)}). {where}.")

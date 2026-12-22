"""Discord HTTP-interactions endpoint (commands, buttons and forms).

Discord signs each interaction with the application's Ed25519 key and POSTs
it here. The signature is the authentication: no OAuth, JWT, or session is
involved. Read-only commands answer inline; mutating commands return a
deferred ack and follow up from a background thread, and so do the button ending
a campaign's pause and the sent form of « Accueillir » on a message (which opens inline). The buttons and forms of the admins' tasks and decisions answer inline,
and so do « Ajouter à la todo » on a message, ``/decision`` and ``/projet``, which open a form,
and the help centre's ``/aide`` and « Réponse », and the rules' « Détail » and the articles
offered while ``/avertir``'s ``article`` is typed, which only read.
"""

import logging

from flask import Blueprint, current_app, jsonify, request

from core.extensions import db
from core.services.decision_interaction import DecisionInteractionService
from core.services.discord_command import DiscordCommandService
from core.services.help_interaction import HelpInteractionService
from core.services.project_interaction import ProjectInteractionService
from core.services.rules_interaction import RulesInteractionService
from core.services.todo_interaction import TodoInteractionService
from core.services.welcome_interaction import WelcomeInteractionService
from core.utils.discord_interaction import (
    AUTOCOMPLETE,
    MODAL_SUBMIT,
    choices_answer,
    private_answer,
)

logger = logging.getLogger(__name__)
discord_bp = Blueprint("discord_interactions", __name__)

# Discord interaction request/response type enums
PING = 1
APPLICATION_COMMAND = 2
MESSAGE_COMPONENT = 3
PONG = 1
CHANNEL_MESSAGE = 4
DEFERRED_CHANNEL_MESSAGE = 5
EPHEMERAL = 64
MSG_INLINE_FAILED = "Une erreur est survenue, réessayez dans un instant."

command_service = DiscordCommandService()
#: Who answers inline, buttons and forms included.
inline_services = (
    TodoInteractionService(),
    DecisionInteractionService(),
    ProjectInteractionService(),
    HelpInteractionService(),
    RulesInteractionService(),
    WelcomeInteractionService(),
)


def _verify_signature() -> bool:
    """Verify the Ed25519 signature of the raw request body.

    Verification runs on ``request.data`` (the exact raw bytes) before any
    JSON parsing — re-serializing the parsed body would break it.

    Returns:
        True if the signature matches the configured DISCORD_PUBLIC_KEY.
    """
    from nacl.exceptions import BadSignatureError
    from nacl.signing import VerifyKey

    signature = request.headers.get("X-Signature-Ed25519", "")
    timestamp = request.headers.get("X-Signature-Timestamp", "")
    public_key = current_app.config.get("DISCORD_PUBLIC_KEY")
    if not (signature and timestamp and public_key):
        return False
    try:
        VerifyKey(bytes.fromhex(public_key)).verify(
            timestamp.encode() + request.data, bytes.fromhex(signature)
        )
        return True
    except BadSignatureError, ValueError:
        return False


def _answer_inline(service, payload: dict) -> dict:
    """A service's inline answer, or a message only the sender sees if it fails.

    Args:
        service: The service that handles the interaction.
        payload: The interaction from Discord.

    Returns:
        The interaction response.
    """
    try:
        return service.handle(payload)
    except Exception:  # noqa: BLE001 — Discord's boundary: any failure gets a readable answer
        db.session.rollback()
        logger.exception(f"Discord interaction failed in {type(service).__name__}")
        if payload.get("type") == AUTOCOMPLETE:
            return choices_answer([])
        return private_answer(MSG_INLINE_FAILED)


def _defer(payload: dict):
    """Run a command in the background; Discord shows its sender a waiting reply."""
    command_service.dispatch_async(current_app._get_current_object(), payload)
    return jsonify({"type": DEFERRED_CHANNEL_MESSAGE, "data": {"flags": EPHEMERAL}})


@discord_bp.route("/discord/interactions", methods=["POST"])
def interactions():
    """Receive and dispatch a Discord interaction.

    Returns:
        JSON interaction response: PONG for the handshake, an inline message
        for read-only commands, a deferred ephemeral ack for mutating ones and the
        resume button and the welcome form, or what a task's or a decision's button or form
        leads to.
    """
    if not _verify_signature():
        return "invalid request signature", 401

    payload = request.get_json(silent=True) or {}
    interaction_type = payload.get("type")

    if interaction_type == PING:
        return jsonify({"type": PONG})

    for service in inline_services:
        if service.handles(payload):
            return jsonify(_answer_inline(service, payload))

    if interaction_type == APPLICATION_COMMAND:
        if command_service.is_inline(payload):
            content = command_service.handle_inline(payload)
            return jsonify(
                {"type": CHANNEL_MESSAGE, "data": {"content": content, "flags": EPHEMERAL}}
            )
        return _defer(payload)

    if interaction_type == MESSAGE_COMPONENT and command_service.is_button(payload):
        return _defer(payload)

    if interaction_type == MODAL_SUBMIT and command_service.is_form(payload):
        return _defer(payload)

    return jsonify({"type": PONG})

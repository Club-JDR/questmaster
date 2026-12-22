"""The form « Accueillir » opens from a member's message: who, and their age bracket."""

from config.constants import (
    AGE_BRACKET_LABELS,
    AGE_BRACKETS_WELCOME,
    DISCORD_COMPONENT_STRING_SELECT,
    DISCORD_COMPONENT_USER_SELECT,
)
from core.utils.discord_components import labelled

#: Name of the message command (the Apps menu of a message), registered by ``qm/cli.py``.
WELCOME_COMMAND = "Accueillir"
#: ``custom_id`` of the form; its sending runs ``/accueillir``.
WELCOME_FORM_ID = "accueillir"
#: ``custom_id`` of its fields, named as ``/accueillir``'s options.
MEMBER_INPUT = "membre"
BRACKET_INPUT = "tranche"


def welcome_modal(member_id: str) -> dict:
    """The form welcoming the author of a message, their bracket to pick.

    Args:
        member_id: The message's author, offered as the member (who can be changed).

    Returns:
        The modal.
    """
    member = {
        "type": DISCORD_COMPONENT_USER_SELECT,
        "custom_id": MEMBER_INPUT,
        "required": True,
        "min_values": 1,
        "max_values": 1,
        "default_values": [{"id": member_id, "type": "user"}],
    }
    bracket = {
        "type": DISCORD_COMPONENT_STRING_SELECT,
        "custom_id": BRACKET_INPUT,
        "required": True,
        "min_values": 1,
        "max_values": 1,
        "options": [
            {"value": key, "label": AGE_BRACKET_LABELS[key]} for key in AGE_BRACKETS_WELCOME
        ],
    }
    return {
        "custom_id": WELCOME_FORM_ID,
        "title": "Accueillir un membre",
        "components": [
            labelled("Membre", member),
            labelled("Tranche d'âge, d'après sa présentation", bracket),
        ],
    }

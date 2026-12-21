"""The forms ``/projet`` opens on Discord: a new project, or the post it is run in brought in."""

from config.constants import (
    DISCORD_COMPONENT_CHECKBOX_GROUP,
    DISCORD_COMPONENT_STRING_SELECT,
    DISCORD_NAME_MAX,
    PROJECT_OPENING_MAX_LENGTH,
    PROJECT_TITLE_MAX_LENGTH,
)
from core.models import ProjectKind
from core.utils.discord_components import clip, labelled, text_input

#: Prefix of the ``custom_id`` of the forms: ``projet:<action>:<post id, or 0>``.
PROJECT_PREFIX = "projet"
ACTION_NEW = "new"
ACTION_IMPORT = "import"
#: ``custom_id`` of the forms' fields.
TITLE_INPUT = "title"
KIND_INPUT = "kind"
OPENING_INPUT = "opening"
DUE_INPUT = "due"
LEAD_INPUT = "lead"
#: The value of « Je le porte ».
LEAD_ME = "me"
#: Discord caps a list at 25 options.
_OPTIONS_MAX = 25


def _kinds(kinds: list[ProjectKind]) -> dict:
    return {
        "type": DISCORD_COMPONENT_STRING_SELECT,
        "custom_id": KIND_INPUT,
        "required": True,
        "min_values": 1,
        "max_values": 1,
        "options": [
            {"value": str(kind.id), "label": clip(kind.name, DISCORD_NAME_MAX)}
            for kind in kinds[:_OPTIONS_MAX]
        ],
    }


def _lead() -> dict:
    return {
        "type": DISCORD_COMPONENT_CHECKBOX_GROUP,
        "custom_id": LEAD_INPUT,
        "required": False,
        "min_values": 0,
        "max_values": 1,
        "options": [{"value": LEAD_ME, "label": "Je le porte"}],
    }


def new_modal(kinds: list[ProjectKind]) -> dict:
    """The form of a new project, whose post the bot opens.

    Args:
        kinds: The types to pick from.

    Returns:
        The modal.
    """
    return {
        "custom_id": f"{PROJECT_PREFIX}:{ACTION_NEW}:0",
        "title": "Nouveau projet",
        "components": [
            labelled(
                "Titre, celui du post",
                text_input(TITLE_INPUT, PROJECT_TITLE_MAX_LENGTH, short=True, required=True),
            ),
            labelled("Type", _kinds(kinds)),
            labelled(
                "Premier message du post (facultatif)",
                text_input(OPENING_INPUT, PROJECT_OPENING_MAX_LENGTH),
            ),
            labelled("Échéance (JJ/MM/AAAA, facultatif)", text_input(DUE_INPUT, 10, short=True)),
            labelled("Qui le porte ?", _lead()),
        ],
    }


def import_modal(post_id: str, name: str, kinds: list[ProjectKind]) -> dict:
    """The form bringing into QuestMaster the post ``/projet`` is run in.

    Args:
        post_id: The post.
        name: Its title, offered as the project's.
        kinds: The types to pick from.

    Returns:
        The modal.
    """
    return {
        "custom_id": f"{PROJECT_PREFIX}:{ACTION_IMPORT}:{post_id}",
        "title": "Suivre ce post comme un projet",
        "components": [
            labelled(
                "Titre, celui du post",
                text_input(TITLE_INPUT, PROJECT_TITLE_MAX_LENGTH, name, short=True, required=True),
            ),
            labelled("Type", _kinds(kinds)),
            labelled("Échéance (JJ/MM/AAAA, facultatif)", text_input(DUE_INPUT, 10, short=True)),
            labelled("Qui le porte ?", _lead()),
        ],
    }

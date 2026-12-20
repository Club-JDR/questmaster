"""Helpers for Discord components: the buttons of messages, the fields of forms.

Admins' messages only take **link-style** buttons: a label and a URL that opens
when clicked (Discord button style 5), with no interaction to handle. A click on an
**action** button (a campaign's pause, the admins' tasks and decisions) comes back, signed, to
``/discord/interactions`` with its ``custom_id``.
"""

# Third-party / local imports
from config.constants import (
    DISCORD_BUTTON_LABEL_MAX,
    DISCORD_BUTTON_STYLE_LINK,
    DISCORD_BUTTON_STYLE_SECONDARY,
    DISCORD_BUTTON_STYLE_SUCCESS,
    DISCORD_COMPONENT_ACTION_ROW,
    DISCORD_COMPONENT_BUTTON,
    DISCORD_COMPONENT_LABEL,
    DISCORD_COMPONENT_TEXT_INPUT,
    DISCORD_MAX_BUTTONS_PER_ROW,
    DISCORD_RESUME_BUTTON_ID,
)
from core.exceptions import ValidationError

_TEXT_STYLE_SHORT = 1
_TEXT_STYLE_PARAGRAPH = 2
#: A label takes 45 characters.
_LABEL_LENGTH = 45


def clip(text: str, length: int) -> str:
    """Cut a text too long for Discord, an ellipsis at its end.

    Args:
        text: The text.
        length: Characters allowed.

    Returns:
        The text, cut if needed.
    """
    return text if len(text) <= length else text[: length - 1] + "…"


def labelled(label: str, component: dict) -> dict:
    """A form's field under its label.

    Args:
        label: The label, cut to what Discord allows.
        component: The field.

    Returns:
        The component.
    """
    return {
        "type": DISCORD_COMPONENT_LABEL,
        "label": clip(label, _LABEL_LENGTH),
        "component": component,
    }


def text_input(
    custom_id: str, length: int, value: str = "", *, short: bool = False, required: bool = False
) -> dict:
    """A form's text field.

    Args:
        custom_id: Its id.
        length: Characters allowed.
        value: What it holds at first.
        short: A single line.
        required: Whether the form needs it.

    Returns:
        The component.
    """
    field = {
        "type": DISCORD_COMPONENT_TEXT_INPUT,
        "custom_id": custom_id,
        "style": _TEXT_STYLE_SHORT if short else _TEXT_STYLE_PARAGRAPH,
        "max_length": length,
        "required": required,
    }
    return {**field, "value": clip(value, length)} if value else field


def action_button(custom_id: str, label: str, style: int = DISCORD_BUTTON_STYLE_SECONDARY) -> dict:
    """A button whose click comes back to QuestMaster.

    Args:
        custom_id: What the click sends back.
        label: Its text.
        style: One of ``DISCORD_BUTTON_STYLE_*``.

    Returns:
        The component.
    """
    return {
        "type": DISCORD_COMPONENT_BUTTON,
        "style": style,
        "label": label,
        "custom_id": custom_id,
    }


def button_row(buttons: list[dict]) -> dict:
    """A message's row of buttons.

    Args:
        buttons: Five at most.

    Returns:
        The component.
    """
    return {"type": DISCORD_COMPONENT_ACTION_ROW, "components": buttons}


def clean_link_buttons(buttons: list[dict]) -> list[dict]:
    """Validate and normalise a list of link-button definitions.

    Empty rows (no label and no URL) are dropped so a partially-filled form does
    not raise; the remaining rows are validated.

    Args:
        buttons: Raw button dicts, each with ``label`` and ``url`` keys.

    Returns:
        A list of cleaned ``{"label", "url"}`` dicts (at most
        :data:`DISCORD_MAX_BUTTONS_PER_ROW`).

    Raises:
        ValidationError: If a button is missing its label or URL, the URL is not an
            http(s) link, a label exceeds the Discord limit, or there are too many
            buttons.
    """
    cleaned: list[dict] = []
    for button in buttons:
        label = (button.get("label") or "").strip()
        url = (button.get("url") or "").strip()
        if not label and not url:
            continue
        if not label:
            raise ValidationError("A button must have a label.", field="button_label")
        if not url:
            raise ValidationError("A button must have a URL.", field="button_url")
        if not url.startswith(("http://", "https://")):
            raise ValidationError(
                "A button URL must start with http:// or https://.", field="button_url"
            )
        if len(label) > DISCORD_BUTTON_LABEL_MAX:
            raise ValidationError(
                f"A button label must be at most {DISCORD_BUTTON_LABEL_MAX} characters.",
                field="button_label",
            )
        cleaned.append({"label": label, "url": url})

    if len(cleaned) > DISCORD_MAX_BUTTONS_PER_ROW:
        raise ValidationError(
            f"A message can have at most {DISCORD_MAX_BUTTONS_PER_ROW} buttons.",
            field="button_label",
        )
    return cleaned


def build_link_button_rows(buttons: list[dict]) -> list[dict]:
    """Build Discord action-row components from cleaned link-button dicts.

    Args:
        buttons: Cleaned ``{"label", "url"}`` dicts (see :func:`clean_link_buttons`).

    Returns:
        A Discord ``components`` list with a single action row of link buttons, or
        an empty list when there are no buttons.
    """
    if not buttons:
        return []
    return [
        {
            "type": DISCORD_COMPONENT_ACTION_ROW,
            "components": [
                {
                    "type": DISCORD_COMPONENT_BUTTON,
                    "style": DISCORD_BUTTON_STYLE_LINK,
                    "label": button["label"],
                    "url": button["url"],
                }
                for button in buttons
            ],
        }
    ]


def build_resume_button_rows() -> list[dict]:
    """Build the row under a pause's message: the button that resumes the campaign.

    Returns:
        A Discord ``components`` list with a single action button.
    """
    button = action_button(
        DISCORD_RESUME_BUTTON_ID, "Reprendre la campagne", DISCORD_BUTTON_STYLE_SUCCESS
    )
    return [button_row([button])]

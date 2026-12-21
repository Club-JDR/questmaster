"""Read what Discord sends of a click, a form or a command, and word the answers.

The answer to an interaction is the HTTP response itself: a message only its sender sees, a
form, or the clicked message updated.
"""

from datetime import date, datetime

#: How a day is typed in a command's option or a form: ``JJ/MM/AAAA``.
DAY_FORMAT = "%d/%m/%Y"

# Discord interaction request types, then the type of a message command.
APPLICATION_COMMAND = 2
MESSAGE_COMPONENT = 3
AUTOCOMPLETE = 4
MODAL_SUBMIT = 5
MESSAGE_COMMAND = 3
# Response types, and the flag of a message only its recipient sees.
_CHANNEL_MESSAGE = 4
_UPDATE_MESSAGE = 7
_AUTOCOMPLETE_RESULT = 8
_MODAL = 9
_EPHEMERAL = 64


def private_answer(
    message: str, components: list[dict] | None = None, embeds: list[dict] | None = None
) -> dict:
    """A message only the person who acted sees.

    Args:
        message: Its text.
        components: Its buttons, if any.
        embeds: Its embeds, if any.

    Returns:
        The interaction response.
    """
    data: dict = {"content": message, "flags": _EPHEMERAL}
    if components:
        data["components"] = components
    if embeds:
        data["embeds"] = embeds
    return {"type": _CHANNEL_MESSAGE, "data": data}


def update_answer(data: dict) -> dict:
    """The clicked message, changed.

    Args:
        data: What changes of it.

    Returns:
        The interaction response.
    """
    return {"type": _UPDATE_MESSAGE, "data": data}


def choices_answer(choices: list[dict]) -> dict:
    """What Discord offers while an option is typed.

    Args:
        choices: Each ``{"name": shown, "value": sent}``, at most 25.

    Returns:
        The interaction response.
    """
    return {"type": _AUTOCOMPLETE_RESULT, "data": {"choices": choices}}


def focused_option(payload: dict) -> dict | None:
    """The option being typed in a command, for its autocompletion.

    Args:
        payload: The interaction from Discord.

    Returns:
        The option (``name``, ``value`` typed so far), or None.
    """
    options = (payload.get("data") or {}).get("options") or []
    return next((option for option in options if option.get("focused")), None)


def modal_answer(form: dict) -> dict:
    """A form to fill in.

    Args:
        form: The modal.

    Returns:
        The interaction response.
    """
    return {"type": _MODAL, "data": form}


def form_inputs(payload: dict) -> list[dict]:
    """The filled-in inputs of a sent form, out of their labels.

    Args:
        payload: The interaction from Discord.

    Returns:
        The inputs.
    """
    return [row.get("component") or {} for row in payload["data"].get("components") or []]


def form_values(payload: dict, custom_id: str) -> list[str]:
    """What was picked in a list, or ticked in a group of boxes, of a sent form.

    Args:
        payload: The interaction from Discord.
        custom_id: The list or the group.

    Returns:
        The values, none if nothing was picked.
    """
    fields = form_inputs(payload)
    return next((f.get("values") or [] for f in fields if f.get("custom_id") == custom_id), [])


def parse_day(raw: str | None) -> date | None:
    """A ``JJ/MM/AAAA`` day typed in a form or an option.

    Args:
        raw: What was typed, or None.

    Returns:
        The day, None when empty.

    Raises:
        ValueError: If it is not one.
    """
    cleaned = (raw or "").strip()
    return datetime.strptime(cleaned, DAY_FORMAT).date() if cleaned else None


def form_text(payload: dict, custom_id: str) -> str | None:
    """A text input of a sent form.

    Args:
        payload: The interaction from Discord.
        custom_id: The input.

    Returns:
        What was typed, or None.
    """
    fields = form_inputs(payload)
    return next((f.get("value") for f in fields if f.get("custom_id") == custom_id), None)

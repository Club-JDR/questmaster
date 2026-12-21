"""Read what Discord sends of a click, a form or a command, and word the answers.

The answer to an interaction is the HTTP response itself: a message only its sender sees, a
form, or the clicked message updated.
"""

# Discord interaction request types, then the type of a message command.
APPLICATION_COMMAND = 2
MESSAGE_COMPONENT = 3
MODAL_SUBMIT = 5
MESSAGE_COMMAND = 3
# Response types, and the flag of a message only its recipient sees.
_CHANNEL_MESSAGE = 4
_UPDATE_MESSAGE = 7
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

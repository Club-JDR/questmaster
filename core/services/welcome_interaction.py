"""« Accueillir » on a member's message: the form that welcomes its author.

The form opens inline, without a call to Discord: who may welcome is checked once it is sent,
by ``/accueillir``'s handler (``DiscordCommandService``), which the sent form runs.
"""

from core.services.discord_command import MSG_WELCOME_BOT, MSG_WELCOME_SELF
from core.utils.discord_interaction import (
    APPLICATION_COMMAND,
    MESSAGE_COMMAND,
    modal_answer,
    private_answer,
)
from core.utils.welcome_modal import WELCOME_COMMAND, welcome_modal

MSG_WELCOME_SERVER_ONLY = (
    "« Accueillir » s'utilise sur le serveur du club, sur la présentation du membre."
)


class WelcomeInteractionService:
    """Open the welcome form from the Apps menu of a member's message."""

    @staticmethod
    def handles(payload: dict) -> bool:
        """Whether an interaction is « Accueillir » on a message.

        Args:
            payload: The interaction from Discord.

        Returns:
            True for one this service answers.
        """
        data = payload.get("data") or {}
        return (
            payload.get("type") == APPLICATION_COMMAND
            and data.get("type") == MESSAGE_COMMAND
            and data.get("name") == WELCOME_COMMAND
        )

    @staticmethod
    def handle(payload: dict) -> dict:
        """The form about the message's author, or why there is none.

        Args:
            payload: The (signature-checked) interaction from Discord.

        Returns:
            The interaction response.
        """
        caller = (payload.get("member") or {}).get("user")
        if caller is None:  # a DM with the bot: no server, so nobody to welcome there
            return private_answer(MSG_WELCOME_SERVER_ONLY)
        data = payload["data"]
        author = data["resolved"]["messages"][data["target_id"]].get("author") or {}
        if author.get("bot"):
            return private_answer(MSG_WELCOME_BOT)
        if str(author.get("id")) == str(caller["id"]):
            return private_answer(MSG_WELCOME_SELF)
        return modal_answer(welcome_modal(str(author["id"])))

"""Discord-related exception classes for the QuestMaster application."""

from config.constants import DISCORD_ERROR_UNKNOWN_MEMBER, DISCORD_ERROR_UNKNOWN_USER
from core.exceptions.base import QuestMasterError


class DiscordError(QuestMasterError):
    """Base Discord-related error."""

    def __init__(self, message: str, **kwargs):
        kwargs.setdefault("code", "DISCORD_ERROR")
        super().__init__(message, **kwargs)


class DiscordAPIError(DiscordError):
    """Discord API request failed.

    Args:
        message: Description of the API error.
        status_code: HTTP status code from the Discord API.
        response: The raw response body from Discord (optional).
    """

    def __init__(self, message: str, status_code: int, response: dict = None):
        self.status_code = status_code
        self.response = response or {}
        super().__init__(
            message=f"[{status_code}] {message}",
            code=f"DISCORD_API_{status_code}",
            details={"status_code": status_code, "response": self.response},
        )

    @property
    def member_gone(self) -> bool:
        """Whether Discord says the person is not on the server, or has no account.

        Only a 404 whose body names the member or the user: an Unknown Guild
        (wrong server id, bot removed from the server) is the bot's problem, and
        must not read as every member having left.
        """
        return self.status_code == 404 and self.response.get("code") in (
            DISCORD_ERROR_UNKNOWN_MEMBER,
            DISCORD_ERROR_UNKNOWN_USER,
        )

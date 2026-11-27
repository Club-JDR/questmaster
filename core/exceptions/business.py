"""Business logic exception classes for the QuestMaster application."""

from core.exceptions.base import QuestMasterError


class GameError(QuestMasterError):
    """Game-related business logic error."""

    http_status = 409

    def __init__(self, message: str, **kwargs):
        kwargs.setdefault("code", "GAME_ERROR")
        super().__init__(message, **kwargs)


class GameFullError(GameError):
    """Game has reached maximum players."""

    def __init__(self, message: str, game_id=None, max_players=None, **kwargs):
        kwargs.setdefault("code", "GAME_FULL")
        details = kwargs.pop("details", {})
        if game_id is not None:
            details["game_id"] = game_id
        if max_players is not None:
            details["max_players"] = max_players
        super().__init__(message, details=details, **kwargs)


class GameClosedError(GameError):
    """Game is closed for registration."""

    def __init__(self, message: str, game_id=None, **kwargs):
        kwargs.setdefault("code", "GAME_CLOSED")
        details = kwargs.pop("details", {})
        if game_id is not None:
            details["game_id"] = game_id
        super().__init__(message, details=details, **kwargs)


class GamePostingBlockedError(GameError):
    """The GM has been blocked from creating or publishing games."""

    http_status = 403

    def __init__(self, message: str, user_id=None, **kwargs):
        kwargs.setdefault("code", "GAME_POSTING_BLOCKED")
        details = kwargs.pop("details", {})
        if user_id is not None:
            details["user_id"] = user_id
        super().__init__(message, details=details, **kwargs)


class DuplicateRegistrationError(GameError):
    """Player already registered for this game."""

    def __init__(self, message: str, game_id=None, user_id=None, **kwargs):
        kwargs.setdefault("code", "DUPLICATE_REGISTRATION")
        details = kwargs.pop("details", {})
        if game_id is not None:
            details["game_id"] = game_id
        if user_id is not None:
            details["user_id"] = user_id
        super().__init__(message, details=details, **kwargs)


class SessionConflictError(GameError):
    """Game session overlaps with an existing session."""

    def __init__(self, message: str, game_id=None, **kwargs):
        kwargs.setdefault("code", "SESSION_CONFLICT")
        details = kwargs.pop("details", {})
        if game_id is not None:
            details["game_id"] = game_id
        super().__init__(message, details=details, **kwargs)


class ScheduleConflictError(GameError):
    """Player already has another game scheduled at an overlapping time."""

    def __init__(
        self, message: str, game_id=None, user_id=None, conflicting_game_id=None, **kwargs
    ):
        kwargs.setdefault("code", "SCHEDULE_CONFLICT")
        details = kwargs.pop("details", {})
        if game_id is not None:
            details["game_id"] = game_id
        if user_id is not None:
            details["user_id"] = user_id
        if conflicting_game_id is not None:
            details["conflicting_game_id"] = conflicting_game_id
        super().__init__(message, details=details, **kwargs)


class TrophiesAlreadyAwardedError(GameError):
    """Trophies have already been awarded for this game."""

    def __init__(self, message: str, game_id=None, **kwargs):
        kwargs.setdefault("code", "TROPHIES_ALREADY_AWARDED")
        details = kwargs.pop("details", {})
        if game_id is not None:
            details["game_id"] = game_id
        super().__init__(message, details=details, **kwargs)


class TrophiesNotAwardedError(GameError):
    """Trophies haven't been awarded for this game yet, so they can't be revoked."""

    def __init__(self, message: str, game_id=None, **kwargs):
        kwargs.setdefault("code", "TROPHIES_NOT_AWARDED")
        details = kwargs.pop("details", {})
        if game_id is not None:
            details["game_id"] = game_id
        super().__init__(message, details=details, **kwargs)


class TrophyAwardFailedError(GameError):
    """One or more recipients could not be awarded their trophy.

    Raised instead of silently marking the game as awarded, so a failure
    stays visible and the action can be retried.
    """

    def __init__(self, message: str, game_id=None, **kwargs):
        kwargs.setdefault("code", "TROPHY_AWARD_FAILED")
        details = kwargs.pop("details", {})
        if game_id is not None:
            details["game_id"] = game_id
        super().__init__(message, details=details, **kwargs)


class PastDateError(GameError):
    """Game is being published with a start date in the past.

    Raised when publishing a draft would create its first session in the past.
    The caller may retry with explicit confirmation to publish anyway.
    """

    def __init__(self, message: str, game_id=None, **kwargs):
        kwargs.setdefault("code", "PAST_DATE")
        details = kwargs.pop("details", {})
        if game_id is not None:
            details["game_id"] = game_id
        super().__init__(message, details=details, **kwargs)


class GameNotBranchableError(GameError):
    """Only a published campaign can be branched into a one-shot ("One-shot ponctuel").

    A draft has no roster nor Discord resources to branch off, an archived
    campaign is over, and branching a one-shot is just cloning it.
    """

    def __init__(self, message: str, game_id=None, **kwargs):
        kwargs.setdefault("code", "GAME_NOT_BRANCHABLE")
        details = kwargs.pop("details", {})
        if game_id is not None:
            details["game_id"] = game_id
        super().__init__(message, details=details, **kwargs)


class ResourceInUseError(QuestMasterError):
    """A resource cannot be deleted while other records still reference it.

    Args:
        message: Description of the conflict.
        resource_type: Kind of resource (e.g. "System").
        resource_id: Its identifier.
    """

    http_status = 409

    def __init__(
        self,
        message: str,
        resource_type: str | None = None,
        resource_id: int | str | None = None,
        **kwargs,
    ):
        kwargs.setdefault("code", "RESOURCE_IN_USE")
        details = kwargs.pop("details", {})
        if resource_type is not None:
            details["resource_type"] = resource_type
        if resource_id is not None:
            details["resource_id"] = resource_id
        super().__init__(message, details=details, **kwargs)


class DuplicateKudosError(QuestMasterError):
    """The giver already left this member a kudos for this game."""

    http_status = 409

    def __init__(self, message: str, **kwargs):
        kwargs.setdefault("code", "KUDOS_ALREADY_GIVEN")
        super().__init__(message, **kwargs)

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


class DuplicateLetterError(QuestMasterError):
    """The writer already wrote this member a letter in this campaign."""

    http_status = 409

    def __init__(self, message: str, **kwargs):
        kwargs.setdefault("code", "LETTER_ALREADY_WRITTEN")
        super().__init__(message, **kwargs)


class TodoStateError(QuestMasterError):
    """An admin task is no longer in the state this action needs.

    Codes: ``TODO_DONE``, ``TODO_NOT_DONE``, ``TODO_ALREADY_TAKEN``, ``TODO_NOT_YOURS``,
    ``TODO_STEPS_LEFT`` (``details["count"]``), ``TODO_BLOCKED`` (``details["titles"]``: the
    open tasks it waits on), ``TASK_BEFORE_BLOCKER`` and ``TASK_AFTER_DEPENDENT``
    (``details["due_on"]`` and ``["title"]``: the task at odds), ``TODO_NO_MODERATION``,
    ``TODO_NO_FORUM``.
    """

    http_status = 409

    def __init__(self, message: str, **kwargs):
        kwargs.setdefault("code", "TODO_STATE_ERROR")
        super().__init__(message, **kwargs)


class ProjectStateError(QuestMasterError):
    """An admin project, or its type, is not in the state this action needs.

    Codes: ``PROJECT_CLOSED``, ``PROJECT_NOT_CLOSED``, ``PROJECT_POST_KNOWN``
    (``details["id"]``: the project of that post), ``PROJECT_KIND_USED``,
    ``PROJECT_TOO_MANY_KINDS`` (``details["limit"]``), ``PROJECT_NO_FORUM``,
    ``TASK_AFTER_DEADLINE`` (``details["due_on"]``: the project's deadline),
    ``PROJECT_DEADLINE_BEFORE_TASK`` (``details["due_on"]`` and ``["title"]``: its open task
    due the latest).
    """

    http_status = 409

    def __init__(self, message: str, **kwargs):
        kwargs.setdefault("code", "PROJECT_STATE_ERROR")
        super().__init__(message, **kwargs)


class MembershipError(QuestMasterError):
    """Joining cannot go ahead (closed season, already a member, not eligible).

    Codes: ``MEMBERSHIP_CLOSED``, ``ALREADY_MEMBER``, ``MEMBERSHIP_NOT_ELIGIBLE`` (with
    ``details["reasons"]``).
    """

    http_status = 409

    def __init__(self, message: str, **kwargs):
        kwargs.setdefault("code", "MEMBERSHIP_ERROR")
        super().__init__(message, **kwargs)


class PaymentProviderError(QuestMasterError):
    """The payment provider (HelloAsso) could not be reached or refused the request.

    Args:
        message: Description of the failure.
        status_code: The provider's HTTP status (None when it could not be reached).
        provider_errors: The provider's own ``{"code", "message"}`` errors, kept on the
            exception for the service to read, never sent to the client.
    """

    http_status = 502

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        provider_errors: list[dict] | None = None,
        **kwargs,
    ):
        kwargs.setdefault("code", "PAYMENT_PROVIDER_ERROR")
        details = kwargs.pop("details", {})
        self.status_code = status_code
        self.provider_errors = provider_errors or []
        if status_code is not None:
            details["status_code"] = status_code
        super().__init__(message, details=details, **kwargs)

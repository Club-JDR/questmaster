"""Custom exception hierarchy for the QuestMaster application."""

from core.exceptions.base import (
    NotFoundError,
    QuestMasterError,
    RateLimitedError,
    UnauthorizedError,
)
from core.exceptions.business import (
    DuplicateKudosError,
    DuplicateLetterError,
    DuplicateRegistrationError,
    GameClosedError,
    GameError,
    GameFullError,
    GameNotBranchableError,
    GamePostingBlockedError,
    MembershipError,
    PastDateError,
    PaymentProviderError,
    ProjectStateError,
    ResourceInUseError,
    ScheduleConflictError,
    SessionConflictError,
    TodoStateError,
    TrophiesAlreadyAwardedError,
    TrophiesNotAwardedError,
    TrophyAwardFailedError,
)
from core.exceptions.database import DatabaseError
from core.exceptions.discord import DiscordAPIError, DiscordError
from core.exceptions.validation import ValidationError

__all__ = [
    "QuestMasterError",
    "NotFoundError",
    "RateLimitedError",
    "UnauthorizedError",
    "ValidationError",
    "DatabaseError",
    "DiscordError",
    "DiscordAPIError",
    "GameError",
    "GameFullError",
    "GameClosedError",
    "GamePostingBlockedError",
    "GameNotBranchableError",
    "DuplicateKudosError",
    "DuplicateLetterError",
    "MembershipError",
    "PaymentProviderError",
    "DuplicateRegistrationError",
    "SessionConflictError",
    "PastDateError",
    "ResourceInUseError",
    "ScheduleConflictError",
    "ProjectStateError",
    "TodoStateError",
    "TrophiesAlreadyAwardedError",
    "TrophiesNotAwardedError",
    "TrophyAwardFailedError",
]

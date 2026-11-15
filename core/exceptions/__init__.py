"""Custom exception hierarchy for the QuestMaster application."""

from core.exceptions.base import NotFoundError, QuestMasterError, UnauthorizedError
from core.exceptions.business import (
    DuplicateRegistrationError,
    GameClosedError,
    GameError,
    GameFullError,
    GameNotBranchableError,
    GamePostingBlockedError,
    PastDateError,
    ResourceInUseError,
    ScheduleConflictError,
    SessionConflictError,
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
    "DuplicateRegistrationError",
    "SessionConflictError",
    "PastDateError",
    "ResourceInUseError",
    "ScheduleConflictError",
    "TrophiesAlreadyAwardedError",
    "TrophiesNotAwardedError",
    "TrophyAwardFailedError",
]

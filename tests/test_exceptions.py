"""The domain exceptions' contract: code, HTTP status and details the API answers with."""

import pytest

from core import exceptions
from core.exceptions import (
    DatabaseError,
    DiscordAPIError,
    DiscordError,
    DuplicateKudosError,
    DuplicateLetterError,
    DuplicateRegistrationError,
    GameClosedError,
    GameError,
    GameFullError,
    GameNotBranchableError,
    GamePostingBlockedError,
    MembershipError,
    NotFoundError,
    PastDateError,
    PaymentProviderError,
    ProjectStateError,
    QuestMasterError,
    RateLimitedError,
    ResourceInUseError,
    ScheduleConflictError,
    SessionConflictError,
    TodoStateError,
    TrophiesAlreadyAwardedError,
    TrophiesNotAwardedError,
    TrophyAwardFailedError,
    UnauthorizedError,
    ValidationError,
)

CONTRACT = [
    # (class, code, HTTP status, keyword arguments that go to the details)
    (NotFoundError, "NOT_FOUND", 404, {"resource_type": "Game", "resource_id": 42}),
    (RateLimitedError, "RATE_LIMITED", 429, {"retry_after": 30}),
    (UnauthorizedError, "UNAUTHORIZED", 403, {"user_id": "u1", "action": "edit"}),
    (ValidationError, "VALIDATION_ERROR", 400, {"field": "name"}),
    (DatabaseError, "DATABASE_ERROR", 500, {"operation": "insert"}),
    (DiscordError, "DISCORD_ERROR", None, {}),
    (ResourceInUseError, "RESOURCE_IN_USE", 409, {"resource_type": "System", "resource_id": 3}),
    (GameError, "GAME_ERROR", 409, {}),
    (GameFullError, "GAME_FULL", 409, {"game_id": 1, "max_players": 4}),
    (GameClosedError, "GAME_CLOSED", 409, {"game_id": 1}),
    (GamePostingBlockedError, "GAME_POSTING_BLOCKED", 403, {"user_id": "u1"}),
    (GameNotBranchableError, "GAME_NOT_BRANCHABLE", 409, {"game_id": 1}),
    (DuplicateRegistrationError, "DUPLICATE_REGISTRATION", 409, {"game_id": 1, "user_id": "u1"}),
    (DuplicateKudosError, "KUDOS_ALREADY_GIVEN", 409, {}),
    (DuplicateLetterError, "LETTER_ALREADY_WRITTEN", 409, {}),
    (MembershipError, "MEMBERSHIP_ERROR", 409, {}),
    (ProjectStateError, "PROJECT_STATE_ERROR", 409, {}),
    (TodoStateError, "TODO_STATE_ERROR", 409, {}),
    (PaymentProviderError, "PAYMENT_PROVIDER_ERROR", 502, {"status_code": 500}),
    (SessionConflictError, "SESSION_CONFLICT", 409, {"game_id": 1}),
    (
        ScheduleConflictError,
        "SCHEDULE_CONFLICT",
        409,
        {"game_id": 1, "user_id": "u1", "conflicting_game_id": 2},
    ),
    (PastDateError, "PAST_DATE", 409, {"game_id": 1}),
    (TrophiesAlreadyAwardedError, "TROPHIES_ALREADY_AWARDED", 409, {"game_id": 1}),
    (TrophiesNotAwardedError, "TROPHIES_NOT_AWARDED", 409, {"game_id": 1}),
    (TrophyAwardFailedError, "TROPHY_AWARD_FAILED", 409, {"game_id": 1}),
]


def test_every_exception_has_its_contract():
    tested = {cls.__name__ for cls, *_ in CONTRACT}
    # Tested apart: the base class, and the only one built from an HTTP answer.
    assert tested | {"QuestMasterError", "DiscordAPIError"} == set(exceptions.__all__)


@pytest.mark.parametrize(("cls", "code", "status", "context"), CONTRACT)
def test_defaults_and_details(cls, code, status, context):
    bare = cls("Refused.")
    assert (bare.code, bare.http_status, bare.details) == (code, status, {})
    assert bare.to_dict() == {"error": "Refused.", "code": code}

    err = cls("Refused.", **context, details={"extra": 1}, code="CUSTOM")
    assert err.to_dict() == {
        "error": "Refused.",
        "code": "CUSTOM",
        "details": {**context, "extra": 1},
    }
    assert str(err) == "Refused."
    assert isinstance(err, QuestMasterError)


@pytest.mark.parametrize(
    "cls", [cls for cls, *_ in CONTRACT if issubclass(cls, GameError) and cls is not GameError]
)
def test_game_rules_are_caught_as_game_errors_not_as_each_other(cls):
    others = [c for c, *_ in CONTRACT if issubclass(c, GameError) and c not in (cls, GameError)]
    assert not isinstance(cls("x"), tuple(others))


def test_base_error():
    err = QuestMasterError("Failed", code="FAIL", details={"k": "v"})
    assert err.http_status is None
    assert repr(err) == "QuestMasterError(message='Failed', code='FAIL', details={'k': 'v'})"
    QuestMasterError("first").details["leak"] = True
    assert QuestMasterError("second").details == {}


def test_discord_api_error():
    err = DiscordAPIError("Forbidden", status_code=403, response={"message": "no"})
    assert (err.status_code, err.code) == (403, "DISCORD_API_403")
    assert str(err) == "[403] Forbidden"
    assert err.details == {"status_code": 403, "response": {"message": "no"}}
    assert isinstance(err, DiscordError)
    DiscordAPIError("x", status_code=500).response["leak"] = True
    assert DiscordAPIError("y", status_code=500).response == {}


@pytest.mark.parametrize(
    ("status_code", "response", "gone"),
    [
        (404, {"message": "Unknown Member", "code": 10007}, True),
        (404, {"message": "Unknown User", "code": 10013}, True),
        (404, {"message": "Unknown Guild", "code": 10004}, False),
        (404, None, False),
        (403, {"message": "Missing Access", "code": 50001}, False),
        (503, None, False),
    ],
)
def test_discord_member_gone_only_when_discord_names_the_member(status_code, response, gone):
    """Only an Unknown Member/User 404 says the person left: not a server the bot can't see."""
    assert DiscordAPIError("x", status_code, response=response).member_gone is gone

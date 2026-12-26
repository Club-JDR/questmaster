"""Tests for WelcomeInteractionService (« Accueillir » on a member's message)."""

from core.services.discord_command import MSG_WELCOME_BOT, MSG_WELCOME_SELF
from core.services.welcome_interaction import (
    MSG_WELCOME_SERVER_ONLY,
    WelcomeInteractionService,
)
from core.utils.welcome_modal import BRACKET_INPUT, MEMBER_INPUT, WELCOME_FORM_ID

CALLER_ID = "42"


def _command(author: dict, name: str = "Accueillir") -> dict:
    """« Accueillir » run by ``CALLER_ID`` on a message of ``author``."""
    return {
        "type": 2,
        "member": {"user": {"id": CALLER_ID}, "roles": []},
        "data": {
            "name": name,
            "type": 3,
            "target_id": "1",
            "resolved": {"messages": {"1": {"id": "1", "author": author}}},
        },
    }


def _fields(form: dict) -> dict:
    return {row["component"]["custom_id"]: row["component"] for row in form["components"]}


def test_only_the_message_command_is_handled():
    service = WelcomeInteractionService()
    assert service.handles(_command({"id": "7"}))
    assert not service.handles(_command({"id": "7"}, name="Ajouter à la todo"))
    assert not service.handles({"type": 5, "data": {"custom_id": WELCOME_FORM_ID}})


def test_the_form_offers_the_author_and_asks_the_bracket():
    answer = WelcomeInteractionService().handle(_command({"id": "7", "username": "ada"}))

    assert answer["type"] == 9
    form = answer["data"]
    assert form["custom_id"] == WELCOME_FORM_ID
    fields = _fields(form)
    assert fields[MEMBER_INPUT]["default_values"] == [{"id": "7", "type": "user"}]
    bracket = fields[BRACKET_INPUT]
    assert [option["value"] for option in bracket["options"]] == ["15-17", "18+"]
    assert not any(option.get("default") for option in bracket["options"])


def test_a_bot_or_oneself_gets_no_form():
    service = WelcomeInteractionService()
    for author, refusal in (
        ({"id": "7", "bot": True}, MSG_WELCOME_BOT),
        ({"id": CALLER_ID}, MSG_WELCOME_SELF),
    ):
        answer = service.handle(_command(author))
        assert answer["type"] == 4
        assert answer["data"] == {"content": refusal, "flags": 64}


def test_a_dm_with_the_bot_is_refused_in_private():
    command = _command({"id": CALLER_ID})
    command["user"] = command.pop("member")["user"]  # Discord's shape in a DM

    answer = WelcomeInteractionService().handle(command)

    assert answer["data"] == {"content": MSG_WELCOME_SERVER_ONLY, "flags": 64}

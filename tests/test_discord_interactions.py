"""Tests for the Discord HTTP-interactions endpoint."""

import json
import re
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
from nacl.signing import SigningKey

from core.services.todo_interaction import MSG_NOT_ADMIN
from qm.cli import SLASH_COMMANDS
from qm.discord_interactions import MSG_INLINE_FAILED
from tests.factories import GameFactory

ROOT = Path(__file__).resolve().parents[1]

ENDPOINT = "/discord/interactions"
TIMESTAMP = "1700000000"


@pytest.fixture
def signing_key(test_app):
    """Generate an Ed25519 key pair and configure its public key on the app."""
    key = SigningKey.generate()
    previous = test_app.config.get("DISCORD_PUBLIC_KEY")
    test_app.config["DISCORD_PUBLIC_KEY"] = key.verify_key.encode().hex()
    yield key
    test_app.config["DISCORD_PUBLIC_KEY"] = previous


def _post_signed(client, key, payload):
    """POST a payload signed with ``key`` the way Discord signs interactions."""
    body = json.dumps(payload).encode()
    signature = key.sign(TIMESTAMP.encode() + body).signature.hex()
    return client.post(
        ENDPOINT,
        data=body,
        headers={
            "X-Signature-Ed25519": signature,
            "X-Signature-Timestamp": TIMESTAMP,
            "Content-Type": "application/json",
        },
    )


class TestSignatureVerification:
    def test_ping_with_valid_signature_returns_pong(self, client, signing_key):
        response = _post_signed(client, signing_key, {"type": 1})
        assert response.status_code == 200
        assert response.get_json() == {"type": 1}

    def test_wrong_key_signature_returns_401(self, client, signing_key):
        wrong_key = SigningKey.generate()
        response = _post_signed(client, wrong_key, {"type": 1})
        assert response.status_code == 401

    def test_missing_signature_headers_returns_401(self, client, signing_key):
        response = client.post(
            ENDPOINT, data=b'{"type": 1}', headers={"Content-Type": "application/json"}
        )
        assert response.status_code == 401

    def test_unconfigured_public_key_returns_401(self, client, test_app):
        test_app.config["DISCORD_PUBLIC_KEY"] = None
        key = SigningKey.generate()
        response = _post_signed(client, key, {"type": 1})
        assert response.status_code == 401


class TestCommandDispatch:
    def test_info_command_answers_inline(self, client, signing_key, db_session):
        game = GameFactory(
            db_session,
            status="open",
            channel=str(uuid4().int)[:18],
        )
        payload = {
            "type": 2,
            "token": "tok",
            "channel_id": game.channel,
            "data": {"name": "info"},
        }

        response = _post_signed(client, signing_key, payload)

        assert response.status_code == 200
        data = response.get_json()
        assert data["type"] == 4
        assert data["data"]["flags"] == 64
        assert game.name in data["data"]["content"]

    def test_mutating_command_defers_and_dispatches_async(self, client, signing_key):
        payload = {
            "type": 2,
            "token": "tok",
            "channel_id": "000000000000000000",
            "member": {"user": {"id": "42", "username": "tester"}},
            "data": {"name": "signaler", "options": [{"name": "message", "value": "x"}]},
        }

        with patch("qm.discord_interactions.command_service.dispatch_async") as dispatch:
            response = _post_signed(client, signing_key, payload)

        assert response.status_code == 200
        data = response.get_json()
        assert data["type"] == 5
        assert data["data"]["flags"] == 64
        dispatch.assert_called_once()

    @pytest.mark.parametrize("kind", [3, 5])
    def test_a_task_button_or_form_answers_inline(self, client, signing_key, kind):
        payload = {
            "type": kind,
            "member": {"user": {"id": "42"}, "roles": []},
            "data": {"custom_id": "todo:take:1", "components": []},
        }

        response = _post_signed(client, signing_key, payload)

        assert response.status_code == 200
        data = response.get_json()
        assert (data["type"], data["data"]["flags"]) == (4, 64)
        assert data["data"]["content"] == MSG_NOT_ADMIN

    @pytest.mark.parametrize(
        ("kind", "answer"),
        [
            (3, {"type": 4, "data": {"content": MSG_INLINE_FAILED, "flags": 64}}),
            (4, {"type": 8, "data": {"choices": []}}),
        ],
    )
    def test_an_inline_failure_gets_a_readable_answer(self, client, signing_key, kind, answer):
        payload = {
            "type": kind,
            "member": {"user": {"id": "42"}, "roles": []},
            "data": {"custom_id": "todo:take:1", "components": []},
        }
        with (
            patch("qm.discord_interactions.TodoInteractionService.handles", return_value=True),
            patch(
                "qm.discord_interactions.TodoInteractionService.handle",
                side_effect=RuntimeError("boom"),
            ),
        ):
            response = _post_signed(client, signing_key, payload)

        assert response.status_code == 200
        assert response.get_json() == answer

    def test_the_message_command_answers_inline(self, client, signing_key):
        payload = {
            "type": 2,
            "member": {"user": {"id": "42"}, "roles": []},
            "data": {"name": "Ajouter à la todo", "type": 3, "target_id": "1"},
        }
        with patch("qm.discord_interactions.command_service.dispatch_async") as dispatch:
            data = _post_signed(client, signing_key, payload).get_json()

        assert data["data"]["content"] == MSG_NOT_ADMIN
        dispatch.assert_not_called()

    def test_welcoming_from_a_message_opens_its_form_inline(self, client, signing_key):
        message = {"id": "1", "author": {"id": "7", "username": "ada"}}
        payload = {
            "type": 2,
            "member": {"user": {"id": "42"}, "roles": []},
            "data": {
                "name": "Accueillir",
                "type": 3,
                "target_id": "1",
                "resolved": {"messages": {"1": message}},
            },
        }
        with patch("qm.discord_interactions.command_service.dispatch_async") as dispatch:
            data = _post_signed(client, signing_key, payload).get_json()

        assert data["type"] == 9
        assert data["data"]["custom_id"] == "accueillir"
        dispatch.assert_not_called()

    def test_the_sent_welcome_form_defers_and_dispatches_async(self, client, signing_key):
        payload = {"type": 5, "token": "tok", "data": {"custom_id": "accueillir"}}

        with patch("qm.discord_interactions.command_service.dispatch_async") as dispatch:
            data = _post_signed(client, signing_key, payload).get_json()

        assert data == {"type": 5, "data": {"flags": 64}}
        dispatch.assert_called_once()

    def test_the_resume_button_defers_and_dispatches_async(self, client, signing_key):
        payload = {"type": 3, "token": "tok", "data": {"custom_id": "game:resume"}}

        with patch("qm.discord_interactions.command_service.dispatch_async") as dispatch:
            data = _post_signed(client, signing_key, payload).get_json()

        assert data == {"type": 5, "data": {"flags": 64}}
        dispatch.assert_called_once()

    def test_an_unknown_button_runs_nothing(self, client, signing_key):
        payload = {"type": 3, "token": "tok", "data": {"custom_id": "other"}}

        with patch("qm.discord_interactions.command_service.dispatch_async") as dispatch:
            _post_signed(client, signing_key, payload)

        dispatch.assert_not_called()

    def test_unknown_interaction_type_returns_pong(self, client, signing_key):
        response = _post_signed(client, signing_key, {"type": 99})
        assert response.status_code == 200
        assert response.get_json() == {"type": 1}


def test_every_slash_command_is_documented():
    """The help page (``/aide/commandes-discord/``) lists exactly the registered commands.

    The page is a Vue page with one ``<DiscordCommand name="...">`` row per command;
    ``SLASH_COMMANDS`` is what ``flask sync-discord-commands`` registers on Discord.
    """
    page = (ROOT / "front" / "qm" / "pages" / "DiscordCommandsPage.vue").read_text("utf-8")
    documented = re.findall(r'<DiscordCommand\s+(?:v-if="[^"]*"\s+)?name="([^"]+)"', page)

    # `/role-mj` has a row per form: the members' own (players) and its `membre` (the staff's).
    assert documented.count("role-mj") == 2
    assert sorted(set(documented)) == sorted(command["name"] for command in SLASH_COMMANDS)

"""Tests for core.utils.discord_invite."""

import pytest

from core.utils.discord_invite import invite_url, parse_invite_code


@pytest.mark.parametrize(
    "raw",
    [
        "PQtFvW9JGE",
        "  PQtFvW9JGE ",
        "discord.gg/PQtFvW9JGE",
        "https://discord.gg/PQtFvW9JGE",
        "https://discord.com/invite/PQtFvW9JGE/",
        "https://discordapp.com/invite/PQtFvW9JGE?event=1",
    ],
)
def test_parse_invite_code(raw):
    assert parse_invite_code(raw) == "PQtFvW9JGE"


@pytest.mark.parametrize(
    "raw", [None, "", "a b", "javascript:alert(1)", "https://example.com/PQtFvW9JGE"]
)
def test_parse_invite_code_refuses_anything_else(raw):
    assert parse_invite_code(raw) is None


def test_invite_url():
    assert invite_url("PQtFvW9JGE") == "https://discord.gg/PQtFvW9JGE"

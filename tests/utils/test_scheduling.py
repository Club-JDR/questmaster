"""Tests for core.utils.scheduling (the front previews the same duration forms)."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from core.exceptions import ValidationError
from core.utils.scheduling import parse_duration, resolve_session_end

DURATIONS = json.loads(
    (Path(__file__).parents[1] / "data" / "durations.json").read_text(encoding="utf-8")
)
START = datetime(2031, 3, 8, 19, tzinfo=UTC)
DEFAULT = timedelta(hours=3)


@pytest.mark.parametrize(("raw", "minutes"), DURATIONS["valid"].items())
def test_parse_duration(raw, minutes):
    assert parse_duration(raw) == timedelta(minutes=minutes)


@pytest.mark.parametrize("raw", DURATIONS["invalid"])
def test_parse_duration_refuses(raw):
    with pytest.raises(ValidationError) as error:
        parse_duration(raw)
    assert error.value.code == "INVALID_DURATION"


def test_resolve_session_end_precedence():
    end = START + timedelta(hours=1)
    assert resolve_session_end(START, end, "2h", DEFAULT) == end
    assert resolve_session_end(START, None, "2h", DEFAULT) == START + timedelta(hours=2)
    assert resolve_session_end(START, None, " ", DEFAULT) == START + DEFAULT
    assert resolve_session_end(START, None, None, DEFAULT) == START + DEFAULT

"""Drift tests between the game's write body, its schema and the service.

The Vue game form sends ``GameWrite`` (``docs/api/openapi.yml``; the front's
types are generated from it, so a renamed field breaks the front build); the
API validates it with ``GameSchema`` and maps it with ``_clean_to_service_data``
onto the form-shaped dict ``GameService.create``/``.update`` read. A field added
to one of them without the others fails here instead of silently diverging.
"""

import yaml

from config.constants import AMBIENCES, GAME_TYPES
from qm.api.games import _clean_to_service_data
from qm.api.schemas import GameSchema
from tests.api.test_openapi_spec import SPEC_PATH

# The form-shaped keys GameService.create/.update read (plus ``class-<axis>``
# and one flag per ambience).
SERVICE_KEYS = {
    "name",
    "type",
    "length",
    "system",
    "vtt",
    "description",
    "restriction",
    "restriction_tags",
    "party_size",
    "party_selection",
    "candidate_limit",
    "open_to_viewers",
    "xp",
    "date",
    "session_length",
    "frequency",
    "characters",
    "complement",
    "img",
    "move_first_session",
    *AMBIENCES,
}

FULL_BODY = {
    "name": "Drift",
    "type": GAME_TYPES[0],
    "special_event_id": 7,
    "system_id": 1,
    "vtt_id": 2,
    "description": "d",
    "restriction": "all",
    "restriction_tags": "tag",
    "party_size": 4,
    "party_selection": True,
    "candidate_limit": 20,
    "open_to_viewers": True,
    "xp": "all",
    "date": "2030-01-01T20:00:00",
    "length": "1 session",
    "session_length": 4,
    "frequency": "weekly",
    "characters": "with_gm",
    "classification": {"action": 1},
    "ambience": list(AMBIENCES),
    "complement": "c",
    "img": "https://example.org/i.png",
    "move_first_session": True,
}


def test_schema_matches_the_spec():
    """``GameSchema`` validates exactly the fields ``GameWrite`` documents."""
    spec = yaml.safe_load(SPEC_PATH.read_text(encoding="utf-8"))
    documented = set(spec["components"]["schemas"]["GameWrite"]["properties"])
    assert set(GameSchema().fields) == documented


def test_every_schema_field_reaches_the_service():
    """A full body maps onto service keys only, and every one of them is set."""
    assert set(FULL_BODY) == set(GameSchema().fields)
    emitted = set(_clean_to_service_data(FULL_BODY))
    classification = {k for k in emitted if k.startswith("class-")}
    assert classification == {"class-action"}
    assert emitted - classification == SERVICE_KEYS
    assert _clean_to_service_data(FULL_BODY)["type"] == "specialevent-7"

"""Drift test between the game form and the API's ``GameSchema``.

``GameService.create``/``.update`` consume the form-shaped dict the Jinja game
form posts; the API validates a clean JSON body with ``GameSchema`` and maps it
onto that shape with ``_clean_to_service_data``. A field added to (or renamed
in) the form without the schema, or the reverse, fails here instead of
silently diverging.
"""

from html.parser import HTMLParser

import pytest

from config.constants import AMBIENCES, GAME_TYPES
from qm.api.games import _clean_to_service_data
from qm.api.schemas import GameSchema

# Form controls that are not game fields.
NON_GAME_CONTROLS = {"csrf_token", "gm_id", "confirm_past_date", "action"}

# Form name → schema field, for the names that differ.
FORM_TO_SCHEMA = {"system": "system_id", "vtt": "vtt_id"}


class _ControlNames(HTMLParser):
    """Collect the ``name`` of every form control in a page."""

    def __init__(self):
        super().__init__()
        self.names: set[str] = set()

    def handle_starttag(self, tag, attrs):
        if tag in {"input", "select", "textarea", "button"}:
            name = dict(attrs).get("name")
            if name:
                self.names.add(name)


def _form_controls(html: str) -> set[str]:
    parser = _ControlNames()
    parser.feed(html)
    return parser.names


def _schema_field(form_name: str) -> str | None:
    """Map a form control name onto the schema field carrying it (None = not a game field)."""
    if form_name in NON_GAME_CONTROLS:
        return None
    if form_name.startswith("class-"):
        return "classification"
    if form_name in AMBIENCES:
        return "ambience"
    return FORM_TO_SCHEMA.get(form_name, form_name)


@pytest.fixture
def game_form_html(logged_in_admin, mock_discord_lookups, default_system, default_vtt):
    """The rendered game creation form."""
    response = logged_in_admin.get("/annonce/")
    assert response.status_code == 200
    return response.data.decode()


def test_schema_covers_every_form_field(game_form_html):
    """Every game field of the form has a schema field, and the reverse.

    ``special_event_id`` has no control of its own: the form encodes special
    events as ``type=specialevent-<id>`` radios.
    """
    form_fields = {f for f in map(_schema_field, _form_controls(game_form_html)) if f}
    schema_fields = set(GameSchema().fields) - {"special_event_id"}
    assert form_fields == schema_fields


def test_service_data_uses_the_form_names(game_form_html):
    """``_clean_to_service_data`` only emits keys the form itself posts."""
    clean = {
        "name": "Drift",
        "type": GAME_TYPES[0],
        "system_id": 1,
        "vtt_id": 2,
        "description": "d",
        "restriction": "all",
        "restriction_tags": "tag",
        "party_size": 4,
        "party_selection": True,
        "open_to_viewers": True,
        "xp": "all",
        "date": "2030-01-01T20:00:00",
        "length": "1 session",
        "session_length": 4,
        "frequency": "weekly",
        "characters": "with_gm",
        "classification": {"action": 1},
        "ambience": [AMBIENCES[0]],
        "complement": "c",
        "img": "https://example.org/i.png",
    }
    form_names = _form_controls(game_form_html)
    emitted = set(_clean_to_service_data(clean))
    unknown = {k for k in emitted if k not in form_names and not k.startswith("class-")}
    assert unknown == set()
    assert "class-action" in emitted

"""What every serialisable model shares: ``to_dict``, ``update_from_dict``, equality.

A model's own rules (defaults, validation, conversions) are tested in its own file.
"""

from datetime import datetime, timezone

import pytest

from core.models import (
    Channel,
    GameEvent,
    GameSession,
    GameViewer,
    SpecialEvent,
    System,
    Trophy,
    UserSystemInterest,
    UserTrophy,
    Vtt,
)

START = datetime(2025, 1, 15, 18, 0, tzinfo=timezone.utc)
USER_ID = "111111111111111111"

# (model, its columns, an update, the columns or relationships an update must not touch)
CASES = [
    (
        Channel,
        {"id": "main", "type": "campaign", "size": 10},
        {"type": "oneshot", "size": 42},
        {"id": "other"},
    ),
    (
        GameEvent,
        {
            "id": 1,
            "timestamp": START,
            "action": "create",
            "game_id": 42,
            "description": "Créée",
            "user_id": "u1",
        },
        {"action": "edit", "description": "Éditée"},
        {"id": 2, "game": "ignored"},
    ),
    (
        GameSession,
        {"id": 1, "game_id": 42, "start": START, "end": START, "reminder_sent": False},
        {"reminder_sent": True},
        {"id": 2},
    ),
    (
        SpecialEvent,
        {"id": 1, "name": "Halloween", "emoji": "🎃", "color": 0xFF6600, "active": True},
        {"name": "Noël", "active": False},
        {"id": 2, "games": ["ignored"]},
    ),
    (
        System,
        {
            "id": 1,
            "name": "Cthulhu",
            "icon": "/a.png",
            "icon_media_id": None,
            "description": "Enquête.",
            "reference_url": "https://legrog.org/",
        },
        {"name": "Delta Green", "description": None},
        {"id": 2, "games_system": ["ignored"]},
    ),
    (
        Trophy,
        {"id": 1, "name": "Premier", "unique": True, "icon": "/a.png"},
        {"name": "Second"},
        {"id": 2},
    ),
    (
        UserTrophy,
        {"user_id": USER_ID, "trophy_id": 1, "quantity": 3},
        {"quantity": 10},
        {"user": "ignored", "trophy": "ignored"},
    ),
    (
        UserSystemInterest,
        {"user_id": USER_ID, "system_id": 1, "role": "player", "note": "Week-end"},
        {"note": None},
        {"user": "ignored", "system": "ignored"},
    ),
    (
        Vtt,
        {"id": 1, "name": "Roll20", "icon": "/a.png"},
        {"name": "Foundry"},
        {"id": 2, "games_vtt": []},
    ),
    (GameViewer, {"game_id": 1, "user_id": USER_ID}, {}, {"game": "ignored", "user": "ignored"}),
]
IDS = [model.__name__ for model, *_ in CASES]


def _serialised(values: dict) -> dict:
    return {k: v.isoformat() if isinstance(v, datetime) else v for k, v in values.items()}


@pytest.mark.parametrize(("model", "values", "update", "protected"), CASES, ids=IDS)
def test_to_dict_and_update(model, values, update, protected):
    row = model(**values)
    data = row.to_dict()
    assert {k: data[k] for k in values} == _serialised(values)

    row.update_from_dict({**update, **protected, "unknown": "ignored"})
    data = row.to_dict()
    assert {k: data[k] for k in values} == _serialised({**values, **update})
    assert not hasattr(row, "unknown")


# Models compared by value: (model, values, a column that makes a difference).
EQUALITY = [
    (Channel, {"id": "a", "type": "campaign", "size": 5}, {"size": 6}),
    (GameViewer, {"game_id": 1, "user_id": USER_ID}, {"user_id": "2"}),
    (System, {"id": 1, "name": "D&D", "description": "Un jeu."}, {"description": "Autre."}),
    (Vtt, {"id": 1, "name": "Roll20", "icon": None}, {"name": "Foundry"}),
    (
        UserSystemInterest,
        {"user_id": USER_ID, "system_id": 1, "role": "player"},
        {"role": "gm"},
    ),
    (
        GameEvent,
        {"id": 1, "timestamp": START, "action": "create", "game_id": 42, "user_id": "u1"},
        {"action": "edit"},
    ),
]


@pytest.mark.parametrize(
    ("model", "values", "change"), EQUALITY, ids=[model.__name__ for model, *_ in EQUALITY]
)
def test_equality(model, values, change):
    assert model(**values) == model(**values)
    assert model(**values) != model(**{**values, **change})
    assert model(**values) != "something else"

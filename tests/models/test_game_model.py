from datetime import datetime, timezone
from decimal import Decimal

import pytest

from core.exceptions import ValidationError
from core.models.game import Game


@pytest.fixture
def sample_game():
    """Instance de jeu simple pour tests."""
    return Game(
        id=1,
        slug="game-slug",
        name="Test Game",
        type="oneshot",
        length="3h",
        gm_id="gm123",
        system_id=1,
        vtt_id=None,
        description="A test game",
        restriction="all",
        restriction_tags="tag1,tag2",
        party_size=4,
        party_selection=False,
        xp="all",
        date=datetime(2024, 1, 1, 18, 0, tzinfo=timezone.utc),
        session_length=Decimal("3.5"),
        frequency="weekly",
        characters="with_gm",
        classification={"action": 1, "investigation": 1, "interaction": 1, "horror": 1},
        ambience=["chill", "comic"],
        complement="Some complement",
        img="img.png",
        channel="channel1",
        msg_id="msg123",
        role="role1",
        status="draft",
        special_event_id=None,
        open_to_viewers=False,
    )


def test_to_dict_basic_fields(sample_game):
    data = sample_game.to_dict()
    assert data["id"] == 1
    assert data["slug"] == "game-slug"
    assert data["type"] == "oneshot"
    assert data["party_size"] == 4
    assert isinstance(data["date"], str)  # isoformat string
    assert data["session_length"] == pytest.approx(3.5)
    assert data["classification"] == {
        "action": 1,
        "investigation": 1,
        "interaction": 1,
        "horror": 1,
    }
    assert data["ambience"] == ["chill", "comic"]
    assert "player_ids" in data
    assert data["open_to_viewers"] is False


def test_update_from_dict_updates_fields(sample_game):
    update = {
        "name": "Updated Game",
        "party_size": 6,
        "date": "2024-04-01T15:00:00",
        "session_length": 5.0,
        "status": "open",
        "slug": "should-not-update",  # protected field, should be ignored
    }
    sample_game.update_from_dict(update)
    assert sample_game.name == "Updated Game"
    assert sample_game.party_size == 6
    # "15:00" with no offset is Europe/Paris wall time (spring -> UTC+2).
    assert sample_game.date == datetime(2024, 4, 1, 13, 0, tzinfo=timezone.utc)
    assert sample_game.session_length == Decimal("5.0")
    assert sample_game.status == "open"
    assert sample_game.slug == "game-slug"  # unchanged


def test_update_from_dict_ignores_relationships_and_protected(sample_game):
    update = {
        "gm": "some gm",
        "players": ["player1", "player2"],
        "sessions": ["session1"],
        "system": 10,
        "vtt": 20,
        "special_event": 30,
        "id": 99,  # protected
    }
    sample_game.update_from_dict(update)
    # None of these should be set via update_from_dict
    assert sample_game.id == 1
    assert getattr(sample_game, "gm") != "some gm"
    assert getattr(sample_game, "players") != ["player1", "player2"]


def test_validate_classification_valid_and_invalid(sample_game):
    # Valid classification should pass
    valid = {"action": 2, "investigation": 0, "interaction": 1, "horror": 2}
    assert sample_game.validate_classification("classification", valid) == valid

    # Invalid classification: value out of range
    invalid = {"action": 3, "investigation": 0, "interaction": 1, "horror": 2}
    with pytest.raises(ValidationError):
        sample_game.validate_classification("classification", invalid)


def test_validate_party_size_valid_and_invalid(sample_game):
    # Valid party size
    assert sample_game.validate_party_size("party_size", 4) == 4
    # Invalid party size (<1)
    with pytest.raises(ValidationError):
        sample_game.validate_party_size("party_size", 0)


def test_validate_slug_valid_and_too_long(sample_game):
    # Valid slug
    assert sample_game.validate_slug("slug", "a-short-slug") == "a-short-slug"
    # A slug over MAX_SLUG_LENGTH would make "PJ_<slug>" exceed Discord's name limit
    with pytest.raises(ValidationError):
        sample_game.validate_slug("slug", "x" * 200)


def test_equality_and_inequality():
    g1 = Game(id=1, slug="slug1", name="Game1", type="oneshot", status="draft")
    g2 = Game(id=1, slug="slug1", name="Game1", type="oneshot", status="draft")
    g3 = Game(id=2, slug="slug2", name="Game2", type="campaign", status="open")

    assert g1 == g2
    assert g1 != g3


def test_equality_with_non_game_returns_notimplemented(sample_game):
    assert sample_game.__eq__("not a game") is NotImplemented

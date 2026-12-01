"""What a game's row lock protects: decisions on its current state, one transaction."""

from unittest.mock import patch

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from core.exceptions import GameFullError
from core.models import GameEvent
from core.services.game import GameService
from core.utils.logger import log_game_event
from tests.factories import GameFactory, GameSessionFactory, UserFactory


@pytest.fixture
def game(db_session, mock_discord_lookups):
    game = GameFactory(db_session, status="open", party_size=1)
    db_session.commit()
    return game


def _event(db_session, game, action):
    return db_session.query(GameEvent).filter_by(game_id=game.id, action=action).one()


def test_a_seat_taken_since_the_game_was_loaded_is_seen(db_session, game):
    other, late = UserFactory(db_session), UserFactory(db_session)
    db_session.commit()
    assert game.players == []  # loaded before the other sign-up
    db_session.execute(
        text("insert into game_players (game_id, player_id) values (:game, :user)"),
        {"game": game.id, "user": other.id},
    )
    with pytest.raises(GameFullError):
        GameService().register_player(game.slug, late.id)


def test_a_full_game_closes_in_the_registration_s_transaction(db_session, game):
    """The access grant is queued before anything commits."""
    user = UserFactory(db_session)
    service = GameService()
    with patch.object(service.outbox, "enqueue_grant_access", side_effect=RuntimeError):
        with pytest.raises(RuntimeError):
            service.register_player(game.slug, user.id)
    db_session.rollback()
    db_session.refresh(game)
    assert (game.status, game.players) == ("open", [])


def test_who_registered_a_player_is_recorded(db_session, game):
    game.party_selection = True
    user = UserFactory(db_session)
    db_session.commit()
    GameService().register_self(game.slug, user.id)
    assert "s'est inscrit·e" in _event(db_session, game, "register").description


def test_an_event_that_cannot_be_recorded_does_not_fail_the_action(db_session, game):
    with patch(
        "core.services.game_event.GameEventService.log_event",
        side_effect=OperationalError("insert", {}, Exception("down")),
    ):
        log_game_event("edit", game.id, commit=True)


def test_an_action_and_its_event_commit_together(db_session, game):
    GameService().close(game.slug)
    db_session.rollback()
    assert "fermée" in _event(db_session, game, "edit").description


def test_an_event_that_cannot_be_recorded_undoes_its_action(db_session, game):
    with patch(
        "core.services.game_event.GameEventService.log_event",
        side_effect=OperationalError("insert", {}, Exception("down")),
    ):
        with pytest.raises(OperationalError):
            GameService().close(game.slug)
    db_session.rollback()
    db_session.refresh(game)
    assert game.status == "open"


def test_a_failed_trophy_still_lets_the_archive_record_its_event(db_session, game):
    GameSessionFactory(db_session, game=game)
    db_session.commit()
    service = GameService()

    def failing_award(**_):
        db_session.execute(text("select 1 / 0"))  # aborts the transaction, like a real failure

    with patch.object(service.trophy_service, "award", side_effect=failing_award):
        service.archive(game.slug, award_trophies=True)
    assert "Échec" in _event(db_session, game, "edit").description
    assert _event(db_session, game, "archive") is not None

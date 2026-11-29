"""Tests for KudosService: thumbs-up between members who played together."""

from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

from core.exceptions import (
    DuplicateKudosError,
    NotFoundError,
    UnauthorizedError,
    ValidationError,
)
from core.services.kudos import KudosService
from tests.factories import GameFactory, GameSessionFactory, UserFactory

PAST = datetime(2025, 9, 1, 20, 0)
FUTURE = datetime.now() + timedelta(days=30)


def _played(db_session, gm, *players, start=PAST, status="open"):
    """A game run by ``gm`` with ``players``, and one session starting at ``start``."""
    game = GameFactory(db_session, gm_id=gm.id, status=status)
    game.players.extend(players)
    GameSessionFactory(db_session, game_id=game.id, start=start, end=start + timedelta(hours=3))
    db_session.flush()
    return game


@pytest.fixture
def service():
    return KudosService(discord=MagicMock())


@pytest.fixture
def table(db_session):
    """A GM and two players who played one game together."""
    gm = UserFactory(db_session, name="MJ")
    alice = UserFactory(db_session, name="Alice")
    bob = UserFactory(db_session, name="Bob")
    return gm, alice, bob, _played(db_session, gm, alice, bob)


class TestSharedGames:
    def test_players_and_their_gm_share_the_game(self, service, table):
        gm, alice, bob, game = table
        assert [g.id for g in service.shared_games(alice.id, bob.id)] == [game.id]
        assert [g.id for g in service.shared_games(alice.id, gm.id)] == [game.id]

    def test_a_game_not_played_yet_drafts_and_oneself_do_not_count(self, service, db_session):
        gm, alice = UserFactory(db_session), UserFactory(db_session)
        _played(db_session, gm, alice, start=FUTURE)
        _played(db_session, gm, alice, status="draft")

        assert service.shared_games(alice.id, gm.id) == []
        assert service.shared_games(alice.id, alice.id) == []


class TestGive:
    def test_leaves_a_kudos_with_a_trimmed_message(self, service, table):
        gm, alice, _, game = table

        kudos = service.give(alice.id, gm.id, game.id, "  Merci pour la partie !  ")

        assert (kudos.giver_id, kudos.receiver_id, kudos.game_id) == (alice.id, gm.id, game.id)
        assert kudos.message == "Merci pour la partie !"
        assert service.count_unseen(gm.id) == 1

    def test_an_empty_message_is_a_thumb_alone(self, service, table):
        gm, alice, _, game = table
        assert service.give(alice.id, gm.id, game.id, "   ").message is None

    def test_refuses_oneself_strangers_and_a_second_one(self, service, table, db_session):
        gm, alice, _, game = table
        stranger = UserFactory(db_session)

        with pytest.raises(ValidationError) as own:
            service.give(alice.id, alice.id, game.id, None)
        assert own.value.code == "SELF_KUDOS"
        with pytest.raises(UnauthorizedError) as unknown:
            service.give(stranger.id, gm.id, game.id, None)
        assert unknown.value.code == "NOT_TABLEMATE"

        service.give(alice.id, gm.id, game.id, None)
        with pytest.raises(DuplicateKudosError):
            service.give(alice.id, gm.id, game.id, "encore")

    def test_a_second_click_racing_the_first_is_a_duplicate_not_a_crash(self, service, table):
        """Both clicks pass the duplicate check; the unique constraint refuses the second."""
        gm, alice, bob, game = table
        service.give(alice.id, gm.id, game.id, None)

        with (
            patch.object(service.repo, "find", return_value=None),
            pytest.raises(DuplicateKudosError),
        ):
            service.give(alice.id, gm.id, game.id, "encore")

        assert service.summary(gm.id)["count"] == 1
        assert service.give(bob.id, gm.id, game.id, None).id

    def test_refuses_a_message_too_long(self, service, table):
        gm, alice, _, game = table
        with pytest.raises(ValidationError) as error:
            service.give(alice.id, gm.id, game.id, "x" * 281)
        assert error.value.code == "MESSAGE_TOO_LONG"


class TestChanges:
    def test_only_the_giver_rewrites_it(self, service, table):
        gm, alice, bob, game = table
        kudos = service.give(alice.id, bob.id, game.id, "Bravo")

        assert service.update(kudos.id, alice.id, "Merci").message == "Merci"
        with pytest.raises(NotFoundError):
            service.update(kudos.id, gm.id, "Pas à moi")

    def test_the_giver_or_a_moderator_deletes_it(self, service, table):
        gm, alice, bob, game = table
        first = service.give(alice.id, bob.id, game.id, None)
        second = service.give(gm.id, bob.id, game.id, None)

        with pytest.raises(NotFoundError):
            service.withdraw(first.id, bob.id)
        service.withdraw(first.id, alice.id)
        service.withdraw(second.id, bob.id, can_moderate=True)
        assert service.summary(bob.id)["count"] == 0

    def test_the_receiver_hides_it_from_others_but_not_from_themselves(self, service, table):
        gm, alice, bob, game = table
        kudos = service.give(alice.id, bob.id, game.id, "Top")

        service.set_hidden(kudos.id, bob.id, True)

        assert service.board(bob.id, gm.id, 1, 10).items == []
        assert [k.id for k in service.board(bob.id, bob.id, 1, 10).items] == [kudos.id]
        assert service.summary(bob.id) == {"count": 1, "with_message": 0}
        with pytest.raises(NotFoundError):
            service.set_hidden(kudos.id, alice.id, False)
        assert service.set_hidden(kudos.id, bob.id, False).hidden_at is None

    def test_a_report_goes_to_the_admins_and_hides_it(self, service, table):
        _, alice, bob, game = table
        kudos = service.give(alice.id, bob.id, game.id, "Méchant message")

        service.report(kudos.id, bob.id, "Pas sympa")

        service.discord.send_embed.assert_called_once()
        embed = service.discord.send_embed.call_args.args[0]
        assert "Méchant message" in embed["description"]
        assert "Pas sympa" in embed["description"]
        assert kudos.reported_at is not None and kudos.hidden_at is not None
        with pytest.raises(NotFoundError):
            service.report(kudos.id, alice.id, None)

    def test_a_report_quotes_every_line_of_the_message(self, service, table):
        _, alice, bob, game = table
        kudos = service.give(alice.id, bob.id, game.id, "Première ligne\nDeuxième ligne")

        service.report(kudos.id, bob.id, None)

        description = service.discord.send_embed.call_args.args[0]["description"]
        assert "> Première ligne\n> Deuxième ligne\n" in description


class TestToasts:
    def test_seen_one_by_one_or_all_at_once(self, service, table):
        gm, alice, bob, game = table
        first = service.give(alice.id, gm.id, game.id, None)
        service.give(bob.id, gm.id, game.id, "Merci")

        assert [k.giver_id for k in service.unseen(gm.id)] == [bob.id, alice.id]
        service.mark_seen(first.id, gm.id)
        assert service.count_unseen(gm.id) == 1
        with pytest.raises(NotFoundError):
            service.mark_seen(first.id, alice.id)
        assert service.mark_all_seen(gm.id) == 1
        assert service.unseen(gm.id) == []

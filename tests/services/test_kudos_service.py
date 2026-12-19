"""Tests for KudosService: thumbs-up between members who played together."""

import logging
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest

from config.constants import KUDOS_MESSAGE_MAX_LENGTH
from core.exceptions import (
    DuplicateKudosError,
    NotFoundError,
    UnauthorizedError,
    ValidationError,
)
from core.models import Todo
from core.services.kudos import KudosListing, KudosService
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


def _reported_by(db_session, member):
    """The admins' task a member's report became."""
    return db_session.query(Todo).filter_by(source="report", created_by_id=member.id).one()


@pytest.fixture
def service():
    return KudosService()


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

        assert service.count(gm.id) == 1
        assert service.give(bob.id, gm.id, game.id, None).id

    def test_refuses_a_message_too_long(self, service, table):
        gm, alice, _, game = table
        with pytest.raises(ValidationError) as error:
            service.give(alice.id, gm.id, game.id, "x" * (KUDOS_MESSAGE_MAX_LENGTH + 1))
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
        assert service.count(bob.id) == 0

    def test_a_rewritten_or_withdrawn_message_is_kept_in_the_log(self, service, table, caplog):
        _, alice, bob, game = table
        kudos = service.give(alice.id, bob.id, game.id, "Premier jet")
        caplog.set_level(logging.INFO, logger="core.services.kudos")

        service.update(kudos.id, alice.id, "Premier jet")
        assert "rewritten" not in caplog.text
        service.update(kudos.id, alice.id, "Version polie")
        service.withdraw(kudos.id, alice.id)

        assert f"Kudos {kudos.id} rewritten by its giver; it read: 'Premier jet'" in caplog.text
        assert f"Kudos {kudos.id} removed by its giver; it read: 'Version polie'" in caplog.text

    def test_a_report_goes_to_the_admins_and_hides_it(self, service, db_session, table):
        _, alice, bob, game = table
        kudos = service.give(alice.id, bob.id, game.id, "Méchant message")

        service.report(kudos.id, bob.id, "Pas sympa")

        todo = _reported_by(db_session, bob)
        assert todo.title == "Signalement d'un remerciement"
        assert "Méchant message" in todo.body
        assert "Motif : Pas sympa" in todo.body
        assert f"Personne concernée : {alice.name}" in todo.body
        assert [link["kind"] for link in todo.links] == ["thanks", "game", "member"]
        assert kudos.reported_at is not None and kudos.hidden_at is not None
        with pytest.raises(NotFoundError):
            service.report(kudos.id, alice.id, None)

    def test_a_report_quotes_every_line_of_the_message(self, service, db_session, table):
        _, alice, bob, game = table
        kudos = service.give(alice.id, bob.id, game.id, "Première ligne\nDeuxième ligne")

        service.report(kudos.id, bob.id, None)

        body = _reported_by(db_session, bob).body
        assert "> Première ligne\n> Deuxième ligne\n" in body


class TestLists:
    @pytest.fixture
    def thanked(self, service, db_session, table):
        """Bob thanked by Alice and the GM for two games; Alice thanked by Bob."""
        gm, alice, bob, zombies = table
        zombies.name = "Zombies"
        aliens = _played(db_session, gm, alice, bob)
        aliens.name = "Aliens"
        kudos = {
            "gm_zombies": service.give(gm.id, bob.id, zombies.id, None),
            "alice_aliens": service.give(alice.id, bob.id, aliens.id, "Bravo"),
            "alice_zombies": service.give(alice.id, bob.id, zombies.id, None),
            "to_alice": service.give(bob.id, alice.id, zombies.id, None),
        }
        return gm, alice, bob, kudos

    @staticmethod
    def _ids(pagination):
        return [k.id for k in pagination.items]

    def test_received_kudos_are_private_save_to_moderators(self, service, thanked):
        gm, alice, bob, kudos = thanked
        everything = KudosListing()

        assert len(service.received(bob.id, bob.id, everything, False).items) == 3
        assert len(service.received(bob.id, gm.id, everything, True).items) == 3
        with pytest.raises(UnauthorizedError) as error:
            service.received(bob.id, alice.id, everything, False)
        assert error.value.code == "KUDOS_PRIVATE"
        assert service.count(bob.id) == 3

    def test_received_by_date_game_or_giver(self, service, thanked):
        _, _, bob, kudos = thanked

        def order(sort):
            return self._ids(service.received(bob.id, bob.id, KudosListing(sort=sort), False))

        newest = [kudos["alice_zombies"].id, kudos["alice_aliens"].id, kudos["gm_zombies"].id]
        assert order("date") == newest
        by_game = [kudos["alice_aliens"].id, kudos["alice_zombies"].id, kudos["gm_zombies"].id]
        assert order("game") == by_game
        by_giver = [kudos["alice_zombies"].id, kudos["alice_aliens"].id, kudos["gm_zombies"].id]
        assert order("member") == by_giver
        with pytest.raises(ValidationError) as error:
            order("popularity")
        assert error.value.code == "INVALID_SORT"

    def test_sent_by_receiver_with_pages(self, service, thanked):
        _, alice, bob, kudos = thanked
        assert self._ids(service.sent(alice.id, KudosListing(sort="member", per_page=1))) == [
            kudos["alice_zombies"].id
        ]
        second = service.sent(alice.id, KudosListing(sort="member", page=2, per_page=1))
        assert (self._ids(second), second.total) == ([kudos["alice_aliens"].id], 2)
        assert self._ids(service.sent(bob.id, KudosListing(sort="game"))) == [kudos["to_alice"].id]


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

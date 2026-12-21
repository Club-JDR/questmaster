"""Tests for the GameService rules shared by the website, the API and slash commands.

``register_self`` (a player signing up), ``add_player`` / ``remove_player``
(GM/admin roster management, self-unregistration) and the status guards of
``close`` / ``reopen``.
"""

from unittest.mock import patch

import pytest

from core.exceptions import (
    DuplicateRegistrationError,
    GameClosedError,
    GameFullError,
    ValidationError,
)
from core.models import DiscordTask


@pytest.fixture
def player_roles(test_app):
    """Every user looked up holds the Discord player role, unless listed in ``non_players``."""
    player_role = test_app.config["DISCORD_PLAYER_ROLE_ID"]
    non_players: set[str] = set()
    with (
        patch(
            "core.models.user.get_user_roles",
            side_effect=lambda uid: [] if uid in non_players else [player_role],
        ),
        patch(
            "core.models.user.get_user_profile",
            return_value={"name": "Someone", "avatar": "/a.webp", "username": "someone"},
        ),
    ):
        yield non_players


def _publish(db_session, game, status="open"):
    game.status = status
    game.channel = "channel_123"
    db_session.commit()


class TestRegisterSelf:
    def test_registers_the_caller(self, db_session, sample_game, regular_user, game_service):
        _publish(db_session, sample_game)

        game = game_service.register_self(sample_game.slug, regular_user.id)

        assert regular_user in game.players

    def test_the_rules_are_accepted_first(
        self, db_session, sample_game, regular_user, game_service, published_rules
    ):
        _publish(db_session, sample_game)
        with pytest.raises(ValidationError) as exc:
            game_service.register_self(sample_game.slug, regular_user.id)
        assert exc.value.code == "RULES_NOT_ACCEPTED"

        published_rules.accept(regular_user.id, "general")
        game = game_service.register_self(sample_game.slug, regular_user.id)

        assert regular_user in game.players

    def test_a_gm_adds_a_player_who_has_not_accepted(
        self, db_session, sample_game, regular_user, game_service, published_rules, player_roles
    ):
        _publish(db_session, sample_game)

        game = game_service.add_player(sample_game.slug, regular_user.id)

        assert regular_user in game.players

    def test_gm_cannot_register(self, db_session, sample_game, game_service):
        _publish(db_session, sample_game)
        with pytest.raises(ValidationError) as exc:
            game_service.register_self(sample_game.slug, sample_game.gm_id)
        assert exc.value.code == "GM_CANNOT_REGISTER"

    @pytest.mark.parametrize("status", ["draft", "archived"])
    def test_unpublished_or_archived_game_is_refused(
        self, db_session, sample_game, regular_user, game_service, status
    ):
        sample_game.status = status
        sample_game.party_selection = True  # would otherwise bypass the status check
        db_session.commit()

        with pytest.raises(GameClosedError):
            game_service.register_self(sample_game.slug, regular_user.id)

    def test_closed_game_is_refused(self, db_session, sample_game, regular_user, game_service):
        _publish(db_session, sample_game, status="closed")
        with pytest.raises(GameClosedError):
            game_service.register_self(sample_game.slug, regular_user.id)

    def test_party_selection_bypasses_capacity(
        self, db_session, sample_game, regular_user, gm_user, game_service
    ):
        _publish(db_session, sample_game)
        sample_game.party_size = 1
        sample_game.players.append(gm_user)
        sample_game.party_selection = True
        db_session.commit()

        game = game_service.register_self(sample_game.slug, regular_user.id)

        assert regular_user in game.players

    def test_full_game_is_refused(
        self, db_session, sample_game, regular_user, gm_user, game_service
    ):
        _publish(db_session, sample_game)
        sample_game.party_size = 1
        sample_game.players.append(gm_user)
        db_session.commit()

        with pytest.raises(GameFullError):
            game_service.register_self(sample_game.slug, regular_user.id)


class TestCandidateLimit:
    """A game picking its players closes by itself at its applicant limit."""

    @pytest.fixture
    def limited_game(self, db_session, sample_game, admin_user):
        """An open game with one seat, one applicant and room for one more."""
        _publish(db_session, sample_game)
        sample_game.party_size = 1
        sample_game.party_selection = True
        sample_game.candidate_limit = 2
        sample_game.players.append(admin_user)
        db_session.commit()
        return sample_game

    def test_closes_when_reached(self, limited_game, regular_user, game_service):
        game = game_service.register_self(limited_game.slug, regular_user.id)

        assert regular_user in game.players
        assert game.status == "closed"

    def test_stays_open_below(self, db_session, limited_game, regular_user, game_service):
        limited_game.candidate_limit = 3
        db_session.commit()

        assert game_service.register_self(limited_game.slug, regular_user.id).status == "open"

    def test_closed_game_refuses_applicants(
        self, db_session, limited_game, regular_user, game_service
    ):
        limited_game.status = "closed"
        db_session.commit()

        with pytest.raises(GameClosedError):
            game_service.register_self(limited_game.slug, regular_user.id)

    def test_gm_still_adds_to_a_closed_game(
        self, db_session, limited_game, regular_user, game_service, player_roles
    ):
        limited_game.status = "closed"
        db_session.commit()

        game = game_service.add_player(limited_game.slug, regular_user.id)

        assert regular_user in game.players

    def test_reopened_game_takes_more(self, db_session, limited_game, regular_user, game_service):
        limited_game.candidate_limit = 1
        limited_game.status = "closed"
        db_session.commit()
        game_service.reopen(limited_game.slug)

        game = game_service.register_self(limited_game.slug, regular_user.id)

        assert regular_user in game.players
        assert game.status == "open"

    def test_removal_does_not_reopen(self, limited_game, regular_user, game_service):
        game_service.register_self(limited_game.slug, regular_user.id)

        game = game_service.remove_player(limited_game.slug, regular_user.id)

        assert game.status == "closed"

    def test_limit_below_the_applicants_closes(self, limited_game, game_service):
        limited_game.candidate_limit = 1

        game_service._close_if_limit_passed(limited_game)

        assert limited_game.status == "closed"

    @pytest.mark.parametrize(("limit", "status"), [(1, "closed"), (20, "open")])
    def test_editing_the_limit(self, limited_game, default_system, game_service, limit, status):
        """A limit the applicants already reach closes the game; a higher one does not."""
        data = {
            "name": limited_game.name,
            "type": limited_game.type,
            "system": default_system.id,
            "description": "d",
            "restriction": "all",
            "party_size": 1,
            "party_selection": True,
            "candidate_limit": limit,
            "xp": "all",
            "date": "2030-01-01 20:00",
            "length": "1 session",
            "session_length": 4.0,
            "characters": "with_gm",
        }

        game = game_service.update(limited_game.slug, data)

        assert game.candidate_limit == limit
        assert game.status == status

    def test_limit_below_the_seats_is_refused(self, game_service):
        data = {"party_size": 4, "party_selection": True, "candidate_limit": 3}
        with pytest.raises(ValidationError) as exc:
            game_service._parse_candidate_limit(data)
        assert exc.value.code == "CANDIDATE_LIMIT_TOO_LOW"

    def test_limit_is_dropped_without_selection(self, game_service):
        assert game_service._parse_candidate_limit({"party_size": 4, "candidate_limit": 9}) is None


class TestAddPlayer:
    def test_adds_past_capacity_and_closed_status(
        self, db_session, sample_game, regular_user, gm_user, game_service, player_roles
    ):
        _publish(db_session, sample_game, status="closed")
        sample_game.party_size = 1
        sample_game.players.append(gm_user)
        db_session.commit()

        game = game_service.add_player(sample_game.slug, regular_user.id)

        assert regular_user in game.players

    def test_unknown_member_gets_a_user_row(
        self, db_session, sample_game, game_service, player_roles
    ):
        _publish(db_session, sample_game)

        game = game_service.add_player(sample_game.slug, "999000000000000001")

        assert "999000000000000001" in {p.id for p in game.players}

    def test_non_player_is_refused(
        self, db_session, sample_game, regular_user, game_service, player_roles
    ):
        _publish(db_session, sample_game)
        player_roles.add(regular_user.id)

        with pytest.raises(ValidationError) as exc:
            game_service.add_player(sample_game.slug, regular_user.id)
        assert exc.value.code == "NOT_A_PLAYER"

    def test_gm_is_refused(self, db_session, sample_game, game_service, player_roles):
        _publish(db_session, sample_game)
        with pytest.raises(ValidationError) as exc:
            game_service.add_player(sample_game.slug, sample_game.gm_id)
        assert exc.value.code == "GM_CANNOT_REGISTER"

    def test_archived_game_is_refused(
        self, db_session, sample_game, regular_user, game_service, player_roles
    ):
        sample_game.status = "archived"
        db_session.commit()
        with pytest.raises(ValidationError) as exc:
            game_service.add_player(sample_game.slug, regular_user.id)
        assert exc.value.code == "GAME_ARCHIVED"

    def test_duplicate_is_refused(
        self, db_session, sample_game, regular_user, game_service, player_roles
    ):
        _publish(db_session, sample_game)
        sample_game.players.append(regular_user)
        db_session.commit()
        with pytest.raises(DuplicateRegistrationError):
            game_service.add_player(sample_game.slug, regular_user.id)


class TestRemovePlayer:
    def test_removes_the_player(self, db_session, sample_game, regular_user, game_service):
        _publish(db_session, sample_game)
        sample_game.players.append(regular_user)
        db_session.commit()

        game = game_service.remove_player(sample_game.slug, regular_user.id)

        assert regular_user not in game.players

    def test_not_registered(self, db_session, sample_game, regular_user, game_service):
        _publish(db_session, sample_game)
        with pytest.raises(ValidationError) as exc:
            game_service.remove_player(sample_game.slug, regular_user.id)
        assert exc.value.code == "NOT_REGISTERED"

    def test_archived_roster_is_final(self, db_session, sample_game, regular_user, game_service):
        sample_game.status = "archived"
        sample_game.players.append(regular_user)
        db_session.commit()

        with pytest.raises(ValidationError) as exc:
            game_service.remove_player(sample_game.slug, regular_user.id)

        assert exc.value.code == "GAME_ARCHIVED"
        assert regular_user in sample_game.players


def _tasks(db_session, game):
    return db_session.query(DiscordTask).filter_by(game_id=game.id).count()


class TestArchivedRosterCorrection:
    """``allow_archived``: an admin fixes an archived game's roster, record only."""

    def _archive(self, db_session, game, party_size=4):
        game.status = "archived"
        game.channel = "deleted_channel"
        game.role = "deleted_role"
        game.party_size = party_size
        db_session.commit()

    def test_add_keeps_it_archived_without_discord(
        self, db_session, sample_game, regular_user, game_service, player_roles
    ):
        self._archive(db_session, sample_game, party_size=1)
        before = _tasks(db_session, sample_game)

        game = game_service.add_player(sample_game.slug, regular_user.id, allow_archived=True)

        assert regular_user in game.players
        assert game.status == "archived"  # full, but never auto-closed
        assert _tasks(db_session, sample_game) == before

    def test_remove_without_discord(
        self, db_session, sample_game, regular_user, game_service, player_roles
    ):
        self._archive(db_session, sample_game)
        sample_game.players.append(regular_user)
        db_session.commit()
        before = _tasks(db_session, sample_game)

        game = game_service.remove_player(sample_game.slug, regular_user.id, allow_archived=True)

        assert regular_user not in game.players
        assert game.status == "archived"
        assert _tasks(db_session, sample_game) == before

    def test_other_rules_still_apply(
        self, db_session, sample_game, regular_user, game_service, player_roles
    ):
        self._archive(db_session, sample_game)
        player_roles.add(regular_user.id)
        with pytest.raises(ValidationError) as exc:
            game_service.add_player(sample_game.slug, regular_user.id, allow_archived=True)
        assert exc.value.code == "NOT_A_PLAYER"


class TestStatusGuards:
    @pytest.mark.parametrize("action", ["close", "reopen"])
    @pytest.mark.parametrize("status", ["draft", "archived"])
    def test_draft_and_archived_are_refused(
        self, db_session, sample_game, game_service, action, status
    ):
        sample_game.status = status
        db_session.commit()

        with pytest.raises(ValidationError) as exc:
            getattr(game_service, action)(sample_game.slug)

        assert exc.value.code == "INVALID_STATUS"
        assert sample_game.status == status

    @pytest.mark.parametrize(("action", "status"), [("close", "closed"), ("reopen", "open")])
    def test_same_status_is_a_no_op(self, db_session, sample_game, game_service, action, status):
        _publish(db_session, sample_game, status=status)

        game = getattr(game_service, action)(sample_game.slug)

        assert game.status == status
        assert game_service.outbox.drain() == 0  # no announcement refresh enqueued

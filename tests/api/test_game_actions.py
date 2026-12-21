"""Tests for the Phase 4 game endpoints: lifecycle, registrations, sessions.

Run against the real database through the real services (Discord role lookups
patched, outbox left undrained), so they check the wiring end to end: auth,
body validation, service rules and the JSON error envelope.
"""

from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

from core.models import GameEvent, GameSession, GameViewer
from tests.api.conftest import make_jwt_token
from tests.constants import TEST_ADMIN_USER_ID, TEST_GM_USER_ID, TEST_REGULAR_USER_ID
from tests.factories import GameFactory, GameSessionFactory

FAR_FUTURE = datetime(2031, 3, 1, 20, 0)


@pytest.fixture
def game(db_session, default_system, mock_discord_lookups):
    """An open one-shot run by the GM test user, with a Discord channel."""
    return GameFactory(
        db_session,
        gm_id=TEST_GM_USER_ID,
        system_id=default_system.id,
        status="open",
        channel="channel_123",
        date=FAR_FUTURE,
        open_to_viewers=True,
    )


def _player_ids(response):
    return {p["id"] for p in response.get_json()["players"]}


class TestAuthorization:
    """Every write endpoint needs a JWT; GM-only ones refuse other users."""

    @pytest.mark.parametrize(
        ("method", "path"),
        [
            ("post", "/games/x/publish/"),
            ("post", "/games/x/close/"),
            ("post", "/games/x/reopen/"),
            ("post", "/games/x/pause/"),
            ("post", "/games/x/resume/"),
            ("post", "/games/x/archive/"),
            ("post", "/games/x/register/"),
            ("post", "/games/x/unregister/"),
            ("post", "/games/x/follow/"),
            ("post", "/games/x/unfollow/"),
            ("put", "/games/x/players/1/"),
            ("delete", "/games/x/players/1/"),
            ("post", "/games/x/sessions/"),
            ("patch", "/games/x/sessions/1/"),
            ("delete", "/games/x/sessions/1/"),
            ("get", "/users/me/preferences/"),
            ("put", "/users/me/preferences/"),
            ("get", "/users/me/game-form-defaults/"),
            ("get", "/games/x/branch-defaults/"),
        ],
    )
    def test_requires_a_token(self, api_client, method, path):
        response = getattr(api_client, method)(f"/api/v1{path}", json={})
        assert response.status_code == 403
        assert response.get_json()["code"] == "UNAUTHORIZED"

    @pytest.mark.parametrize(
        ("method", "path", "body"),
        [
            ("post", "close/", None),
            ("post", "archive/", None),
            ("put", f"players/{TEST_REGULAR_USER_ID}/", None),
            ("post", "sessions/", {"start": "2031-03-02T20:00", "end": "2031-03-02T23:00"}),
        ],
    )
    def test_other_users_cannot_manage(
        self, api_client, auth_headers_user, game, method, path, body
    ):
        response = getattr(api_client, method)(
            f"/api/v1/games/{game.slug}/{path}", json=body, headers=auth_headers_user
        )
        assert response.status_code == 403
        assert response.get_json()["details"]["action"] == "modify_game"

    def test_unknown_game(self, api_client, auth_headers_gm, mock_discord_lookups):
        response = api_client.post("/api/v1/games/no-such-game/close/", headers=auth_headers_gm)
        assert response.status_code == 404


class TestLifecycle:
    def test_close_then_reopen(self, api_client, auth_headers_gm, game):
        response = api_client.post(f"/api/v1/games/{game.slug}/close/", headers=auth_headers_gm)
        assert response.status_code == 200
        assert response.get_json()["status"] == "closed"

        response = api_client.post(f"/api/v1/games/{game.slug}/reopen/", headers=auth_headers_gm)
        assert response.get_json()["status"] == "open"

    def test_admin_may_manage_any_game(self, api_client, auth_headers_admin, game):
        response = api_client.post(f"/api/v1/games/{game.slug}/close/", headers=auth_headers_admin)
        assert response.status_code == 200

    def test_closing_a_draft_is_refused(self, api_client, auth_headers_gm, game, db_session):
        game.status = "draft"
        db_session.commit()

        response = api_client.post(f"/api/v1/games/{game.slug}/close/", headers=auth_headers_gm)

        assert response.status_code == 400
        assert response.get_json()["code"] == "INVALID_STATUS"

    def test_pause_then_resume(self, api_client, auth_headers_gm, game, db_session):
        game.type = "campaign"
        db_session.commit()
        url = f"/api/v1/games/{game.slug}"

        response = api_client.post(
            f"{url}/pause/", json={"until": "2099-01-10"}, headers=auth_headers_gm
        )
        assert response.status_code == 200
        data = response.get_json()
        assert data["paused_until"] == "2099-01-10"
        assert data["paused_at"] is not None
        assert data["status"] == "open"

        response = api_client.post(f"{url}/pause/", headers=auth_headers_gm)
        assert response.get_json()["paused_until"] is None

        response = api_client.post(f"{url}/resume/", headers=auth_headers_gm)
        assert response.get_json()["paused_at"] is None

    @pytest.mark.parametrize(
        ("kind", "body", "code"),
        [
            ("oneshot", None, "NOT_A_CAMPAIGN"),
            ("campaign", {"until": "2020-01-10"}, "INVALID_PAUSE_DATE"),
            ("campaign", {"until": "10/01/2099"}, "VALIDATION_ERROR"),
        ],
    )
    def test_pause_refusals(self, api_client, auth_headers_gm, game, db_session, kind, body, code):
        game.type = kind
        db_session.commit()

        response = api_client.post(
            f"/api/v1/games/{game.slug}/pause/", json=body, headers=auth_headers_gm
        )

        assert response.status_code == 400
        assert response.get_json()["code"] == code

    @pytest.mark.parametrize(
        "action",
        ["publish", "discord-setup/retry", "close", "reopen", "pause", "resume", "archive"],
    )
    def test_refused_while_viewing_as_the_gm(
        self, test_app, api_client, admin_user, game, db_session, action
    ):
        game.type = "campaign"
        db_session.commit()
        token = make_jwt_token(
            test_app, TEST_GM_USER_ID, act={"sub": admin_user.id, "name": admin_user.name}
        )

        response = api_client.post(
            f"/api/v1/games/{game.slug}/{action}/",
            json={},
            headers={"Authorization": f"Bearer {token}"},
        )

        assert (response.status_code, response.get_json()["code"]) == (403, "VIEWING_AS")
        db_session.refresh(game)
        assert (game.status, game.paused_at) == ("open", None)

    @pytest.mark.parametrize("action", ["pause", "resume"])
    def test_only_the_gm_may_pause(self, api_client, auth_headers_user, game, action):
        response = api_client.post(
            f"/api/v1/games/{game.slug}/{action}/", headers=auth_headers_user
        )
        assert response.status_code == 403

    def test_archive_without_trophies(self, api_client, auth_headers_gm, game, db_session):
        response = api_client.post(
            f"/api/v1/games/{game.slug}/archive/",
            json={"award_trophies": False},
            headers=auth_headers_gm,
        )
        assert response.status_code == 200
        data = response.get_json()
        assert data["status"] == "archived"
        assert data["trophies_awarded"] is False

    @patch("qm.api.lifecycle.game_service")
    @patch("qm.api.lifecycle.load_current_user")
    def test_publish_forwards_options(self, mock_user, mock_service, api_client, auth_headers_gm):
        mock_user.return_value = MagicMock(id=TEST_GM_USER_ID, is_admin=False)
        mock_service.get_by_slug.return_value = MagicMock(
            gm_id=TEST_GM_USER_ID, to_dict=MagicMock(return_value={"status": "closed"})
        )
        mock_service.discord_sync.return_value = "pending"

        response = api_client.post(
            "/api/v1/games/draft-game/publish/",
            json={"silent": True, "allow_past_date": True},
            headers=auth_headers_gm,
        )

        assert response.status_code == 200
        mock_service.publish.assert_called_once_with(
            "draft-game", silent=True, user_id=TEST_GM_USER_ID, allow_past_date=True
        )
        assert response.get_json()["discord_sync"] == "pending"

    @patch("qm.api.lifecycle.game_service")
    @patch("qm.api.lifecycle.load_current_user")
    def test_publish_body_is_optional(self, mock_user, mock_service, api_client, auth_headers_gm):
        mock_user.return_value = MagicMock(id=TEST_GM_USER_ID, is_admin=False)
        mock_service.get_by_slug.return_value = MagicMock(
            gm_id=TEST_GM_USER_ID, to_dict=MagicMock(return_value={})
        )
        mock_service.discord_sync.return_value = "pending"

        response = api_client.post("/api/v1/games/draft-game/publish/", headers=auth_headers_gm)

        assert response.status_code == 200
        assert mock_service.publish.call_args.kwargs["silent"] is False

    def test_publish_past_date_needs_confirmation(
        self, api_client, auth_headers_gm, game, db_session
    ):
        game.status = "draft"
        game.channel = None
        game.date = game.date.replace(year=2020)
        db_session.commit()

        response = api_client.post(f"/api/v1/games/{game.slug}/publish/", headers=auth_headers_gm)

        assert response.status_code == 409
        assert response.get_json()["code"] == "PAST_DATE"

    def test_invalid_option_type(self, api_client, auth_headers_gm, game):
        response = api_client.post(
            f"/api/v1/games/{game.slug}/archive/",
            json={"award_trophies": "maybe"},
            headers=auth_headers_gm,
        )
        assert response.status_code == 400
        assert "award_trophies" in response.get_json()["details"]["fields"]


class TestRegistration:
    def test_register_then_unregister(self, api_client, auth_headers_user, game):
        response = api_client.post(
            f"/api/v1/games/{game.slug}/register/", headers=auth_headers_user
        )
        assert response.status_code == 200
        assert TEST_REGULAR_USER_ID in _player_ids(response)

        response = api_client.post(
            f"/api/v1/games/{game.slug}/unregister/", headers=auth_headers_user
        )
        assert response.status_code == 200
        assert TEST_REGULAR_USER_ID not in _player_ids(response)

    def test_register_twice_conflicts(self, api_client, auth_headers_user, game):
        api_client.post(f"/api/v1/games/{game.slug}/register/", headers=auth_headers_user)
        response = api_client.post(
            f"/api/v1/games/{game.slug}/register/", headers=auth_headers_user
        )
        assert response.status_code == 409
        assert response.get_json()["code"] == "DUPLICATE_REGISTRATION"

    def test_gm_cannot_register(self, api_client, auth_headers_gm, game):
        response = api_client.post(f"/api/v1/games/{game.slug}/register/", headers=auth_headers_gm)
        assert response.status_code == 400
        assert response.get_json()["code"] == "GM_CANNOT_REGISTER"

    def test_closed_game_refuses(self, api_client, auth_headers_user, game, db_session):
        game.status = "closed"
        db_session.commit()
        response = api_client.post(
            f"/api/v1/games/{game.slug}/register/", headers=auth_headers_user
        )
        assert response.status_code == 409
        assert response.get_json()["code"] == "GAME_CLOSED"

    def test_unregister_when_not_registered(self, api_client, auth_headers_user, game):
        response = api_client.post(
            f"/api/v1/games/{game.slug}/unregister/", headers=auth_headers_user
        )
        assert response.status_code == 400
        assert response.get_json()["code"] == "NOT_REGISTERED"

    def test_follow_then_unfollow(self, api_client, auth_headers_user, game, db_session):
        response = api_client.post(f"/api/v1/games/{game.slug}/follow/", headers=auth_headers_user)
        assert response.status_code == 200
        assert db_session.query(GameViewer).filter_by(game_id=game.id).count() == 1

        response = api_client.post(
            f"/api/v1/games/{game.slug}/unfollow/", headers=auth_headers_user
        )
        assert response.status_code == 200
        assert db_session.query(GameViewer).filter_by(game_id=game.id).count() == 0

    def test_follow_closed_to_viewers(self, api_client, auth_headers_user, game, db_session):
        game.open_to_viewers = False
        db_session.commit()
        response = api_client.post(f"/api/v1/games/{game.slug}/follow/", headers=auth_headers_user)
        assert response.status_code == 400


class TestPlayerManagement:
    def test_gm_adds_and_removes_a_player(self, api_client, auth_headers_gm, game):
        path = f"/api/v1/games/{game.slug}/players/{TEST_REGULAR_USER_ID}/"

        response = api_client.put(path, headers=auth_headers_gm)
        assert response.status_code == 200
        assert TEST_REGULAR_USER_ID in _player_ids(response)

        response = api_client.delete(path, headers=auth_headers_gm)
        assert response.status_code == 200
        assert TEST_REGULAR_USER_ID not in _player_ids(response)

    def test_add_past_capacity(self, api_client, auth_headers_gm, game, db_session, admin_user):
        game.party_size = 1
        game.players.append(admin_user)
        db_session.commit()

        response = api_client.put(
            f"/api/v1/games/{game.slug}/players/{TEST_REGULAR_USER_ID}/", headers=auth_headers_gm
        )

        assert response.status_code == 200
        assert _player_ids(response) == {TEST_ADMIN_USER_ID, TEST_REGULAR_USER_ID}

    def test_non_player_member_is_refused(
        self, api_client, auth_headers_gm, game, mock_discord_lookups
    ):
        mock_discord_lookups[TEST_REGULAR_USER_ID] = []
        response = api_client.put(
            f"/api/v1/games/{game.slug}/players/{TEST_REGULAR_USER_ID}/", headers=auth_headers_gm
        )
        assert response.status_code == 400
        assert response.get_json()["code"] == "NOT_A_PLAYER"

    def test_archived_roster_is_final(self, api_client, auth_headers_gm, game, db_session):
        game.status = "archived"
        db_session.commit()
        response = api_client.put(
            f"/api/v1/games/{game.slug}/players/{TEST_REGULAR_USER_ID}/", headers=auth_headers_gm
        )
        assert response.status_code == 400
        assert response.get_json()["code"] == "GAME_ARCHIVED"


class TestSessions:
    def test_create_update_delete(self, api_client, auth_headers_gm, game, db_session):
        base = f"/api/v1/games/{game.slug}/sessions/"

        response = api_client.post(
            base,
            json={"start": "2031-03-08T20:00", "end": "2031-03-08T23:30"},
            headers=auth_headers_gm,
        )
        assert response.status_code == 201
        session = response.get_json()
        # Offset-less input is Europe/Paris wall-clock time (UTC+1 in March).
        assert session["start"] == "2031-03-08T19:00:00+00:00"
        assert session["game_id"] == game.id

        response = api_client.patch(
            f"{base}{session['id']}/",
            json={"end": "2031-03-09T00:30:00+00:00"},
            headers=auth_headers_gm,
        )
        assert response.status_code == 200
        assert response.get_json()["start"] == session["start"]  # kept
        assert response.get_json()["end"] == "2031-03-09T00:30:00+00:00"

        response = api_client.delete(f"{base}{session['id']}/", headers=auth_headers_gm)
        assert response.status_code == 204
        assert db_session.get(GameSession, session["id"]) is None

        actions = [
            e.action
            for e in db_session.query(GameEvent).filter_by(game_id=game.id).order_by(GameEvent.id)
        ]
        assert actions[-3:] == ["create-session", "edit-session", "delete-session"]

    def test_end_before_start(self, api_client, auth_headers_gm, game):
        response = api_client.post(
            f"/api/v1/games/{game.slug}/sessions/",
            json={"start": "2031-03-08T20:00", "end": "2031-03-08T19:00"},
            headers=auth_headers_gm,
        )
        assert response.status_code == 400

    def test_missing_start(self, api_client, auth_headers_gm, game):
        response = api_client.post(
            f"/api/v1/games/{game.slug}/sessions/",
            json={"end": "2031-03-08T20:00"},
            headers=auth_headers_gm,
        )
        assert response.status_code == 400
        assert "start" in response.get_json()["details"]["fields"]

    def test_end_from_the_duration(self, api_client, auth_headers_gm, game):
        base = f"/api/v1/games/{game.slug}/sessions/"
        start = datetime.fromisoformat("2031-03-08T19:00:00+00:00")

        created = api_client.post(
            base, json={"start": "2031-03-08T20:00"}, headers=auth_headers_gm
        ).get_json()
        assert datetime.fromisoformat(created["end"]) == start + timedelta(
            hours=float(game.session_length)
        )

        path = f"{base}{created['id']}/"
        edited = api_client.patch(path, json={"duration": "2h30"}, headers=auth_headers_gm)
        assert edited.get_json()["end"] == "2031-03-08T21:30:00+00:00"

        both = {"duration": "2h30", "end": "2031-03-08T21:00"}
        edited = api_client.patch(path, json=both, headers=auth_headers_gm)
        assert edited.get_json()["end"] == "2031-03-08T20:00:00+00:00"

        refused = api_client.patch(path, json={"duration": "longue"}, headers=auth_headers_gm)
        assert refused.status_code == 400
        assert refused.get_json()["code"] == "INVALID_DURATION"

    def test_overlap_conflicts(self, api_client, auth_headers_gm, game, db_session):
        GameSessionFactory(
            db_session,
            game_id=game.id,
            start=FAR_FUTURE + timedelta(days=7),
            end=FAR_FUTURE + timedelta(days=7, hours=3),
        )
        response = api_client.post(
            f"/api/v1/games/{game.slug}/sessions/",
            json={"start": "2031-03-08T21:00", "end": "2031-03-08T22:00"},
            headers=auth_headers_gm,
        )
        assert response.status_code == 409
        assert response.get_json()["code"] == "SESSION_CONFLICT"

    def test_draft_is_refused(self, api_client, auth_headers_gm, game, db_session):
        game.status = "draft"
        db_session.commit()
        response = api_client.post(
            f"/api/v1/games/{game.slug}/sessions/",
            json={"start": "2031-03-08T20:00", "end": "2031-03-08T23:00"},
            headers=auth_headers_gm,
        )
        assert response.status_code == 400
        assert response.get_json()["code"] == "GAME_DRAFT"

    def test_foreign_session_is_not_found(
        self, api_client, auth_headers_gm, game, db_session, default_system
    ):
        other = GameFactory(db_session, gm_id=TEST_ADMIN_USER_ID, system_id=default_system.id)
        foreign = GameSessionFactory(db_session, game_id=other.id)

        response = api_client.delete(
            f"/api/v1/games/{game.slug}/sessions/{foreign.id}/", headers=auth_headers_gm
        )

        assert response.status_code == 404
        assert db_session.get(GameSession, foreign.id) is not None


class TestPreferences:
    def test_round_trip(self, api_client, auth_headers_gm, mock_discord_lookups, db_session):
        response = api_client.put(
            "/api/v1/users/me/preferences/",
            json={
                "game_defaults": {
                    "type": "campaign",
                    "system_id": 3,
                    "party_size": 5,
                    "ambience": ["epic", "bogus"],
                    "xp": "nonsense",
                }
            },
            headers=auth_headers_gm,
        )
        assert response.status_code == 200
        saved = response.get_json()["game_defaults"]
        assert saved["type"] == "campaign"
        assert saved["system_id"] == 3
        assert saved["party_size"] == 5
        assert saved["ambience"] == ["epic"]
        assert "xp" not in saved  # invalid → cleared

        response = api_client.get("/api/v1/users/me/preferences/", headers=auth_headers_gm)
        assert response.get_json()["game_defaults"] == saved

    def test_gm_only(self, api_client, auth_headers_user, mock_discord_lookups):
        response = api_client.get("/api/v1/users/me/preferences/", headers=auth_headers_user)
        assert response.status_code == 403

    @pytest.mark.parametrize(
        "body", [{}, {"game_defaults": "x"}, {"game_defaults": {"party_size": "x"}}]
    )
    def test_invalid_body(self, api_client, auth_headers_gm, mock_discord_lookups, body):
        response = api_client.put(
            "/api/v1/users/me/preferences/", json=body, headers=auth_headers_gm
        )
        assert response.status_code == 400


class TestFormDefaults:
    """Starting values of the game form: a new game, and "One-shot ponctuel"."""

    def test_new_game(
        self, db_session, api_client, auth_headers_gm, gm_user, mock_discord_lookups
    ):
        gm_user.game_defaults = {"description": "Ma trame", "session_length": 4.0}
        db_session.flush()

        response = api_client.get("/api/v1/users/me/game-form-defaults/", headers=auth_headers_gm)

        assert response.status_code == 200
        body = response.get_json()
        assert body["description"] == "Ma trame"
        assert body["session_length"] == 4.0
        assert body["party_size"] == 4
        assert body["system_id"] is None
        assert body["ambience"] == []

    def test_new_game_gm_only(self, api_client, auth_headers_user, mock_discord_lookups):
        response = api_client.get(
            "/api/v1/users/me/game-form-defaults/", headers=auth_headers_user
        )
        assert response.status_code == 403

    def test_branch(self, api_client, auth_headers_gm, game, mock_discord_lookups, db_session):
        game.type = "campaign"
        db_session.flush()

        response = api_client.get(
            f"/api/v1/games/{game.slug}/branch-defaults/", headers=auth_headers_gm
        )

        assert response.status_code == 200
        body = response.get_json()
        assert body["source"] == {"slug": game.slug, "name": game.name}
        assert body["defaults"]["type"] == "oneshot"
        assert body["defaults"]["system_id"] == game.system_id
        assert body["defaults"]["party_selection"] is True

    def test_branch_refuses_a_oneshot(
        self, api_client, auth_headers_gm, game, mock_discord_lookups
    ):
        response = api_client.get(
            f"/api/v1/games/{game.slug}/branch-defaults/", headers=auth_headers_gm
        )
        assert response.status_code == 409
        assert response.get_json()["code"] == "GAME_NOT_BRANCHABLE"

    def test_branch_is_for_the_gm(self, api_client, auth_headers_user, game, mock_discord_lookups):
        response = api_client.get(
            f"/api/v1/games/{game.slug}/branch-defaults/", headers=auth_headers_user
        )
        assert response.status_code == 403

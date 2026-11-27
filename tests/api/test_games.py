"""Tests for the game API endpoints."""

from datetime import date, datetime, time
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from core.exceptions import GamePostingBlockedError, NotFoundError
from core.repositories.base import Pagination
from tests.constants import TEST_REGULAR_USER_ID
from tests.factories import GameFactory, GameSessionFactory

VALID_GAME_PAYLOAD = {
    "name": "Test Game",
    "type": "oneshot",
    "system_id": 1,
    "description": "A thrilling adventure.",
    "restriction": "all",
    "party_size": 4,
    "xp": "all",
    "date": "2026-07-01T20:00:00",
    "length": "1 session",
    "session_length": 3.5,
    "characters": "with_gm",
}

# Mimics Game.to_dict() output for an existing game (used for PATCH merges).
FULL_GAME_DICT = {
    "id": 1,
    "slug": "existing-game",
    "status": "draft",
    "name": "Existing Game",
    "type": "oneshot",
    "special_event_id": None,
    "system_id": 1,
    "vtt_id": None,
    "description": "desc",
    "restriction": "all",
    "restriction_tags": None,
    "party_size": 4,
    "party_selection": False,
    "xp": "all",
    "date": "2026-07-01T20:00:00",
    "length": "1 session",
    "session_length": 3.0,
    "frequency": None,
    "characters": "with_gm",
    "classification": {},
    "ambience": [],
    "complement": None,
    "img": None,
}


def _mock_user(user_id="gm-123", *, is_gm=True, is_admin=False):
    """Build a mock authenticated user with the given roles."""
    user = MagicMock()
    user.id = user_id
    user.is_gm = is_gm
    user.is_admin = is_admin
    return user


class TestListGames:
    """Tests for GET /api/v1/games/."""

    def test_public_cards(
        self, api_client, db_session, default_system, gm_user, regular_user, mock_discord_lookups
    ):
        """Anonymous callers get the open games as cards: public GM, player count, date."""
        name = f"Carte publique {uuid4().hex[:8]}"
        game = GameFactory(
            db_session,
            name=name,
            gm_id=gm_user.id,
            system_id=default_system.id,
            status="open",
            date=datetime(2031, 3, 1, 20, 0),
        )
        game.players.append(regular_user)
        GameSessionFactory(
            db_session,
            game_id=game.id,
            start=datetime(2031, 3, 8, 20, 0),
            end=datetime(2031, 3, 8, 23, 0),
        )
        GameFactory(
            db_session,
            name=f"{name} brouillon",
            gm_id=gm_user.id,
            system_id=default_system.id,
            status="draft",
        )
        db_session.flush()

        response = api_client.get(f"/api/v1/games/?name={name}&status=open&status=draft")

        assert response.status_code == 200
        data = response.get_json()
        assert [item["slug"] for item in data["items"]] == [game.slug]  # no draft
        card = data["items"][0]
        assert set(card["gm"]) == {"id", "name", "avatar"}
        assert card["system"]["name"] == default_system.name
        assert card["vtt"] is None
        assert card["special_event"] is None
        assert card["player_count"] == 1
        assert card["display_date"].startswith("2031-03-08")
        assert "players" not in card

    @patch("qm.api.games.game_service")
    def test_anonymous_has_no_user_payload(self, mock_service, api_client):
        """Without a token the repository gets no payload (published games only)."""
        mock_service.search.return_value = Pagination(items=[], total=0, page=1, per_page=12)
        api_client.get("/api/v1/games/")
        assert mock_service.search.call_args[0][3] is None

    @patch("qm.api.games.game_service")
    def test_passes_filters_to_service(self, mock_service, api_client, auth_headers_user):
        """Query parameters are passed as filters to the service."""
        mock_service.search.return_value = Pagination(items=[], total=0, page=1, per_page=20)

        api_client.get(
            "/api/v1/games/?status=open&type=oneshot&name=dragon&system_id=1",
            headers=auth_headers_user,
        )

        call_args = mock_service.search.call_args
        filters = call_args[0][0]
        assert filters["status"] == ["open"]
        assert filters["game_type"] == ["oneshot"]
        assert filters["name"] == "dragon"
        assert filters["system_id"] == 1

    @patch("qm.api.games.game_service")
    def test_passes_schedule_filters_typed(self, mock_service, api_client):
        """Dates, times, weekdays, frequencies and the GM's name reach the service typed."""
        mock_service.search.return_value = Pagination(items=[], total=0, page=1, per_page=20)

        api_client.get(
            "/api/v1/games/?after=2026-12-01&before=2026-12-31&from_time=19:00&to_time=23:30"
            "&weekday=6&weekday=7&frequency=weekly&gm=%20Ombre%20"
        )

        filters = mock_service.search.call_args[0][0]
        assert filters["after"] == date(2026, 12, 1)
        assert filters["before"] == date(2026, 12, 31)
        assert filters["from_time"] == time(19, 0)
        assert filters["to_time"] == time(23, 30)
        assert filters["weekdays"] == [6, 7]
        assert filters["frequency"] == ["weekly"]
        assert filters["gm_name"] == "Ombre"

    @pytest.mark.parametrize(
        "query",
        ["after=demain", "from_time=19h", "weekday=8", "frequency=daily"],
    )
    @patch("qm.api.games.game_service")
    def test_refuses_a_malformed_schedule_filter(self, mock_service, api_client, query):
        """A malformed date, time, weekday or frequency is a 400, not an ignored filter."""
        response = api_client.get(f"/api/v1/games/?{query}")

        assert response.status_code == 400
        assert response.get_json()["code"] == "VALIDATION_ERROR"
        mock_service.search.assert_not_called()

    @patch("qm.api.games.settings_service")
    @patch("qm.api.games.game_service")
    def test_default_pagination(self, mock_service, mock_settings, api_client, auth_headers_user):
        """Default pagination is page 1 of the card-grid page size setting."""
        mock_settings.get_games_per_page.return_value = 9
        mock_service.search.return_value = Pagination(items=[], total=0, page=1, per_page=9)

        response = api_client.get("/api/v1/games/", headers=auth_headers_user)

        call_args = mock_service.search.call_args
        assert call_args[0][1] == 1  # page
        assert call_args[0][2] == 9  # per_page
        assert response.get_json()["per_page"] == 9

    @patch("qm.api.games.game_service")
    def test_custom_pagination(self, mock_service, api_client, auth_headers_user):
        """Custom page and per_page are forwarded."""
        mock_service.search.return_value = Pagination(items=[], total=0, page=1, per_page=20)

        api_client.get("/api/v1/games/?page=3&per_page=50", headers=auth_headers_user)

        call_args = mock_service.search.call_args
        assert call_args[0][1] == 3  # page
        assert call_args[0][2] == 50  # per_page

    @patch("qm.api.games.game_service")
    def test_user_payload_from_jwt(self, mock_service, api_client, auth_headers_user):
        """The payload names the caller only: drafts never depend on a role."""
        mock_service.search.return_value = Pagination(items=[], total=0, page=1, per_page=20)

        api_client.get("/api/v1/games/", headers=auth_headers_user)

        assert mock_service.search.call_args[0][3] == {"user_id": TEST_REGULAR_USER_ID}

    @patch("qm.api.games.game_service")
    def test_mine_and_events_reach_the_service(self, mock_service, api_client, auth_headers_user):
        """``mine`` names the caller's roles, ``special_event_id`` repeats."""
        mock_service.search.return_value = Pagination(items=[], total=0, page=1, per_page=20)

        api_client.get(
            "/api/v1/games/?mine=gm&mine=player&special_event_id=3&special_event_id=4",
            headers=auth_headers_user,
        )

        filters = mock_service.search.call_args[0][0]
        assert filters["mine"] == {"user_id": TEST_REGULAR_USER_ID, "roles": ["gm", "player"]}
        assert filters["special_event_ids"] == [3, 4]

    @pytest.mark.parametrize("query, authed", [("mine=gm", False), ("mine=spectator", True)])
    @patch("qm.api.games.game_service")
    def test_refuses_mine_anonymous_or_unknown(
        self, mock_service, api_client, auth_headers_user, query, authed
    ):
        """``mine`` needs a token and a known role."""
        headers = auth_headers_user if authed else {}

        response = api_client.get(f"/api/v1/games/?{query}", headers=headers)

        assert response.status_code == 400
        assert response.get_json()["details"]["field"] == "mine"
        mock_service.search.assert_not_called()

    def test_mine_lists_the_callers_games(
        self, api_client, db_session, auth_headers_gm, gm_user, regular_user, mock_discord_lookups
    ):
        """End to end: the GM's own games, as GM or player, drafts included."""
        tag = uuid4().hex[:8]
        run = GameFactory(db_session, name=f"Mine {tag} a", gm_id=gm_user.id, status="draft")
        played = GameFactory(
            db_session, name=f"Mine {tag} b", gm_id=regular_user.id, status="open"
        )
        played.players.append(gm_user)
        GameFactory(db_session, name=f"Mine {tag} c", gm_id=regular_user.id, status="open")
        db_session.flush()

        response = api_client.get(
            f"/api/v1/games/?name=Mine {tag}&mine=gm&mine=player&status=open&status=draft",
            headers=auth_headers_gm,
        )

        assert {item["slug"] for item in response.get_json()["items"]} == {run.slug, played.slug}


class TestGetGame:
    """Tests for GET /api/v1/games/<slug>/."""

    def test_requires_auth(self, api_client):
        """Endpoint requires authentication."""
        response = api_client.get("/api/v1/games/some-slug/")
        assert response.status_code == 403

    @patch("qm.api.games.game_service")
    def test_returns_game_with_relationships(self, mock_service, api_client, auth_headers_user):
        """Returns full game detail with relationships."""
        game = MagicMock()
        game.to_dict.return_value = {
            "id": 1,
            "name": "Test Game",
            "slug": "test-game",
            "gm": {"id": "123", "name": "GM"},
            "players": [],
            "sessions": [],
        }
        mock_service.get_by_slug.return_value = game
        mock_service.discord_sync.return_value = "done"

        response = api_client.get("/api/v1/games/test-game/", headers=auth_headers_user)
        assert response.status_code == 200

        data = response.get_json()
        assert data["name"] == "Test Game"
        assert "gm" in data
        assert data["discord_sync"] == "done"
        game.to_dict.assert_called_once_with(include_relationships=True)

    @patch("qm.api.games.game_service")
    def test_not_found(self, mock_service, api_client, auth_headers_user):
        """Returns 404 for non-existent game."""
        mock_service.get_by_slug.side_effect = NotFoundError(
            "Game not found", resource_type="Game", resource_id="bad-slug"
        )
        response = api_client.get("/api/v1/games/bad-slug/", headers=auth_headers_user)
        assert response.status_code == 404


class TestListGameSessions:
    """Tests for GET /api/v1/games/<slug>/sessions/."""

    @patch("qm.api.games.game_service")
    def test_returns_sessions(self, mock_service, api_client, auth_headers_user):
        """Returns list of sessions for a game."""
        session = MagicMock()
        session.to_dict.return_value = {
            "id": 1,
            "start": "2026-03-01T18:00:00",
            "end": "2026-03-01T22:00:00",
        }
        game = MagicMock()
        game.sessions = [session]
        mock_service.get_by_slug.return_value = game

        response = api_client.get("/api/v1/games/test-game/sessions/", headers=auth_headers_user)
        assert response.status_code == 200
        data = response.get_json()
        assert len(data) == 1
        assert data[0]["id"] == 1

    @patch("qm.api.games.game_service")
    def test_not_found(self, mock_service, api_client, auth_headers_user):
        """Returns 404 for non-existent game."""
        mock_service.get_by_slug.side_effect = NotFoundError(
            "Game not found", resource_type="Game", resource_id="bad-slug"
        )
        response = api_client.get("/api/v1/games/bad-slug/sessions/", headers=auth_headers_user)
        assert response.status_code == 404


class TestCreateGame:
    """Tests for POST /api/v1/games/."""

    def test_requires_auth(self, api_client):
        """Endpoint requires authentication."""
        response = api_client.post("/api/v1/games/", json=VALID_GAME_PAYLOAD)
        assert response.status_code == 403

    @patch("qm.api.games.load_current_user")
    @patch("qm.api.games.game_service")
    def test_requires_gm_or_admin(
        self, mock_service, mock_load_user, api_client, auth_headers_user
    ):
        """A plain player cannot create a game."""
        mock_load_user.return_value = _mock_user(is_gm=False, is_admin=False)

        response = api_client.post(
            "/api/v1/games/", json=VALID_GAME_PAYLOAD, headers=auth_headers_user
        )
        assert response.status_code == 403
        mock_service.create.assert_not_called()

    @patch("qm.api.games.load_current_user")
    @patch("qm.api.games.game_service")
    def test_creates_game_as_draft(
        self, mock_service, mock_load_user, api_client, auth_headers_gm
    ):
        """A GM creates a game; the service is called with their id."""
        mock_load_user.return_value = _mock_user(user_id="gm-123", is_gm=True)
        created = MagicMock()
        created.to_dict.return_value = {"id": 1, "slug": "test-game", "name": "Test Game"}
        mock_service.create.return_value = created
        mock_service.discord_sync.return_value = "done"

        response = api_client.post(
            "/api/v1/games/", json=VALID_GAME_PAYLOAD, headers=auth_headers_gm
        )
        assert response.status_code == 201
        assert response.get_json()["slug"] == "test-game"

        service_data, gm_id = mock_service.create.call_args[0]
        assert gm_id == "gm-123"
        assert service_data["name"] == "Test Game"
        assert service_data["type"] == "oneshot"
        assert service_data["system"] == 1
        created.to_dict.assert_called_once_with(include_relationships=True)

    @patch("qm.api.games.load_current_user")
    @patch("qm.api.games.game_service")
    def test_blocked_gm_returns_403(
        self, mock_service, mock_load_user, api_client, auth_headers_gm
    ):
        """A GM blocked from posting gets a 403 from the service."""
        mock_load_user.return_value = _mock_user(user_id="gm-123", is_gm=True)
        mock_service.create.side_effect = GamePostingBlockedError("blocked", user_id="gm-123")

        response = api_client.post(
            "/api/v1/games/", json=VALID_GAME_PAYLOAD, headers=auth_headers_gm
        )
        assert response.status_code == 403
        assert response.get_json()["code"] == "GAME_POSTING_BLOCKED"

    @patch("qm.api.games.load_current_user")
    @patch("qm.api.games.game_service")
    def test_special_event_type_mapping(
        self, mock_service, mock_load_user, api_client, auth_headers_gm
    ):
        """special_event_id is encoded into the service 'type' field."""
        mock_load_user.return_value = _mock_user(is_gm=True)
        mock_service.create.return_value = MagicMock(to_dict=MagicMock(return_value={"id": 1}))
        mock_service.discord_sync.return_value = "done"

        payload = {**VALID_GAME_PAYLOAD, "special_event_id": 7}
        response = api_client.post("/api/v1/games/", json=payload, headers=auth_headers_gm)
        assert response.status_code == 201

        service_data = mock_service.create.call_args[0][0]
        assert service_data["type"] == "specialevent-7"

    @patch("qm.api.games.load_current_user")
    @patch("qm.api.games.game_service")
    def test_classification_and_ambience_mapping(
        self, mock_service, mock_load_user, api_client, auth_headers_gm
    ):
        """Nested classification/ambience map to form-shaped keys."""
        mock_load_user.return_value = _mock_user(is_gm=True)
        mock_service.create.return_value = MagicMock(to_dict=MagicMock(return_value={"id": 1}))
        mock_service.discord_sync.return_value = "done"

        payload = {
            **VALID_GAME_PAYLOAD,
            "classification": {"action": 2, "horror": 1},
            "ambience": ["chill", "epic"],
            "party_selection": True,
        }
        response = api_client.post("/api/v1/games/", json=payload, headers=auth_headers_gm)
        assert response.status_code == 201

        service_data = mock_service.create.call_args[0][0]
        assert service_data["class-action"] == 2
        assert service_data["class-horror"] == 1
        assert service_data["chill"] is True
        assert service_data["epic"] is True
        assert service_data["party_selection"] is True

    @patch("qm.api.games.load_current_user")
    @patch("qm.api.games.game_service")
    def test_open_to_viewers_mapping(
        self, mock_service, mock_load_user, api_client, auth_headers_gm
    ):
        """open_to_viewers only appears in the service payload when truthy."""
        mock_load_user.return_value = _mock_user(is_gm=True)
        mock_service.create.return_value = MagicMock(to_dict=MagicMock(return_value={"id": 1}))
        mock_service.discord_sync.return_value = "done"

        payload = {**VALID_GAME_PAYLOAD, "open_to_viewers": True}
        response = api_client.post("/api/v1/games/", json=payload, headers=auth_headers_gm)
        assert response.status_code == 201

        service_data = mock_service.create.call_args[0][0]
        assert service_data["open_to_viewers"] is True

    @patch("qm.api.games.load_current_user")
    @patch("qm.api.games.game_service")
    def test_open_to_viewers_omitted_when_falsy(
        self, mock_service, mock_load_user, api_client, auth_headers_gm
    ):
        mock_load_user.return_value = _mock_user(is_gm=True)
        mock_service.create.return_value = MagicMock(to_dict=MagicMock(return_value={"id": 1}))
        mock_service.discord_sync.return_value = "done"

        response = api_client.post(
            "/api/v1/games/", json=VALID_GAME_PAYLOAD, headers=auth_headers_gm
        )
        assert response.status_code == 201

        service_data = mock_service.create.call_args[0][0]
        assert "open_to_viewers" not in service_data

    @patch("qm.api.games.load_current_user")
    @patch("qm.api.games.game_service")
    def test_missing_required_field(
        self, mock_service, mock_load_user, api_client, auth_headers_gm
    ):
        """A missing required field yields a 400 validation error."""
        mock_load_user.return_value = _mock_user(is_gm=True)

        payload = {k: v for k, v in VALID_GAME_PAYLOAD.items() if k != "name"}
        response = api_client.post("/api/v1/games/", json=payload, headers=auth_headers_gm)
        assert response.status_code == 400
        mock_service.create.assert_not_called()

    @patch("qm.api.games.load_current_user")
    @patch("qm.api.games.game_service")
    def test_invalid_enum_value(self, mock_service, mock_load_user, api_client, auth_headers_gm):
        """An out-of-range enum value yields a 400 validation error."""
        mock_load_user.return_value = _mock_user(is_gm=True)

        payload = {**VALID_GAME_PAYLOAD, "restriction": "21+"}
        response = api_client.post("/api/v1/games/", json=payload, headers=auth_headers_gm)
        assert response.status_code == 400
        mock_service.create.assert_not_called()


class TestUpdateGame:
    """Tests for PATCH /api/v1/games/<slug>/."""

    def test_requires_auth(self, api_client):
        """Endpoint requires authentication."""
        response = api_client.patch("/api/v1/games/test-game/", json={"name": "X"})
        assert response.status_code == 403

    @patch("qm.api.games.load_current_user")
    @patch("qm.api.games.game_service")
    def test_owner_can_update(self, mock_service, mock_load_user, api_client, auth_headers_gm):
        """The game's GM can update it; omitted fields are merged from current."""
        mock_load_user.return_value = _mock_user(user_id="gm-123", is_gm=True)
        game = MagicMock()
        game.gm_id = "gm-123"
        game.to_dict.return_value = dict(FULL_GAME_DICT)
        mock_service.get_by_slug.return_value = game
        updated = MagicMock()
        updated.to_dict.return_value = {"id": 1, "name": "New Name"}
        mock_service.update.return_value = updated
        mock_service.discord_sync.return_value = "done"

        response = api_client.patch(
            "/api/v1/games/existing-game/", json={"name": "New Name"}, headers=auth_headers_gm
        )
        assert response.status_code == 200
        assert response.get_json()["name"] == "New Name"

        slug, service_data = mock_service.update.call_args[0]
        assert slug == "existing-game"
        assert service_data["name"] == "New Name"
        # merged from existing
        assert service_data["description"] == "desc"

    @patch("qm.api.games.load_current_user")
    @patch("qm.api.games.game_service")
    def test_non_owner_forbidden(
        self, mock_service, mock_load_user, api_client, auth_headers_user
    ):
        """A non-owner, non-admin cannot update the game."""
        mock_load_user.return_value = _mock_user(user_id="someone-else", is_gm=True)
        game = MagicMock()
        game.gm_id = "gm-123"
        mock_service.get_by_slug.return_value = game

        response = api_client.patch(
            "/api/v1/games/existing-game/", json={"name": "X"}, headers=auth_headers_user
        )
        assert response.status_code == 403
        mock_service.update.assert_not_called()

    @patch("qm.api.games.load_current_user")
    @patch("qm.api.games.game_service")
    def test_admin_can_update_any(
        self, mock_service, mock_load_user, api_client, auth_headers_admin
    ):
        """An admin can update a game they do not own."""
        mock_load_user.return_value = _mock_user(user_id="admin-1", is_gm=False, is_admin=True)
        game = MagicMock()
        game.gm_id = "gm-123"
        game.to_dict.return_value = dict(FULL_GAME_DICT)
        mock_service.get_by_slug.return_value = game
        mock_service.update.return_value = MagicMock(to_dict=MagicMock(return_value={"id": 1}))
        mock_service.discord_sync.return_value = "done"

        response = api_client.patch(
            "/api/v1/games/existing-game/", json={"party_size": 6}, headers=auth_headers_admin
        )
        assert response.status_code == 200
        assert mock_service.update.call_args[0][1]["party_size"] == 6

    @patch("qm.api.games.load_current_user")
    @patch("qm.api.games.game_service")
    def test_not_found(self, mock_service, mock_load_user, api_client, auth_headers_gm):
        """Returns 404 when the game does not exist."""
        mock_load_user.return_value = _mock_user(is_gm=True)
        mock_service.get_by_slug.side_effect = NotFoundError(
            "Game not found", resource_type="Game", resource_id="bad-slug"
        )

        response = api_client.patch(
            "/api/v1/games/bad-slug/", json={"name": "X"}, headers=auth_headers_gm
        )
        assert response.status_code == 404


class TestDeleteGame:
    """Tests for DELETE /api/v1/games/<slug>/."""

    def test_requires_auth(self, api_client):
        """Endpoint requires authentication."""
        response = api_client.delete("/api/v1/games/test-game/")
        assert response.status_code == 403

    @patch("qm.api.games.load_current_user")
    @patch("qm.api.games.game_service")
    def test_owner_can_delete(self, mock_service, mock_load_user, api_client, auth_headers_gm):
        """The game's GM can delete it; 204 with no body."""
        mock_load_user.return_value = _mock_user(user_id="gm-123", is_gm=True)
        game = MagicMock()
        game.gm_id = "gm-123"
        mock_service.get_by_slug.return_value = game

        response = api_client.delete("/api/v1/games/existing-game/", headers=auth_headers_gm)
        assert response.status_code == 204
        assert response.data == b""
        mock_service.delete.assert_called_once_with("existing-game")

    @patch("qm.api.games.load_current_user")
    @patch("qm.api.games.game_service")
    def test_non_owner_forbidden(
        self, mock_service, mock_load_user, api_client, auth_headers_user
    ):
        """A non-owner, non-admin cannot delete the game."""
        mock_load_user.return_value = _mock_user(user_id="someone-else", is_gm=True)
        game = MagicMock()
        game.gm_id = "gm-123"
        mock_service.get_by_slug.return_value = game

        response = api_client.delete("/api/v1/games/existing-game/", headers=auth_headers_user)
        assert response.status_code == 403
        mock_service.delete.assert_not_called()

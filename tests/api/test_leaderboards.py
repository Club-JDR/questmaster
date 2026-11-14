"""Tests for the leaderboard API endpoints."""

from unittest.mock import patch

from core.services.special_event import SpecialEventService
from core.services.trophy import TrophyService
from tests.factories import GameFactory, SpecialEventFactory

CATEGORIES = ("oneshot_players", "campaign_players", "oneshot_gms", "campaign_gms")


class TestGetLeaderboards:
    """Tests for GET /api/v1/leaderboards/."""

    @patch("qm.api.leaderboards.trophy_service")
    def test_is_public(self, mock_service, api_client):
        """Anonymous callers are served, as on the former Jinja page."""
        mock_service.get_badge_leaderboards.return_value = {key: [] for key in CATEGORIES}
        response = api_client.get("/api/v1/leaderboards/")
        assert response.status_code == 200

    def test_rejects_an_invalid_token(self, api_client):
        """Optional, not ignored: a bad Bearer token is still refused."""
        response = api_client.get(
            "/api/v1/leaderboards/", headers={"Authorization": "Bearer not-a-jwt"}
        )
        assert response.status_code == 403

    @patch("qm.api.leaderboards.trophy_service")
    def test_returns_service_payload(self, mock_service, api_client, auth_headers_user):
        """Returns the four categories as the service serialises them."""
        entry = {"user": {"id": "123456789012345678", "name": "Top Player"}, "count": 42}
        mock_service.get_badge_leaderboards.return_value = {key: [entry] for key in CATEGORIES}

        response = api_client.get("/api/v1/leaderboards/", headers=auth_headers_user)

        assert response.status_code == 200
        data = response.get_json()
        for category in CATEGORIES:
            assert data[category] == [entry]

    def test_reads_real_leaderboards(
        self, api_client, auth_headers_user, db_session, mock_discord_lookups
    ):
        """End to end through the service and the seeded badges (empty or not)."""
        TrophyService.clear_leaderboard_cache()

        response = api_client.get("/api/v1/leaderboards/", headers=auth_headers_user)

        assert response.status_code == 200
        data = response.get_json()
        assert set(data) == set(CATEGORIES)
        for entries in data.values():
            assert all(set(entry) == {"user", "count"} for entry in entries)


class TestGetEventLeaderboard:
    """Tests for GET /api/v1/special-events/<id>/leaderboard/."""

    def test_unknown_event_is_404(self, api_client, auth_headers_user, db_session):
        """An unknown event id is a JSON 404."""
        response = api_client.get(
            "/api/v1/special-events/999999/leaderboard/", headers=auth_headers_user
        )
        assert response.status_code == 404

    def test_returns_players_and_gms(
        self,
        api_client,
        db_session,
        mock_discord_lookups,
        admin_user,
        regular_user,
        default_system,
    ):
        """Players and GMs of the event's awarded games, with their game counts."""
        event = SpecialEventFactory(db_session, name="Halloween API Event")
        game = GameFactory(
            db_session,
            gm_id=admin_user.id,
            system_id=default_system.id,
            special_event_id=event.id,
            status="archived",
            trophies_awarded=True,
        )
        game.players.append(regular_user)
        db_session.flush()
        # Ids restart at each run (setup-test-db): drop a stale cached leaderboard.
        SpecialEventService().clear_leaderboard_cache()

        # Anonymous: the leaderboard page is public.
        response = api_client.get(f"/api/v1/special-events/{event.id}/leaderboard/")

        assert response.status_code == 200
        data = response.get_json()
        # Public fields only: no username, roles or permissions.
        assert set(data["players"][0]["user"]) == {"id", "name", "avatar"}
        assert data["event"]["name"] == "Halloween API Event"
        assert [(e["user"]["id"], e["count"]) for e in data["players"]] == [(regular_user.id, 1)]
        assert [(e["user"]["id"], e["count"]) for e in data["gms"]] == [(admin_user.id, 1)]

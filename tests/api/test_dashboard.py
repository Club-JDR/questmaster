"""Tests for the dashboard endpoints (``/dashboard/open-games/``, ``/users/me/dashboard/``)."""

from datetime import datetime
from uuid import uuid4

import pytest

from core.services.setting import SettingsService
from core.services.stats import StatsService
from tests.constants import TEST_REGULAR_USER_ID
from tests.factories import GameFactory, GameSessionFactory


@pytest.fixture
def fresh_stats():
    """The regular user's dashboard figures are memoised: start and end uncached."""
    StatsService().invalidate(TEST_REGULAR_USER_ID)
    yield
    StatsService().invalidate(TEST_REGULAR_USER_ID)


class TestOpenGames:
    """GET /api/v1/dashboard/open-games/."""

    def test_is_public_and_lists_open_games_only(
        self, api_client, db_session, admin_user, default_system
    ):
        tag = f"Dash {uuid4().hex[:8]}"
        GameFactory(
            db_session,
            name=f"{tag} open",
            status="open",
            gm_id=admin_user.id,
            system_id=default_system.id,
        )
        GameFactory(
            db_session,
            name=f"{tag} closed",
            status="closed",
            gm_id=admin_user.id,
            system_id=default_system.id,
        )
        db_session.flush()

        response = api_client.get("/api/v1/dashboard/open-games/")

        assert response.status_code == 200
        data = response.get_json()
        assert all(card["status"] == "open" for card in data["items"])
        names = {card["name"] for card in data["items"]}
        assert f"{tag} closed" not in names
        card = data["items"][0]
        assert {"gm", "system", "player_count", "display_date"} <= set(card)
        assert set(card["gm"]) == {"id", "name", "avatar"}  # public user only

    def test_caps_at_the_setting_and_counts_the_rest(
        self, api_client, db_session, admin_user, default_system
    ):
        for index in range(3):
            GameFactory(
                db_session,
                name=f"Cap {uuid4().hex[:8]} {index}",
                status="open",
                gm_id=admin_user.id,
                system_id=default_system.id,
            )
        db_session.flush()
        SettingsService().set_dashboard_open_limit("2")

        data = api_client.get("/api/v1/dashboard/open-games/").get_json()

        assert len(data["items"]) == 2
        assert data["hidden"] >= 1

    def test_invalid_token_is_refused(self, api_client):
        response = api_client.get(
            "/api/v1/dashboard/open-games/", headers={"Authorization": "Bearer nope"}
        )
        assert response.status_code == 403


class TestMyDashboard:
    """GET /api/v1/users/me/dashboard/."""

    def test_requires_a_token(self, api_client):
        assert api_client.get("/api/v1/users/me/dashboard/").status_code == 403

    def test_agenda_and_stats(
        self,
        api_client,
        auth_headers_user,
        db_session,
        mock_discord_lookups,
        regular_user,
        admin_user,
        default_system,
        fresh_stats,
    ):
        game = GameFactory(
            db_session,
            name=f"Agenda {uuid4().hex[:8]}",
            status="open",
            gm_id=admin_user.id,
            system_id=default_system.id,
        )
        game.players.append(regular_user)
        GameSessionFactory(
            db_session,
            game_id=game.id,
            start=datetime(2030, 1, 4, 20, 0),
            end=datetime(2030, 1, 4, 23, 0),
        )
        db_session.flush()

        response = api_client.get("/api/v1/users/me/dashboard/", headers=auth_headers_user)

        assert response.status_code == 200
        data = response.get_json()
        row = next(r for r in data["agenda"]["upcoming"] if r["slug"] == game.slug)
        assert row["role"] == "Joueur·euse"
        assert row["day"] == "04"
        assert row["time"] == "20h00"
        stats = data["stats"]
        assert stats["period"]["key"] == "all"
        assert stats["games_count"] >= 1
        assert {"gm_count", "player_count", "gms", "players"} <= set(stats["network"])

    def test_period(self, api_client, auth_headers_user, mock_discord_lookups, fresh_stats):
        response = api_client.get(
            "/api/v1/users/me/dashboard/?period=year", headers=auth_headers_user
        )

        assert response.status_code == 200
        assert response.get_json()["stats"]["period"]["key"] == "year"

    def test_unknown_period_is_a_400(self, api_client, auth_headers_user, mock_discord_lookups):
        response = api_client.get(
            "/api/v1/users/me/dashboard/?period=week", headers=auth_headers_user
        )

        assert response.status_code == 400
        assert response.get_json()["code"] == "VALIDATION_ERROR"

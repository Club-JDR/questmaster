"""Tests for the stats and calendar API endpoints."""

from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest


def _club_stats(**breakdown):
    """A minimal StatsService.get_club_stats() result."""
    return {
        "period": {
            "key": "all",
            "description": "depuis le début",
            "bucket": "year",
            "start": None,
            "end": None,
        },
        "catalogue": {"games": 3},
        "play": {"hours": 6, "sessions": 2},
        "type": {"sessions": 50, "parties": 50},
        "role": {"sessions": 20, "parties": 25},
        "top_systems": {"all": [], "oneshot": [], "campaign": []},
        "top_vtts": {"all": [], "oneshot": [], "campaign": []},
        "rythme": {"labels": [], "sessions": [], "parties": [], "by_type": {}},
        "restriction": {"rows": [], "total": 0},
        "ages": [],
        "genders": [],
        "experiences": [],
        "breakdown": {
            "counts": {"oneshot": 5, "campaign": 3, "total": 8},
            "oneshot_games": None,
            "campaign_games": None,
            "gm_leaderboard": [{"name": "Alice", "count": 3}, {"name": "Bob", "count": 2}],
            **breakdown,
        },
    }


class TestGetStats:
    """Tests for GET /api/v1/stats/."""

    @patch("qm.api.stats.stats_service")
    def test_is_public(self, mock_service, api_client):
        """Anonymous callers get the stats, as on the public /stats/ page."""
        mock_service.get_club_stats.return_value = _club_stats()
        response = api_client.get("/api/v1/stats/")
        assert response.status_code == 200

    @patch("qm.api.stats.stats_service")
    def test_defaults_to_all_time(self, mock_service, api_client, auth_headers_user):
        mock_service.get_club_stats.return_value = _club_stats()

        response = api_client.get("/api/v1/stats/", headers=auth_headers_user)

        assert response.status_code == 200
        data = response.get_json()
        assert data["counts"] == {"oneshot": 5, "campaign": 3, "total": 8}
        assert data["period"]["key"] == "all"
        assert data["gm_leaderboard"][0] == {"name": "Alice", "count": 3}
        assert data["oneshot_games"] is None
        assert data["overview"]["play"] == {"hours": 6, "sessions": 2}
        assert "breakdown" not in data["overview"]
        mock_service.get_club_stats.assert_called_once_with(None, year=None, month=None)

    @patch("qm.api.stats.stats_service")
    def test_period_parameter(self, mock_service, api_client, auth_headers_user):
        mock_service.get_club_stats.return_value = _club_stats()

        api_client.get("/api/v1/stats/?period=year", headers=auth_headers_user)

        mock_service.get_club_stats.assert_called_once_with("year", year=None, month=None)

    @patch("qm.api.stats.stats_service")
    def test_legacy_year_and_month_select_that_month(
        self, mock_service, api_client, auth_headers_user
    ):
        mock_service.get_club_stats.return_value = _club_stats(oneshot_games={})

        response = api_client.get("/api/v1/stats/?year=2025&month=6", headers=auth_headers_user)

        assert response.status_code == 200
        assert response.get_json()["oneshot_games"] == {}
        mock_service.get_club_stats.assert_called_once_with("month", year=2025, month=6)

    def test_unknown_period_is_a_400(self, api_client, auth_headers_user, db_session):
        response = api_client.get("/api/v1/stats/?period=week", headers=auth_headers_user)

        assert response.status_code == 400
        assert response.get_json()["code"] == "VALIDATION_ERROR"

    def test_incomplete_legacy_month_is_a_400(self, api_client, auth_headers_user, db_session):
        response = api_client.get("/api/v1/stats/?year=2025", headers=auth_headers_user)

        assert response.status_code == 400

    def test_real_month_breakdown(self, api_client, auth_headers_user, db_session):
        """End to end over the service: a month returns its per-system game lists."""
        response = api_client.get(
            "/api/v1/stats/?period=month&year=2029&month=4", headers=auth_headers_user
        )

        assert response.status_code == 200
        data = response.get_json()
        assert data["period"]["start"].startswith("2029-04-01")
        assert isinstance(data["oneshot_games"], dict)


class TestGetCalendarEvents:
    """Tests for GET /api/v1/calendar/events/."""

    @patch("qm.api.stats.session_service")
    def test_accessible_without_auth(self, mock_service, api_client):
        """Endpoint is publicly accessible without authentication."""
        mock_service.find_in_range.return_value = []
        response = api_client.get("/api/v1/calendar/events/?start=2026-01-01&end=2026-02-01")
        assert response.status_code == 200

    @patch("qm.api.stats.session_service")
    def test_returns_events(self, mock_service, api_client, auth_headers_user):
        """Returns calendar events for the given range."""
        game = MagicMock()
        game.name = "Test Game"
        game.type = "oneshot"
        game.slug = "test-game"

        session = MagicMock()
        session.id = 1
        session.start = datetime(2026, 1, 15, 18, 0)
        session.end = datetime(2026, 1, 15, 22, 0)
        session.game = game

        mock_service.find_in_range.return_value = [session]

        response = api_client.get(
            "/api/v1/calendar/events/?start=2026-01-01&end=2026-02-01",
            headers=auth_headers_user,
        )
        assert response.status_code == 200

        data = response.get_json()
        assert len(data) == 1
        assert data[0]["title"] == "Test Game"
        assert data[0]["game_slug"] == "test-game"
        assert data[0]["type"] == "oneshot"
        assert data[0]["color"] == "#4db06e"

    def test_missing_params_returns_400(self, api_client, auth_headers_user):
        """Missing start/end returns 400."""
        response = api_client.get("/api/v1/calendar/events/", headers=auth_headers_user)
        assert response.status_code == 400

    def test_missing_end_returns_400(self, api_client, auth_headers_user):
        """Missing end parameter returns 400."""
        response = api_client.get(
            "/api/v1/calendar/events/?start=2026-01-01", headers=auth_headers_user
        )
        assert response.status_code == 400

    @pytest.mark.parametrize(
        ("start", "end", "code"),
        [
            ("2026-01-01", "2026-03-05", "RANGE_TOO_WIDE"),
            ("2000-01-01", "9999-12-31", "RANGE_TOO_WIDE"),
            ("2026-02-01", "2026-01-01", "VALIDATION_ERROR"),
        ],
    )
    def test_range_is_bounded(self, api_client, start, end, code):
        """An anonymous request cannot ask for the whole history at once."""
        response = api_client.get(f"/api/v1/calendar/events/?start={start}&end={end}")
        assert (response.status_code, response.get_json()["code"]) == (400, code)

    def test_a_month_grid_s_range_is_answered(self, api_client, db_session):
        """Six weeks, the widest range the month grid asks for."""
        response = api_client.get("/api/v1/calendar/events/?start=2026-01-26&end=2026-03-09")
        assert response.status_code == 200

    def test_invalid_date_returns_400(self, api_client, auth_headers_user):
        """Invalid date format returns 400."""
        response = api_client.get(
            "/api/v1/calendar/events/?start=not-a-date&end=also-not",
            headers=auth_headers_user,
        )
        assert response.status_code == 400

    @patch("qm.api.stats.session_service")
    def test_midnight_crossing_capped(self, mock_service, api_client, auth_headers_user):
        """Sessions crossing midnight have end capped to same day."""
        game = MagicMock()
        game.name = "Late Game"
        game.type = "campaign"
        game.slug = "late-game"

        session = MagicMock()
        session.id = 2
        session.start = datetime(2026, 1, 15, 22, 0)
        session.end = datetime(2026, 1, 16, 2, 0)  # crosses midnight
        session.game = game

        mock_service.find_in_range.return_value = [session]

        response = api_client.get(
            "/api/v1/calendar/events/?start=2026-01-01&end=2026-02-01",
            headers=auth_headers_user,
        )
        data = response.get_json()
        assert data[0]["end"] == "2026-01-15T23:59:59"


class TestGetClubNetwork:
    """Tests for GET /api/v1/stats/network/."""

    def test_members_only(self, api_client):
        assert api_client.get("/api/v1/stats/network/").status_code == 403

    @patch("qm.api.stats.stats_service")
    def test_returns_the_graph(self, mock_service, api_client, auth_headers_user):
        graph = {
            "members": [
                {"id": "234567890123456789", "name": "Ann", "games": 3},
                {"id": "345678901234567890", "name": "Bob", "games": 1},
            ],
            "links": [[0, 1, 1, 0, 0, 1]],
        }
        mock_service.get_club_network.return_value = graph

        response = api_client.get("/api/v1/stats/network/", headers=auth_headers_user)

        assert response.status_code == 200
        assert response.get_json() == graph

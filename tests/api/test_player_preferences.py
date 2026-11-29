"""The player preferences: /users/me/player-preferences/ and GET /games/?fit=."""

from datetime import datetime

from config.constants import PLAYER_PREFERENCE_IDS_MAX
from core.utils.timezone import APP_TIMEZONE
from tests.factories import GameFactory, GameSessionFactory, SystemFactory


class TestPlayerPreferencesEndpoints:
    BASE = "/api/v1/users/me/player-preferences/"

    def test_requires_auth(self, api_client):
        assert api_client.get(self.BASE).status_code == 403

    def test_any_member_saves_and_reads(self, api_client, db_session, auth_headers_user):
        system = SystemFactory(db_session)
        body = {
            "system_ids": [system.id],
            "ambiences": ["chill"],
            "availability": [{"weekday": 3, "start": "20:00", "end": "23:30"}],
        }

        response = api_client.put(self.BASE, json=body, headers=auth_headers_user)

        assert response.status_code == 200
        assert response.get_json() == {**body, "vtt_ids": []}
        assert (
            api_client.get(self.BASE, headers=auth_headers_user).get_json() == response.get_json()
        )

    def test_refuses_bad_values(self, api_client, auth_headers_user):
        for body in (
            {"ambiences": ["gloomy"]},
            {"availability": [{"weekday": 9, "start": "20:00", "end": "23:30"}]},
            {"system_ids": ["three"]},
            {"system_ids": list(range(1, PLAYER_PREFERENCE_IDS_MAX + 2))},
            {"vtt_ids": list(range(1, PLAYER_PREFERENCE_IDS_MAX + 2))},
        ):
            response = api_client.put(self.BASE, json=body, headers=auth_headers_user)
            assert response.status_code == 400, body


class TestFitFilter:
    def test_needs_a_token_and_known_criteria(self, api_client, auth_headers_user):
        assert api_client.get("/api/v1/games/?fit=systems").status_code == 400
        response = api_client.get("/api/v1/games/?fit=moods", headers=auth_headers_user)
        assert response.status_code == 400

    def test_lists_the_games_that_fit(
        self, api_client, db_session, gm_user, auth_headers_user, mock_discord_lookups
    ):
        liked, other = SystemFactory(db_session), SystemFactory(db_session)
        start = datetime(2030, 1, 5, 20, 0, tzinfo=APP_TIMEZONE)  # Saturday evening
        fits = GameFactory(db_session, status="open", gm_id=gm_user.id, system_id=liked.id)
        not_liked = GameFactory(db_session, status="open", gm_id=gm_user.id, system_id=other.id)
        for game in (fits, not_liked):
            GameSessionFactory(
                db_session, game_id=game.id, start=start, end=start.replace(hour=23)
            )
        api_client.put(
            "/api/v1/users/me/player-preferences/",
            json={
                "system_ids": [liked.id],
                "availability": [{"weekday": 6, "start": "19:00", "end": "23:30"}],
            },
            headers=auth_headers_user,
        )

        response = api_client.get(
            "/api/v1/games/?fit=systems&fit=availability&per_page=100", headers=auth_headers_user
        )

        assert response.status_code == 200
        slugs = {game["slug"] for game in response.get_json()["items"]}
        assert fits.slug in slugs
        assert not_liked.slug not in slugs

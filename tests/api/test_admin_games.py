"""Tests for the games administration endpoints (``/admin/games/``, admin only)."""

from datetime import datetime, timedelta, timezone

import pytest

from core.services.game import GameService
from core.services.permission import PermissionService
from tests.constants import TEST_REGULAR_USER_ID
from tests.factories import GameFactory, GameSessionFactory, UserFactory


@pytest.fixture
def game(db_session, gm_user, default_system):
    return GameFactory(db_session, gm_id=gm_user.id, system_id=default_system.id, status="draft")


class TestDormantGames:
    """``idle_*`` (no session, not paused) and ``paused_*``, in days."""

    @pytest.fixture
    def make(self, db_session, gm_user, default_system):
        now = datetime.now(timezone.utc)

        def _make(age, sessions=(), **overrides):
            fields = {"status": "closed", "type": "campaign", **overrides}
            game = GameFactory(
                db_session,
                gm_id=gm_user.id,
                system_id=default_system.id,
                date=now - timedelta(days=age),
                **fields,
            )
            for days in sessions:
                end = now - timedelta(days=days)
                GameSessionFactory(
                    db_session, game_id=game.id, start=end - timedelta(hours=3), end=end
                )
            db_session.expire(game)
            return game

        return _make

    @staticmethod
    def _found(admin_api, query, games):
        client, headers = admin_api
        response = client.get(f"/api/v1/admin/games/?per_page=100&{query}", headers=headers)
        assert response.status_code == 200
        listed = {row["id"] for row in response.get_json()["items"]}
        return [name for name, game in games.items() if game.id in listed]

    def test_idle_counts_from_the_last_session(self, admin_api, make):
        games = {
            "idle": make(200, [150, 90]),
            "open": make(90, status="open"),
            "recent": make(200, [90, 10]),
            "planned": make(200, [90, -5]),
            "not_begun": make(-5),
            "archived": make(200, [90], status="archived"),
            "draft": make(200, status="draft"),
            "paused": make(200, [90], paused_at=datetime.now(timezone.utc)),
        }
        assert self._found(admin_api, "idle_min=61", games) == ["idle", "open"]
        assert self._found(admin_api, "idle_min=61&idle_max=89", games) == []
        assert self._found(admin_api, "idle_min=90&idle_max=90", games) == ["idle", "open"]

    def test_paused_counts_from_the_start_of_the_pause(self, admin_api, make):
        now = datetime.now(timezone.utc)
        games = {
            "long": make(300, paused_at=now - timedelta(days=100)),
            "short": make(300, paused_at=now - timedelta(days=10)),
            "running": make(300),
        }
        assert self._found(admin_api, "paused_min=91", games) == ["long"]
        assert self._found(admin_api, "paused_max=30", games) == ["short"]

    def test_rows_carry_the_end_of_the_last_session(self, admin_api, make):
        client, headers = admin_api
        game, empty = make(50, [40, 20]), make(50)
        for each, expected in ((game, max(s.end for s in game.sessions)), (empty, None)):
            url = f"/api/v1/admin/games/?search={each.slug}"
            row = client.get(url, headers=headers).get_json()["items"][0]
            last = row["last_session_at"]
            assert (datetime.fromisoformat(last) if last else None) == expected

    def test_a_number_of_days_is_checked(self, admin_api):
        client, headers = admin_api
        response = client.get("/api/v1/admin/games/?idle_min=-3", headers=headers)
        assert response.status_code == 400


class TestBroadcast:
    URL = "/api/v1/admin/games/broadcast/"

    def test_queues_the_messages(self, admin_api, db_session, game):
        client, headers = admin_api
        game.status, game.channel = "open", "1160000000000000000"
        db_session.flush()
        body = {"game_ids": [game.id, 0], "message": "Toujours en cours ?"}

        response = client.post(self.URL, json=body, headers=headers)

        assert response.status_code == 200
        assert response.get_json() == {"queued": 1, "skipped": 1}

    @pytest.mark.parametrize(
        "body",
        [
            {"game_ids": [], "message": "x"},
            {"game_ids": list(range(201)), "message": "x"},
            {"game_ids": [1], "message": "  "},
            {"message": "x"},
        ],
    )
    def test_refuses_an_invalid_body(self, admin_api, body):
        client, headers = admin_api
        assert client.post(self.URL, json=body, headers=headers).status_code == 400

    def test_is_for_admins(self, api_client, player_headers):
        body = {"game_ids": [1], "message": "x"}
        assert api_client.post(self.URL, json=body, headers=player_headers).status_code == 403


class TestAdminGames:
    def test_list_includes_drafts(self, admin_api, game):
        client, headers = admin_api
        response = client.get(f"/api/v1/admin/games/?search={game.slug}", headers=headers)
        assert response.status_code == 200
        assert [g["id"] for g in response.get_json()["items"]] == [game.id]

    def test_list_rows_carry_their_gm(self, admin_api, game):
        client, headers = admin_api
        body = client.get(f"/api/v1/admin/games/?search={game.slug}", headers=headers).get_json()
        assert body["items"][0]["gm"]["id"] == game.gm_id

    def test_get_with_viewers(self, admin_api, db_session, game):
        client, headers = admin_api
        viewer = UserFactory(db_session)
        game.open_to_viewers = True
        game.status = "open"
        db_session.flush()
        GameService().follow(game.slug, viewer.id)
        body = client.get(f"/api/v1/admin/games/{game.id}/", headers=headers).get_json()
        assert body["slug"] == game.slug
        assert body["viewers"] == [viewer.to_public_dict()]
        assert "discord_sync" in body

    def test_raw_update(self, admin_api, db_session, game):
        client, headers = admin_api
        response = client.patch(
            f"/api/v1/admin/games/{game.id}/",
            json={
                "slug": "nouveau-slug-admin",
                "status": "closed",
                "channel": "1160000000000000000",
                "date": "2026-12-01T20:00:00",
                "ambience": ["chill", "epic"],
            },
            headers=headers,
        )
        assert response.status_code == 200
        db_session.refresh(game)
        assert game.slug == "nouveau-slug-admin"
        assert game.status == "closed"
        assert game.channel == "1160000000000000000"
        assert game.date == datetime(2026, 12, 1, 19, 0, tzinfo=timezone.utc)
        assert game.ambience == ["chill", "epic"]

    @pytest.mark.parametrize(
        "payload",
        [
            {"status": "deleted"},
            {"slug": "Pas Un Slug"},
            {"ambience": ["grumpy"]},
            {"party_size": 0},
        ],
    )
    def test_raw_update_invalid(self, admin_api, game, payload):
        client, headers = admin_api
        response = client.patch(f"/api/v1/admin/games/{game.id}/", json=payload, headers=headers)
        assert response.status_code == 400

    def test_raw_update_unknown_gm(self, admin_api, game):
        client, headers = admin_api
        response = client.patch(
            f"/api/v1/admin/games/{game.id}/", json={"gm_id": "999999999"}, headers=headers
        )
        assert response.status_code == 400
        assert response.get_json()["details"]["field"] == "gm_id"

    def test_remove_viewer(self, admin_api, db_session, game):
        client, headers = admin_api
        viewer = UserFactory(db_session)
        game.open_to_viewers = True
        game.status = "open"
        db_session.flush()
        service = GameService()
        service.follow(game.slug, viewer.id)
        response = client.delete(
            f"/api/v1/admin/games/{game.id}/viewers/{viewer.id}/", headers=headers
        )
        assert response.status_code == 204
        assert service.list_viewers(game.id) == []

    def test_roster_of_an_archived_game(self, admin_api, db_session, game):
        client, headers = admin_api
        game.status = "archived"
        db_session.flush()
        player = UserFactory(db_session)
        url = f"/api/v1/admin/games/{game.id}/players/{player.id}/"

        added = client.put(url, headers=headers)
        assert added.status_code == 200
        assert player.id in {p["id"] for p in added.get_json()["players"]}
        assert added.get_json()["status"] == "archived"

        duplicate = client.put(url, headers=headers)
        assert duplicate.status_code == 409

        removed = client.delete(url, headers=headers)
        assert removed.status_code == 200
        assert player.id not in {p["id"] for p in removed.get_json()["players"]}

        missing = client.delete(url, headers=headers)
        assert missing.status_code == 400
        assert missing.get_json()["code"] == "NOT_REGISTERED"

    def test_public_roster_endpoint_still_refuses_archived(self, admin_api, db_session, game):
        """Only the admin override corrects an archived roster."""
        client, headers = admin_api
        game.status = "archived"
        db_session.flush()
        player = UserFactory(db_session)
        response = client.put(f"/api/v1/games/{game.slug}/players/{player.id}/", headers=headers)
        assert response.status_code == 400
        assert response.get_json()["code"] == "GAME_ARCHIVED"

    def test_unknown_game(self, admin_api):
        client, headers = admin_api
        assert client.get("/api/v1/admin/games/999999999/", headers=headers).status_code == 404

    def test_admins_only(self, api_client, player_headers, game):
        """No grant opens the games admin."""
        PermissionService().grant("users.view", "user", TEST_REGULAR_USER_ID)
        response = api_client.get("/api/v1/admin/games/", headers=player_headers)
        assert response.status_code == 403
        assert response.get_json()["code"] == "ADMIN_REQUIRED"

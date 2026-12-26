"""Tests for the Discord categories/outbox, users administration and audit endpoints."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

import pytest

from core.models import Channel, DiscordTask, User
from core.services.permission import PermissionService
from tests.constants import TEST_REGULAR_USER_ID
from tests.factories import (
    AppLogFactory,
    ChannelFactory,
    GameEventFactory,
    GameFactory,
    UserFactory,
)


def _task(db_session, status="failed", game_id=None):
    task = DiscordTask(
        task_type="delete_role", payload={"role_id": "1"}, game_id=game_id, status=status
    )
    db_session.add(task)
    db_session.flush()
    return task


class TestDirectory:
    """``/discord/directory/``: the scheduler's copy of the server's channels and roles."""

    @pytest.fixture(autouse=True)
    def empty(self, test_app):
        from core.extensions import cache
        from core.services.discord_directory import DIRECTORY_CACHE_KEY, REFRESH_FLAG_KEY

        def clear():
            with test_app.app_context():
                cache.delete(DIRECTORY_CACHE_KEY)
                cache.delete(REFRESH_FLAG_KEY)

        clear()
        yield
        clear()

    def test_reads_the_copy_and_asks_for_a_new_one_never_calling_discord(self, admin_api):
        client, headers = admin_api
        with patch("core.services.discord.DiscordService.list_guild_channels") as reading:
            copy = client.get("/api/v1/discord/directory/", headers=headers)
            asked = client.post("/api/v1/discord/directory/refresh/", headers=headers)
        reading.assert_not_called()
        assert copy.status_code == 200
        assert copy.get_json() == {
            "channels": [],
            "roles": [],
            "read_at": None,
            "refreshing": False,
        }
        assert asked.status_code == 202
        assert asked.get_json()["refreshing"] is True

    def test_requires_permission(self, api_client, player_headers):
        response = api_client.get("/api/v1/discord/directory/", headers=player_headers)
        assert response.status_code == 403
        refused = api_client.post("/api/v1/discord/directory/refresh/", headers=player_headers)
        assert refused.status_code == 403


class TestCategories:
    """``/discord/categories/`` and ``/discord/category-settings/`` (``channel.manage``)."""

    def test_list_and_correct(self, admin_api, db_session):
        client, headers = admin_api
        channel = ChannelFactory(db_session, type="oneshot", size=3)
        listed = client.get("/api/v1/discord/categories/", headers=headers).get_json()
        assert {"id": channel.id, "type": "oneshot", "size": 3} in listed

        updated = client.patch(
            f"/api/v1/discord/categories/{channel.id}/", json={"size": 9}, headers=headers
        )
        assert updated.status_code == 200
        assert updated.get_json() == {"id": channel.id, "type": "oneshot", "size": 9}

        deleted = client.delete(f"/api/v1/discord/categories/{channel.id}/", headers=headers)
        assert deleted.status_code == 204
        assert db_session.get(Channel, channel.id) is None

    def test_get(self, admin_api, db_session):
        client, headers = admin_api
        channel = ChannelFactory(db_session, type="campaign", size=4)
        response = client.get(f"/api/v1/discord/categories/{channel.id}/", headers=headers)
        assert response.status_code == 200
        assert response.get_json() == {"id": channel.id, "type": "campaign", "size": 4}

    def test_get_unknown_is_404(self, admin_api):
        client, headers = admin_api
        response = client.get("/api/v1/discord/categories/999999999999999999/", headers=headers)
        assert response.status_code == 404

    def test_update_rejects_negative_size(self, admin_api, db_session):
        client, headers = admin_api
        channel = ChannelFactory(db_session)
        response = client.patch(
            f"/api/v1/discord/categories/{channel.id}/", json={"size": -1}, headers=headers
        )
        assert response.status_code == 400

    def test_create_on_discord(self, admin_api, db_session):
        client, headers = admin_api
        with patch("qm.api.discord_admin.discord_service") as discord:
            discord.create_category.return_value = {"id": "1150000000000000999"}
            response = client.post(
                "/api/v1/discord/categories/", json={"type": "campaign"}, headers=headers
            )
        assert response.status_code == 201
        assert response.get_json() == {"id": "1150000000000000999", "type": "campaign", "size": 0}
        assert "{n}" not in discord.create_category.call_args.args[0]

    def test_create_rejects_unknown_type(self, admin_api):
        client, headers = admin_api
        response = client.post("/api/v1/discord/categories/", json={"type": "x"}, headers=headers)
        assert response.status_code == 400

    def test_reconcile(self, admin_api, db_session):
        client, headers = admin_api
        channel = ChannelFactory(db_session, size=5)
        with patch("qm.api.discord_admin.discord_service") as discord:
            discord.list_guild_channels.return_value = [
                {"type": 0, "parent_id": channel.id},
                {"type": 0, "parent_id": channel.id},
            ]
            response = client.post("/api/v1/discord/categories/reconcile/", headers=headers)
        assert response.status_code == 200
        assert {"id": channel.id, "old": 5, "new": 2} in response.get_json()["corrections"]

    def test_settings(self, admin_api):
        client, headers = admin_api
        current = client.get("/api/v1/discord/category-settings/", headers=headers).get_json()
        assert current["channel_limit"] == 50

        updated = client.patch(
            "/api/v1/discord/category-settings/",
            json={"auto_threshold": 40, "name_templates": {"campaign": "Campagnes {n}"}},
            headers=headers,
        ).get_json()
        assert updated["auto_threshold"] == 40
        assert updated["name_templates"]["campaign"] == "Campagnes {n}"
        assert updated["name_templates"]["oneshot"] == current["name_templates"]["oneshot"]

    @pytest.mark.parametrize(
        "payload",
        [
            {"auto_threshold": 0},
            {"auto_threshold": 51},
            {"name_templates": {"campaign": "Sans numéro"}},
            {"name_templates": {"inconnu": "X {n}"}},
        ],
    )
    def test_settings_refused(self, admin_api, payload):
        client, headers = admin_api
        response = client.patch(
            "/api/v1/discord/category-settings/", json=payload, headers=headers
        )
        assert response.status_code == 400

    def test_requires_permission(self, api_client, player_headers):
        response = api_client.get("/api/v1/discord/categories/", headers=player_headers)
        assert response.status_code == 403
        assert response.get_json()["details"]["permission"] == "channel.manage"


class TestOutboxTasks:
    """``/discord/tasks/`` (``discord_task.manage``)."""

    def test_list_filter_and_counts(self, admin_api, db_session, gm_user, default_system):
        client, headers = admin_api
        game = GameFactory(db_session, gm_id=gm_user.id, system_id=default_system.id)
        task = _task(db_session, game_id=game.id)
        response = client.get("/api/v1/discord/tasks/?status=failed&per_page=100", headers=headers)
        assert response.status_code == 200
        item = next(t for t in response.get_json()["items"] if t["id"] == task.id)
        assert item["game"] == {"id": game.id, "slug": game.slug, "name": game.name}
        assert all(t["status"] == "failed" for t in response.get_json()["items"])

        counts = client.get("/api/v1/discord/tasks/counts/", headers=headers).get_json()
        assert set(counts) == {"pending", "done", "failed", "cancelled"}
        assert counts["failed"] >= 1

    def test_retry_then_cancel(self, admin_api, db_session):
        client, headers = admin_api
        task = _task(db_session)
        retried = client.post(f"/api/v1/discord/tasks/{task.id}/retry/", headers=headers)
        assert retried.status_code == 200
        assert retried.get_json()["status"] == "pending"
        assert retried.get_json()["attempts"] == 0

        cancelled = client.post(f"/api/v1/discord/tasks/{task.id}/cancel/", headers=headers)
        assert cancelled.get_json()["status"] == "cancelled"

        again = client.post(f"/api/v1/discord/tasks/{task.id}/cancel/", headers=headers)
        assert again.status_code == 400

    def test_done_task_cannot_be_retried(self, admin_api, db_session):
        client, headers = admin_api
        task = _task(db_session, status="done")
        response = client.post(f"/api/v1/discord/tasks/{task.id}/retry/", headers=headers)
        assert response.status_code == 400

    def test_unknown_task(self, admin_api):
        client, headers = admin_api
        response = client.post("/api/v1/discord/tasks/999999999/retry/", headers=headers)
        assert response.status_code == 404

    def test_requires_permission(self, api_client, player_headers):
        response = api_client.get("/api/v1/discord/tasks/", headers=player_headers)
        assert response.status_code == 403


class TestUsersAdministration:
    """``GET /users/``, ``GET /users/<id>/games/`` (``users.view``), ``PATCH /users/<id>/``
    (``users.manage``)."""

    def test_list_with_search(self, admin_api, db_session):
        client, headers = admin_api
        user = UserFactory(db_session, name="Membre Recherché Unique")
        response = client.get("/api/v1/users/?search=Recherché Unique", headers=headers)
        assert response.status_code == 200
        assert [u["id"] for u in response.get_json()["items"]] == [user.id]

    def test_update(self, admin_api, db_session):
        client, headers = admin_api
        user = UserFactory(db_session)
        response = client.patch(
            f"/api/v1/users/{user.id}/",
            json={
                "can_post_games": False,
                "not_player_as_of": "2026-10-01T12:00:00+02:00",
                "username": "ignoré",
            },
            headers=headers,
        )
        assert response.status_code == 200
        db_session.refresh(user)
        assert user.can_post_games is False
        assert user.not_player_as_of == datetime(2026, 10, 1, 10, 0)
        assert user.username != "ignoré"

    def test_update_clears_date(self, admin_api, db_session):
        client, headers = admin_api
        user = UserFactory(db_session, not_player_as_of=datetime(2026, 1, 1))
        client.patch(f"/api/v1/users/{user.id}/", json={"not_player_as_of": None}, headers=headers)
        assert db_session.get(User, user.id).not_player_as_of is None

    def test_update_unknown(self, admin_api):
        client, headers = admin_api
        response = client.patch("/api/v1/users/nobody/", json={"name": "x"}, headers=headers)
        assert response.status_code == 404

    def test_games(self, admin_api, db_session, default_system):
        client, headers = admin_api
        gm = UserFactory(db_session)
        game = GameFactory(db_session, gm_id=gm.id, system_id=default_system.id)
        body = client.get(f"/api/v1/users/{gm.id}/games/", headers=headers).get_json()
        assert [g["id"] for g in body["gm"]] == [game.id]
        assert body["player"] == []
        assert body["viewer"] == []

    def test_delegated_user(self, api_client, player_headers, db_session):
        PermissionService().grant("users.view", "user", TEST_REGULAR_USER_ID)
        assert api_client.get("/api/v1/users/", headers=player_headers).status_code == 200

    def test_viewing_is_not_editing(self, api_client, player_headers, db_session):
        """``users.view`` alone cannot give anyone, themselves included, the posting right."""
        user = UserFactory(db_session)
        user.can_post_games = False
        db_session.commit()
        PermissionService().grant("users.view", "user", TEST_REGULAR_USER_ID)
        url = f"/api/v1/users/{user.id}/"
        body = {"can_post_games": True}

        refused = api_client.patch(url, json=body, headers=player_headers)
        assert refused.status_code == 403
        assert refused.get_json()["details"]["permission"] == "users.manage"
        PermissionService().grant("users.manage", "user", TEST_REGULAR_USER_ID)
        assert api_client.patch(url, json=body, headers=player_headers).status_code == 200

    def test_requires_permission(self, api_client, player_headers):
        response = api_client.patch(
            f"/api/v1/users/{TEST_REGULAR_USER_ID}/", json={"name": "x"}, headers=player_headers
        )
        assert response.status_code == 403


class TestAudit:
    """``/app-logs/`` (``app_log.view``) and ``/game-events/`` (``game_event.view``)."""

    def test_app_logs_filters(self, admin_api, db_session):
        client, headers = admin_api
        now = datetime.now(timezone.utc)
        error = AppLogFactory(
            db_session, level="ERROR", level_no=40, logger="qm.audit_test", timestamp=now
        )
        AppLogFactory(db_session, level="INFO", level_no=20, logger="qm.audit_test", timestamp=now)
        start = (now - timedelta(minutes=1)).replace(tzinfo=None).isoformat()
        response = client.get(
            f"/api/v1/app-logs/?level=error&logger=audit_test&start={start}", headers=headers
        )
        assert response.status_code == 200
        assert [r["id"] for r in response.get_json()["items"]] == [error.id]

    def test_app_logs_end_bound_and_acting_user(self, admin_api, db_session):
        client, headers = admin_api
        now = datetime.now(timezone.utc)
        token = uuid4().hex[:10]
        old = AppLogFactory(
            db_session,
            message=f"old {token}",
            timestamp=now - timedelta(days=10),
            user_id="999",
            username="admin_bob",
        )
        AppLogFactory(db_session, message=f"recent {token}", timestamp=now)
        end = (now - timedelta(days=2)).isoformat()
        response = client.get(
            "/api/v1/app-logs/", query_string={"end": end, "search": token}, headers=headers
        ).get_json()
        assert [r["id"] for r in response["items"]] == [old.id]
        assert (response["items"][0]["user_id"], response["items"][0]["username"]) == (
            "999",
            "admin_bob",
        )

    @pytest.mark.parametrize("query", ["level=LOUD", "start=hier"])
    def test_app_logs_bad_filters(self, admin_api, query):
        client, headers = admin_api
        assert client.get(f"/api/v1/app-logs/?{query}", headers=headers).status_code == 400

    def test_game_events(self, admin_api, db_session, gm_user, default_system):
        client, headers = admin_api
        game = GameFactory(db_session, gm_id=gm_user.id, system_id=default_system.id)
        event = GameEventFactory(
            db_session, game_id=game.id, description="Événement d'audit unique 42"
        )
        response = client.get(
            "/api/v1/game-events/?search=audit unique 42", headers=headers
        ).get_json()
        assert [e["id"] for e in response["items"]] == [event.id]
        item = response["items"][0]
        assert item["game"] == {"id": game.id, "slug": game.slug, "name": game.name}
        assert item["user"] is None

    def test_game_events_name_who_acted(self, admin_api, db_session, gm_user, default_system):
        client, headers = admin_api
        game = GameFactory(db_session, gm_id=gm_user.id, system_id=default_system.id)
        GameEventFactory(
            db_session, game_id=game.id, user_id=gm_user.id, description="Audit acteur 43"
        )
        item = client.get("/api/v1/game-events/?search=acteur 43", headers=headers).get_json()[
            "items"
        ][0]
        assert item["user"] == gm_user.to_public_dict()

    def test_game_events_search_matches_the_game_slug(self, admin_api, db_session, default_system):
        client, headers = admin_api
        token = uuid4().hex[:10]
        game = GameFactory(db_session, slug=f"slug-{token}", system_id=default_system.id)
        event = GameEventFactory(db_session, game_id=game.id, description="Audit row")
        hit = client.get(f"/api/v1/game-events/?search={token}", headers=headers).get_json()
        assert [e["id"] for e in hit["items"]] == [event.id]
        miss = client.get(f"/api/v1/game-events/?search=absent-{token}", headers=headers)
        assert miss.get_json()["items"] == []

    @pytest.mark.parametrize(
        ("url", "permission"),
        [("/api/v1/app-logs/", "app_log.view"), ("/api/v1/game-events/", "game_event.view")],
    )
    def test_require_permission(self, api_client, player_headers, url, permission):
        response = api_client.get(url, headers=player_headers)
        assert response.status_code == 403
        assert response.get_json()["details"]["permission"] == permission

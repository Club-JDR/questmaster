"""Tests for the Discord messages, settings and permissions admin endpoints."""

from unittest.mock import patch

import pytest

from core.exceptions import DiscordAPIError
from core.extensions import cache
from core.models import DiscordMessage, PermissionGrant
from core.services.discord_directory import DIRECTORY_CACHE_KEY
from core.services.permission import PermissionService
from tests.constants import TEST_ADMIN_USER_ID, TEST_REGULAR_USER_ID

CHANNEL_ID = "1200000000000000000"
OTHER_CHANNEL_ID = "1200000000000000001"


@pytest.fixture
def discord():
    """The Discord service the message service calls, mocked."""
    with patch("qm.api.discord_messages.discord_message_service.discord") as mock:
        mock.create_message.return_value = {"id": "1300000000000000000"}
        yield mock


@pytest.fixture
def post_channels(test_app, db_session):
    """The server's channels as the scheduler read them: two text channels and a forum."""
    channels = [
        {"id": "1200000000000000009", "name": "Le club", "kind": "category", "category": None},
        {"id": CHANNEL_ID, "name": "annonces", "kind": "text", "category": "Le club"},
        {"id": OTHER_CHANNEL_ID, "name": "général", "kind": "text", "category": None},
        {"id": "1200000000000000002", "name": "projets", "kind": "forum", "category": None},
    ]
    with test_app.app_context():
        cache.set(DIRECTORY_CACHE_KEY, {"channels": channels, "read_at": "2026-12-28T10:00:00"})
        yield
        cache.delete(DIRECTORY_CACHE_KEY)


class TestDiscordChannels:
    """``/discord/channels/``: the server's text channels, as the scheduler read them, for an
    admin; those of the delegates' list for a delegate of ``discord.send``."""

    def test_an_admin_gets_every_text_channel(self, admin_api, post_channels):
        client, headers = admin_api
        listed = client.get("/api/v1/discord/channels/", headers=headers)
        assert listed.status_code == 200
        assert listed.get_json() == [
            {
                "channel_id": CHANNEL_ID,
                "label": "annonces",
                "category": "Le club",
                "delegates": False,
            },
            {
                "channel_id": OTHER_CHANNEL_ID,
                "label": "général",
                "category": None,
                "delegates": False,
            },
        ]

    def test_an_admin_chooses_the_delegates_channels(self, admin_api, post_channels):
        client, headers = admin_api
        chosen = client.put(
            "/api/v1/discord/channels/delegates/",
            json={"channel_ids": [OTHER_CHANNEL_ID]},
            headers=headers,
        )
        assert chosen.status_code == 200
        assert [c["delegates"] for c in chosen.get_json()] == [False, True]
        refused = client.put(
            "/api/v1/discord/channels/delegates/",
            json={"channel_ids": ["1200000000000000002"]},  # the forum
            headers=headers,
        )
        assert refused.status_code == 400
        assert refused.get_json()["details"]["field"] == "channel_ids"

    def test_a_delegate_gets_and_posts_in_the_list_only(
        self, admin_api, api_client, player_headers, post_channels, discord
    ):
        client, headers = admin_api
        client.put(
            "/api/v1/discord/channels/delegates/",
            json={"channel_ids": [OTHER_CHANNEL_ID]},
            headers=headers,
        )
        PermissionService().grant("discord.send", "user", TEST_REGULAR_USER_ID)

        listed = api_client.get("/api/v1/discord/channels/", headers=player_headers)
        assert [c["channel_id"] for c in listed.get_json()] == [OTHER_CHANNEL_ID]
        sent = api_client.post(
            "/api/v1/discord/messages/",
            json={"channel_id": CHANNEL_ID, "content": "Coucou"},
            headers=player_headers,
        )
        assert sent.status_code == 400
        assert sent.get_json()["details"]["field"] == "channel"
        refused = api_client.put(
            "/api/v1/discord/channels/delegates/",
            json={"channel_ids": [CHANNEL_ID]},
            headers=player_headers,
        )
        assert refused.status_code == 403

    def test_the_list_is_no_longer_edited_one_by_one(self, admin_api):
        client, headers = admin_api
        added = client.post(
            "/api/v1/discord/channels/", json={"channel_id": CHANNEL_ID}, headers=headers
        )
        assert added.status_code == 405
        removed = client.delete(f"/api/v1/discord/channels/{CHANNEL_ID}/", headers=headers)
        assert removed.status_code == 404

    def test_requires_permission(self, api_client, player_headers):
        response = api_client.get("/api/v1/discord/channels/", headers=player_headers)
        assert response.status_code == 403
        assert response.get_json()["details"]["permission"] == "discord.send"


class TestDiscordMessages:
    """``/discord/messages/``."""

    def test_send_records_the_message(self, admin_api, post_channels, discord, db_session):
        client, headers = admin_api
        response = client.post(
            "/api/v1/discord/messages/",
            json={
                "channel_id": CHANNEL_ID,
                "content": "Bonne semaine !",
                "embeds": [{"title": "Soirée", "color": 0x5865F2}, {"color": 0xFF0000}],
                "buttons": [{"label": "Voir", "url": "https://questmaster.club-jdr.fr/"}],
            },
            headers=headers,
        )
        assert response.status_code == 201
        body = response.get_json()
        assert body["channel_label"] == "annonces"
        assert [e["title"] for e in body["embeds"]] == ["Soirée"]
        assert body["buttons"] == [{"label": "Voir", "url": "https://questmaster.club-jdr.fr/"}]
        discord.create_message.assert_called_once()
        assert db_session.get(DiscordMessage, body["id"]).discord_msg_id == "1300000000000000000"

    @pytest.mark.parametrize("channel_id", ["999", "1200000000000000002"])
    def test_send_to_an_unpostable_channel(self, admin_api, post_channels, discord, channel_id):
        client, headers = admin_api
        response = client.post(
            "/api/v1/discord/messages/",
            json={"channel_id": channel_id, "content": "x"},
            headers=headers,
        )
        assert response.status_code == 400
        assert response.get_json()["details"]["field"] == "channel"
        discord.create_message.assert_not_called()

    def test_send_needs_content_or_embed(self, admin_api, post_channels, discord):
        client, headers = admin_api
        response = client.post(
            "/api/v1/discord/messages/",
            json={"channel_id": CHANNEL_ID, "content": "  ", "embeds": [{"color": 1}]},
            headers=headers,
        )
        assert response.status_code == 400
        assert response.get_json()["details"]["field"] == "content"

    def test_discord_failure_records_nothing(self, admin_api, post_channels, discord, db_session):
        client, headers = admin_api
        discord.create_message.side_effect = DiscordAPIError("boom", status_code=500)
        before = db_session.query(DiscordMessage).count()
        response = client.post(
            "/api/v1/discord/messages/",
            json={"channel_id": CHANNEL_ID, "content": "x"},
            headers=headers,
        )
        assert response.status_code == 502
        assert db_session.query(DiscordMessage).count() == before

    def test_edit_moves_and_delete(self, admin_api, post_channels, discord):
        client, headers = admin_api
        sent = client.post(
            "/api/v1/discord/messages/",
            json={"channel_id": CHANNEL_ID, "content": "Avant"},
            headers=headers,
        ).get_json()

        discord.create_message.return_value = {"id": "1300000000000000099"}
        edited = client.put(
            f"/api/v1/discord/messages/{sent['id']}/",
            json={"channel_id": OTHER_CHANNEL_ID, "content": "Après"},
            headers=headers,
        )
        assert edited.status_code == 200
        body = edited.get_json()
        assert body["content"] == "Après"
        assert body["channel_label"] == "général"
        assert body["discord_msg_id"] == "1300000000000000099"
        discord.delete_message.assert_called_once_with("1300000000000000000", CHANNEL_ID)

        fetched = client.get(f"/api/v1/discord/messages/{sent['id']}/", headers=headers)
        assert fetched.get_json()["content"] == "Après"

        listed = client.get("/api/v1/discord/messages/?per_page=100", headers=headers).get_json()
        assert sent["id"] in {m["id"] for m in listed["items"]}

        deleted = client.delete(f"/api/v1/discord/messages/{sent['id']}/", headers=headers)
        assert deleted.status_code == 204
        missing = client.get(f"/api/v1/discord/messages/{sent['id']}/", headers=headers)
        assert missing.status_code == 404

    def test_edit_keeps_a_channel_no_longer_listed(self, admin_api, post_channels, discord):
        client, headers = admin_api
        sent = client.post(
            "/api/v1/discord/messages/",
            json={"channel_id": CHANNEL_ID, "content": "Avant"},
            headers=headers,
        ).get_json()
        cache.delete(DIRECTORY_CACHE_KEY)  # say, the channel became a game's

        edited = client.put(
            f"/api/v1/discord/messages/{sent['id']}/",
            json={"channel_id": CHANNEL_ID, "content": "Après"},
            headers=headers,
        )
        assert edited.status_code == 200
        assert edited.get_json()["channel_label"] == "annonces"
        discord.update_message.assert_called_once()
        moved = client.put(
            f"/api/v1/discord/messages/{sent['id']}/",
            json={"channel_id": OTHER_CHANNEL_ID, "content": "Ailleurs"},
            headers=headers,
        )
        assert moved.status_code == 400

    def test_rejects_bad_image_url(self, admin_api, post_channels, discord):
        client, headers = admin_api
        response = client.post(
            "/api/v1/discord/messages/",
            json={"channel_id": CHANNEL_ID, "embeds": [{"title": "x", "image_url": "pas-url"}]},
            headers=headers,
        )
        assert response.status_code == 400


class TestSettings:
    """``/settings/`` and ``/settings/cache/clear/`` (admin only)."""

    def test_get(self, admin_api):
        client, headers = admin_api
        response = client.get("/api/v1/settings/", headers=headers)
        assert response.status_code == 200
        body = response.get_json()
        assert "POSTS_CHANNEL_ID" in {o["key"] for o in body["overrides"]}
        assert body["operational"]["games_per_page"] >= 1
        assert {"target": "systems", "label": "Systèmes"} in body["cache_targets"]

    def test_role_count(self, admin_api):
        client, headers = admin_api
        with patch("qm.api.settings.discord_service.count_roles_cached", return_value=187):
            assert client.get("/api/v1/settings/", headers=headers).get_json()["role_count"] == 187

    def test_role_count_when_discord_fails(self, admin_api):
        client, headers = admin_api
        with patch(
            "qm.api.settings.discord_service.count_roles_cached",
            side_effect=DiscordAPIError("down", status_code=503),
        ):
            response = client.get("/api/v1/settings/", headers=headers)
        assert response.status_code == 200
        assert response.get_json()["role_count"] is None

    def test_patch_override_and_operational(self, admin_api):
        client, headers = admin_api
        response = client.patch(
            "/api/v1/settings/",
            json={
                "overrides": {"POSTS_CHANNEL_ID": "1200000000000000042"},
                "operational": {"games_per_page": 24, "direct_permissions": True},
            },
            headers=headers,
        )
        assert response.status_code == 200
        body = response.get_json()
        override = next(o for o in body["overrides"] if o["key"] == "POSTS_CHANNEL_ID")
        assert override["effective"] == "1200000000000000042"
        assert body["operational"]["games_per_page"] == 24
        assert body["operational"]["direct_permissions"] is True

        cleared = client.patch(
            "/api/v1/settings/", json={"overrides": {"POSTS_CHANNEL_ID": None}}, headers=headers
        ).get_json()
        override = next(o for o in cleared["overrides"] if o["key"] == "POSTS_CHANNEL_ID")
        assert override["override"] is None

    def test_the_minimum_of_votes_of_the_admins_votes(self, admin_api):
        client, headers = admin_api
        body = client.get("/api/v1/settings/", headers=headers).get_json()
        assert (
            body["operational"]["decision_min_votes"],
            body["limits"]["decision_min_votes_max"],
        ) == (
            3,
            20,
        )
        body = client.patch(
            "/api/v1/settings/", json={"operational": {"decision_min_votes": 1}}, headers=headers
        ).get_json()
        assert body["operational"]["decision_min_votes"] == 1

    @pytest.mark.parametrize(
        "payload",
        [
            {"overrides": {"SECRET_KEY": "x"}},
            {"operational": {"games_per_page": 0}},
            {"operational": {"games_per_page": "beaucoup"}},
            {"operational": {"decision_min_votes": 21}},
        ],
    )
    def test_patch_refused(self, admin_api, payload):
        client, headers = admin_api
        response = client.patch("/api/v1/settings/", json=payload, headers=headers)
        assert response.status_code == 400

    def test_clear_cache(self, admin_api):
        client, headers = admin_api
        with patch("qm.api.settings.clear_cache_target") as clear:
            response = client.post(
                "/api/v1/settings/cache/clear/", json={"target": "systems"}, headers=headers
            )
        assert response.status_code == 200
        clear.assert_called_once_with("systems")

    def test_clear_cache_unknown_target(self, admin_api):
        client, headers = admin_api
        response = client.post(
            "/api/v1/settings/cache/clear/", json={"target": "nope"}, headers=headers
        )
        assert response.status_code == 400

    def test_a_grant_does_not_open_settings(self, api_client, player_headers):
        """Settings have no delegable capability: admins only."""
        PermissionService().grant("users.view", "user", TEST_REGULAR_USER_ID)
        response = api_client.get("/api/v1/settings/", headers=player_headers)
        assert response.status_code == 403
        assert response.get_json()["code"] == "ADMIN_REQUIRED"


class TestPermissions:
    """``/permissions/`` (admins only)."""

    def test_grant_list_revoke(self, admin_api, db_session):
        client, headers = admin_api
        granted = client.post(
            "/api/v1/permissions/grants/",
            json={
                "permission_key": "moderation.manage",
                "subject_type": "user",
                "subject_id": TEST_REGULAR_USER_ID,
            },
            headers=headers,
        )
        assert granted.status_code == 201
        grant = granted.get_json()
        assert grant["granted_by_id"] == TEST_ADMIN_USER_ID
        assert grant["subject_label"]

        again = client.post(
            "/api/v1/permissions/grants/",
            json={
                "permission_key": "moderation.manage",
                "subject_type": "user",
                "subject_id": TEST_REGULAR_USER_ID,
            },
            headers=headers,
        )
        assert again.get_json()["id"] == grant["id"]

        listed = client.get("/api/v1/permissions/", headers=headers).get_json()
        assert "moderation.manage" in {p["key"] for p in listed["catalog"]}
        assert grant["id"] in {g["id"] for g in listed["grants"]}

        revoked = client.delete(f"/api/v1/permissions/grants/{grant['id']}/", headers=headers)
        assert revoked.status_code == 204
        assert db_session.get(PermissionGrant, grant["id"]) is None

    def test_grant_takes_effect_for_the_api(self, admin_api, player_headers):
        """A user granted moderation by the API can then use the moderation API."""
        client, headers = admin_api
        assert client.get("/api/v1/infractions/", headers=player_headers).status_code == 403
        client.post(
            "/api/v1/permissions/grants/",
            json={
                "permission_key": "moderation.manage",
                "subject_type": "user",
                "subject_id": TEST_REGULAR_USER_ID,
            },
            headers=headers,
        )
        assert client.get("/api/v1/infractions/", headers=player_headers).status_code == 200

    @pytest.mark.parametrize(
        "payload",
        [
            {"permission_key": "nope", "subject_type": "user", "subject_id": "1"},
            {"permission_key": "users.view", "subject_type": "group", "subject_id": "1"},
            {"permission_key": "users.view", "subject_type": "user", "subject_id": "abc"},
        ],
    )
    def test_invalid_grant(self, admin_api, payload):
        client, headers = admin_api
        response = client.post("/api/v1/permissions/grants/", json=payload, headers=headers)
        assert response.status_code == 400

    def test_requires_permission(self, api_client, player_headers):
        response = api_client.get("/api/v1/permissions/", headers=player_headers)
        assert response.status_code == 403

    def test_no_grant_opens_them(self, admin_api, player_headers):
        """Whoever manages grants holds every capability: no grant can delegate that."""
        client, headers = admin_api
        catalog = client.get("/api/v1/permissions/", headers=headers).get_json()["catalog"]
        for permission in catalog:
            client.post(
                "/api/v1/permissions/grants/",
                json={
                    "permission_key": permission["key"],
                    "subject_type": "user",
                    "subject_id": TEST_REGULAR_USER_ID,
                },
                headers=headers,
            )
        for method, path in (
            ("get", "/api/v1/permissions/"),
            ("post", "/api/v1/permissions/grants/"),
            ("delete", "/api/v1/permissions/grants/1/"),
        ):
            response = getattr(client, method)(path, headers=player_headers)
            assert (response.status_code, response.get_json()["code"]) == (403, "ADMIN_REQUIRED")

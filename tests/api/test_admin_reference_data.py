"""Tests for the admin write endpoints of the reference data (systems, VTTs, special events).

Run against the real database with Discord lookups mocked: the permission gate
reads live roles and grants (``load_current_user``), never the token's claims.
"""

import pytest

from core.models import SpecialEvent, System, Vtt
from core.services.permission import PermissionService
from qm.api.auth import api_permission_required
from tests.api.conftest import make_jwt_token
from tests.constants import TEST_REGULAR_USER_ID
from tests.factories import GameFactory, SpecialEventFactory, SystemFactory, UserFactory


class TestPermissionGate:
    """The ``api_permission_required`` gate shared by every admin endpoint."""

    def test_anonymous_is_refused(self, api_client, db_session):
        response = api_client.post("/api/v1/systems/", json={"name": "Anonyme"})
        assert response.status_code == 403
        assert response.get_json()["code"] == "UNAUTHORIZED"

    def test_player_without_grant_is_refused(self, api_client, player_headers):
        response = api_client.post(
            "/api/v1/vtts/", json={"name": "Refusé"}, headers=player_headers
        )
        assert response.status_code == 403
        body = response.get_json()
        assert body["code"] == "PERMISSION_REQUIRED"
        assert body["details"]["permission"] == "vtt.manage"

    def test_admin_claim_in_token_is_not_trusted(self, test_app, api_client, player_headers):
        """A token claiming ``is_admin`` gains nothing: the live role decides."""
        forged = make_jwt_token(test_app, TEST_REGULAR_USER_ID, is_admin=True)
        response = api_client.post(
            "/api/v1/vtts/", json={"name": "Forgé"}, headers={"Authorization": f"Bearer {forged}"}
        )
        assert response.status_code == 403

    def test_delegated_user_is_allowed(self, api_client, player_headers):
        """A user granted the capability (not an admin) may use the endpoint."""
        PermissionService().grant("vtt.manage", "user", TEST_REGULAR_USER_ID)
        response = api_client.post(
            "/api/v1/vtts/", json={"name": "VTT délégué"}, headers=player_headers
        )
        assert response.status_code == 201

    def test_grant_covers_its_own_capability_only(self, api_client, player_headers):
        PermissionService().grant("vtt.manage", "user", TEST_REGULAR_USER_ID)
        response = api_client.post(
            "/api/v1/systems/", json={"name": "Hors délégation"}, headers=player_headers
        )
        assert response.status_code == 403

    def test_unknown_permission_key_fails_at_import(self):
        with pytest.raises(ValueError):
            api_permission_required("no.such.permission")


class TestSystemWrites:
    """``POST /systems/``, ``PATCH``/``DELETE /systems/<id>/`` (``system.manage``)."""

    def test_create(self, admin_api, db_session):
        client, headers = admin_api
        response = client.post(
            "/api/v1/systems/",
            json={
                "name": "  Système API  ",
                "description": "Un jeu.",
                "reference_url": "https://www.legrog.org/jeux/systeme-api",
                "icon": " ",
            },
            headers=headers,
        )
        assert response.status_code == 201
        body = response.get_json()
        assert body["name"] == "Système API"
        assert body["icon"] is None
        assert db_session.get(System, body["id"]).description == "Un jeu."

    def test_create_requires_name(self, admin_api):
        client, headers = admin_api
        response = client.post("/api/v1/systems/", json={"name": "   "}, headers=headers)
        assert response.status_code == 400
        assert "name" in response.get_json()["details"]["fields"]

    def test_create_duplicate_name(self, admin_api, db_session):
        client, headers = admin_api
        existing = SystemFactory(db_session)
        response = client.post("/api/v1/systems/", json={"name": existing.name}, headers=headers)
        assert response.status_code == 400
        assert response.get_json()["details"]["field"] == "name"

    def test_create_rejects_bad_reference_url(self, admin_api):
        client, headers = admin_api
        response = client.post(
            "/api/v1/systems/",
            json={"name": "URL invalide", "reference_url": "legrog.org"},
            headers=headers,
        )
        assert response.status_code == 400
        assert response.get_json()["details"]["field"] == "reference_url"

    def test_create_rejects_unknown_icon_media(self, admin_api):
        client, headers = admin_api
        response = client.post(
            "/api/v1/systems/",
            json={"name": "Icône absente", "icon_media_id": 999999999},
            headers=headers,
        )
        assert response.status_code == 400
        assert response.get_json()["details"]["field"] == "icon_media_id"

    def test_partial_update(self, admin_api, db_session):
        client, headers = admin_api
        system = SystemFactory(db_session, description="Avant")
        response = client.patch(
            f"/api/v1/systems/{system.id}/", json={"description": "Après"}, headers=headers
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body["description"] == "Après"
        assert body["name"] == system.name

    def test_update_to_taken_name(self, admin_api, db_session):
        client, headers = admin_api
        taken = SystemFactory(db_session)
        system = SystemFactory(db_session)
        response = client.patch(
            f"/api/v1/systems/{system.id}/", json={"name": taken.name}, headers=headers
        )
        assert response.status_code == 400

    def test_update_unknown(self, admin_api):
        client, headers = admin_api
        response = client.patch("/api/v1/systems/999999999/", json={}, headers=headers)
        assert response.status_code == 404
        assert response.get_json()["code"] == "NOT_FOUND"

    def test_delete(self, admin_api, db_session):
        client, headers = admin_api
        system = SystemFactory(db_session)
        response = client.delete(f"/api/v1/systems/{system.id}/", headers=headers)
        assert response.status_code == 204
        assert db_session.get(System, system.id) is None

    def test_delete_in_use(self, admin_api, db_session):
        client, headers = admin_api
        system = SystemFactory(db_session)
        GameFactory(db_session, system_id=system.id, gm_id=UserFactory(db_session).id)
        response = client.delete(f"/api/v1/systems/{system.id}/", headers=headers)
        assert response.status_code == 409
        assert response.get_json()["code"] == "RESOURCE_IN_USE"


class TestVttWrites:
    """``POST /vtts/``, ``PATCH``/``DELETE /vtts/<id>/`` (``vtt.manage``)."""

    def test_crud(self, admin_api, db_session):
        client, headers = admin_api
        created = client.post("/api/v1/vtts/", json={"name": "VTT API"}, headers=headers)
        assert created.status_code == 201
        vtt_id = created.get_json()["id"]

        updated = client.patch(
            f"/api/v1/vtts/{vtt_id}/", json={"icon": "/static/img/vtt.png"}, headers=headers
        )
        assert updated.status_code == 200
        assert updated.get_json()["icon"] == "/static/img/vtt.png"
        assert updated.get_json()["name"] == "VTT API"

        deleted = client.delete(f"/api/v1/vtts/{vtt_id}/", headers=headers)
        assert deleted.status_code == 204
        assert db_session.get(Vtt, vtt_id) is None

    def test_rename_to_taken_name(self, admin_api):
        client, headers = admin_api
        vtt_id = client.post("/api/v1/vtts/", json={"name": "VTT B"}, headers=headers).get_json()[
            "id"
        ]
        response = client.patch(
            f"/api/v1/vtts/{vtt_id}/", json={"name": "Foundry"}, headers=headers
        )
        assert response.status_code == 400


class TestSpecialEventWrites:
    """``POST /special-events/``, ``PATCH``/``DELETE /special-events/<id>/``."""

    def test_crud(self, admin_api, db_session):
        client, headers = admin_api
        created = client.post(
            "/api/v1/special-events/",
            json={"name": "Événement API", "emoji": "🎃", "color": 0xFF6600},
            headers=headers,
        )
        assert created.status_code == 201
        body = created.get_json()
        assert body["active"] is False
        assert body["color"] == 0xFF6600

        updated = client.patch(
            f"/api/v1/special-events/{body['id']}/", json={"active": True}, headers=headers
        )
        assert updated.status_code == 200
        assert updated.get_json()["active"] is True
        assert updated.get_json()["emoji"] == "🎃"

        deleted = client.delete(f"/api/v1/special-events/{body['id']}/", headers=headers)
        assert deleted.status_code == 204
        assert db_session.get(SpecialEvent, body["id"]) is None

    def test_rejects_out_of_range_colour(self, admin_api):
        client, headers = admin_api
        response = client.post(
            "/api/v1/special-events/",
            json={"name": "Couleur invalide", "color": 0x1000000},
            headers=headers,
        )
        assert response.status_code == 400
        assert "color" in response.get_json()["details"]["fields"]

    def test_requires_its_permission(self, api_client, player_headers):
        response = api_client.post(
            "/api/v1/special-events/", json={"name": "Refusé"}, headers=player_headers
        )
        assert response.status_code == 403
        assert response.get_json()["details"]["permission"] == "special_event.manage"


class TestSpecialEventGames:
    """``GET /special-events/<id>/games/``: the admin's view of an event."""

    def test_lists_the_event_games_drafts_included(self, admin_api, db_session, default_system):
        client, headers = admin_api
        event = SpecialEventFactory(db_session)
        draft = GameFactory(
            db_session, system_id=default_system.id, special_event_id=event.id, status="draft"
        )
        other = GameFactory(db_session, system_id=default_system.id)

        response = client.get(f"/api/v1/special-events/{event.id}/games/", headers=headers)

        assert response.status_code == 200
        games = response.get_json()
        assert [g["id"] for g in games] == [draft.id]
        assert games[0]["status"] == "draft"
        assert set(games[0]["gm"]) == {"id", "name", "avatar"}
        assert other.id not in [g["id"] for g in games]

    def test_unknown_event(self, admin_api):
        client, headers = admin_api
        response = client.get("/api/v1/special-events/999999999/games/", headers=headers)
        assert response.status_code == 404

    def test_requires_its_permission(self, api_client, player_headers, db_session):
        event = SpecialEventFactory(db_session)
        response = api_client.get(
            f"/api/v1/special-events/{event.id}/games/", headers=player_headers
        )
        assert response.status_code == 403
        assert response.get_json()["details"]["permission"] == "special_event.manage"

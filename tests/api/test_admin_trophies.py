"""Tests for the trophy administration endpoints (definitions, user badges, game corrections)."""

import pytest

from config.constants import BADGE_OS_GM_ID
from core.models import Trophy, UserTrophy
from tests.api.conftest import make_jwt_token
from tests.constants import TEST_GM_USER_ID, TEST_REGULAR_USER_ID
from tests.factories import GameFactory, TrophyFactory, UserFactory, UserTrophyFactory


def _held_badge(db_session):
    return UserTrophyFactory(
        db_session, user_id=UserFactory(db_session).id, trophy_id=TrophyFactory(db_session).id
    )


class TestTrophyDefinitions:
    """``/trophies/`` and ``/trophies/<id>/``."""

    def test_list_requires_permission(self, api_client, player_headers):
        response = api_client.get("/api/v1/trophies/", headers=player_headers)
        assert response.status_code == 403
        assert response.get_json()["details"]["permission"] == "trophy.manage"

    def test_list(self, admin_api, db_session):
        client, headers = admin_api
        trophy = TrophyFactory(db_session)
        response = client.get("/api/v1/trophies/", headers=headers)
        assert response.status_code == 200
        assert trophy.id in {t["id"] for t in response.get_json()}

    def test_crud(self, admin_api, db_session):
        client, headers = admin_api
        created = client.post(
            "/api/v1/trophies/", json={"name": " Badge API ", "unique": True}, headers=headers
        )
        assert created.status_code == 201
        body = created.get_json()
        assert body["name"] == "Badge API"
        assert body["unique"] is True

        updated = client.patch(
            f"/api/v1/trophies/{body['id']}/", json={"icon": "/static/b.png"}, headers=headers
        )
        assert updated.status_code == 200
        assert updated.get_json()["icon"] == "/static/b.png"
        assert updated.get_json()["unique"] is True

        deleted = client.delete(f"/api/v1/trophies/{body['id']}/", headers=headers)
        assert deleted.status_code == 204
        assert db_session.get(Trophy, body["id"]) is None

    def test_get(self, admin_api, db_session):
        client, headers = admin_api
        trophy = TrophyFactory(db_session)
        response = client.get(f"/api/v1/trophies/{trophy.id}/", headers=headers)
        assert response.status_code == 200
        assert response.get_json()["name"] == trophy.name

    def test_get_unknown_is_404(self, admin_api):
        client, headers = admin_api
        response = client.get("/api/v1/trophies/999999/", headers=headers)
        assert response.status_code == 404

    def test_get_requires_permission(self, api_client, player_headers, db_session):
        trophy = TrophyFactory(db_session)
        response = api_client.get(f"/api/v1/trophies/{trophy.id}/", headers=player_headers)
        assert response.status_code == 403

    def test_name_too_long(self, admin_api):
        client, headers = admin_api
        response = client.post("/api/v1/trophies/", json={"name": "x" * 65}, headers=headers)
        assert response.status_code == 400

    def test_delete_held_badge_is_refused(self, admin_api, db_session):
        client, headers = admin_api
        user_trophy = _held_badge(db_session)
        response = client.delete(f"/api/v1/trophies/{user_trophy.trophy_id}/", headers=headers)
        assert response.status_code == 409
        assert response.get_json()["code"] == "RESOURCE_IN_USE"
        assert db_session.get(Trophy, user_trophy.trophy_id) is not None


class TestUserTrophies:
    """``/users/<id>/trophies/`` and ``/users/<id>/trophies/<trophy_id>/``."""

    def test_set_awards_then_updates(self, admin_api, db_session):
        client, headers = admin_api
        user = UserFactory(db_session)
        trophy = TrophyFactory(db_session, unique=False)
        url = f"/api/v1/users/{user.id}/trophies/{trophy.id}/"

        awarded = client.put(url, json={"quantity": 2}, headers=headers)
        assert awarded.status_code == 200
        assert awarded.get_json() == {"trophy": trophy.to_dict(), "quantity": 2}

        updated = client.put(url, json={"quantity": 5}, headers=headers)
        assert updated.get_json()["quantity"] == 5

        listed = client.get(f"/api/v1/users/{user.id}/trophies/", headers=headers)
        assert listed.get_json() == [{"trophy": trophy.to_dict(), "quantity": 5}]

    def test_unique_badge_stays_at_one(self, admin_api, db_session):
        client, headers = admin_api
        user = UserFactory(db_session)
        trophy = TrophyFactory(db_session, unique=True)
        response = client.put(
            f"/api/v1/users/{user.id}/trophies/{trophy.id}/", json={"quantity": 4}, headers=headers
        )
        assert response.get_json()["quantity"] == 1

    def test_set_rejects_zero(self, admin_api, db_session):
        client, headers = admin_api
        user = UserFactory(db_session)
        trophy = TrophyFactory(db_session)
        response = client.put(
            f"/api/v1/users/{user.id}/trophies/{trophy.id}/", json={"quantity": 0}, headers=headers
        )
        assert response.status_code == 400

    def test_set_for_unknown_user(self, admin_api, db_session):
        client, headers = admin_api
        trophy = TrophyFactory(db_session)
        response = client.put(
            f"/api/v1/users/no-such-user/trophies/{trophy.id}/",
            json={"quantity": 1},
            headers=headers,
        )
        assert response.status_code == 404

    def test_set_unknown_trophy(self, admin_api, db_session):
        client, headers = admin_api
        user = UserFactory(db_session)
        response = client.put(
            f"/api/v1/users/{user.id}/trophies/999999/", json={"quantity": 1}, headers=headers
        )
        assert response.status_code == 404

    def test_list_for_unknown_user(self, admin_api):
        client, headers = admin_api
        response = client.get("/api/v1/users/no-such-user/trophies/", headers=headers)
        assert response.status_code == 404

    def test_delete(self, admin_api, db_session):
        client, headers = admin_api
        user_trophy = _held_badge(db_session)
        user_id, trophy_id = user_trophy.user_id, user_trophy.trophy_id
        response = client.delete(f"/api/v1/users/{user_id}/trophies/{trophy_id}/", headers=headers)
        assert response.status_code == 204
        assert db_session.get(UserTrophy, (user_id, trophy_id)) is None

    def test_delete_missing(self, admin_api, db_session):
        client, headers = admin_api
        user = UserFactory(db_session)
        response = client.delete(f"/api/v1/users/{user.id}/trophies/1/", headers=headers)
        assert response.status_code == 404

    def test_requires_permission(self, api_client, player_headers):
        response = api_client.delete(
            f"/api/v1/users/{TEST_REGULAR_USER_ID}/trophies/1/", headers=player_headers
        )
        assert response.status_code == 403


class TestGameTrophyCorrections:
    """``POST /games/<slug>/trophies/award|revoke/`` (admin only)."""

    @pytest.fixture
    def archived_game(self, db_session, gm_user, default_system):
        return GameFactory(
            db_session,
            gm_id=gm_user.id,
            system_id=default_system.id,
            type="oneshot",
            status="archived",
            trophies_awarded=False,
        )

    def _gm_badges(self, db_session):
        user_trophy = db_session.get(UserTrophy, (TEST_GM_USER_ID, BADGE_OS_GM_ID))
        return user_trophy.quantity if user_trophy else 0

    def test_award_then_revoke(self, admin_api, db_session, archived_game):
        client, headers = admin_api
        before = self._gm_badges(db_session)

        awarded = client.post(
            f"/api/v1/games/{archived_game.slug}/trophies/award/", headers=headers
        )
        assert awarded.status_code == 200
        assert awarded.get_json()["trophies_awarded"] is True
        assert self._gm_badges(db_session) == before + 1

        again = client.post(f"/api/v1/games/{archived_game.slug}/trophies/award/", headers=headers)
        assert again.status_code == 409
        assert again.get_json()["code"] == "TROPHIES_ALREADY_AWARDED"

        revoked = client.post(
            f"/api/v1/games/{archived_game.slug}/trophies/revoke/", headers=headers
        )
        assert revoked.status_code == 200
        assert revoked.get_json()["trophies_awarded"] is False
        assert self._gm_badges(db_session) == before

    def test_revoke_without_award(self, admin_api, archived_game):
        client, headers = admin_api
        response = client.post(
            f"/api/v1/games/{archived_game.slug}/trophies/revoke/", headers=headers
        )
        assert response.status_code == 409
        assert response.get_json()["code"] == "TROPHIES_NOT_AWARDED"

    def test_not_archived(self, admin_api, db_session, gm_user, default_system):
        client, headers = admin_api
        game = GameFactory(
            db_session, gm_id=gm_user.id, system_id=default_system.id, status="closed"
        )
        response = client.post(f"/api/v1/games/{game.slug}/trophies/award/", headers=headers)
        assert response.status_code == 400

    def test_gm_of_the_game_is_refused(
        self, test_app, api_client, archived_game, mock_discord_lookups
    ):
        """Not a GM's call, even on their own game: an admin correction."""
        token = make_jwt_token(test_app, TEST_GM_USER_ID, is_gm=True)
        response = api_client.post(
            f"/api/v1/games/{archived_game.slug}/trophies/award/",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 403
        assert response.get_json()["code"] == "ADMIN_REQUIRED"

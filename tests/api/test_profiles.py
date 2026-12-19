"""The profile and kudos endpoints: /users/<id>/profile/, /users/<id>/kudos/,
/users/me/kudos/sent/, /kudos/<id>/."""

from datetime import datetime, timedelta

import pytest

from core.extensions import cache
from core.models import Todo
from tests.api.conftest import make_jwt_token
from tests.constants import TEST_ADMIN_USER_ID, TEST_GM_USER_ID, TEST_REGULAR_USER_ID
from tests.factories import GameFactory, GameSessionFactory

PAST = datetime(2025, 9, 1, 20, 0)


@pytest.fixture(autouse=True)
def _fresh_stats():
    cache.clear()


@pytest.fixture
def shared_game(db_session, gm_user, regular_user):
    """A game the GM ran with the regular user as a player, already played."""
    game = GameFactory(db_session, gm_id=gm_user.id, status="open")
    game.players.append(regular_user)
    GameSessionFactory(db_session, game_id=game.id, start=PAST, end=PAST + timedelta(hours=3))
    db_session.flush()
    return game


class TestProfile:
    def test_members_only(self, api_client):
        assert api_client.get(f"/api/v1/users/{TEST_GM_USER_ID}/profile/").status_code == 403

    def test_unknown_member(self, api_client, auth_headers_user, mock_discord_lookups):
        response = api_client.get(
            "/api/v1/users/99999999999999999/profile/", headers=auth_headers_user
        )
        assert response.status_code == 404

    def test_shaped_for_another_member(
        self, api_client, db_session, shared_game, auth_headers_user, mock_discord_lookups
    ):
        response = api_client.get(
            f"/api/v1/users/{TEST_GM_USER_ID}/profile/", headers=auth_headers_user
        )

        assert response.status_code == 200
        data = response.get_json()
        assert data["user"]["id"] == TEST_GM_USER_ID
        assert "username" not in data["user"]
        # The test users' ids are real members of the dev database: other games of
        # theirs may be listed too, so only the fixture's game is looked for.
        assert shared_game.slug in [g["slug"] for g in data["games"]["gm"]]
        assert data["interests"]["availability"] is None
        assert {
            "id": shared_game.id,
            "name": shared_game.name,
            "slug": shared_game.slug,
        } in data["together"]["shared_games"]
        assert data["kudos"] == {"count": 0}
        assert TEST_REGULAR_USER_ID in [link["id"] for link in data["stats"]["network"]["links"]]

    def test_own_profile_has_the_availability(
        self, api_client, auth_headers_user, mock_discord_lookups
    ):
        response = api_client.get(
            f"/api/v1/users/{TEST_REGULAR_USER_ID}/profile/", headers=auth_headers_user
        )
        data = response.get_json()
        assert data["interests"]["availability"] == []
        assert data["together"] is None

    def test_an_unknown_period(self, api_client, auth_headers_user, mock_discord_lookups):
        response = api_client.get(
            f"/api/v1/users/{TEST_GM_USER_ID}/profile/?period=decade", headers=auth_headers_user
        )
        assert response.status_code == 400


class TestKudos:
    def _give(self, api_client, headers, game, message="Merci !"):
        return api_client.post(
            f"/api/v1/users/{TEST_GM_USER_ID}/kudos/",
            json={"game_id": game.id, "message": message},
            headers=headers,
        )

    def test_a_table_mate_leaves_one_and_the_gm_sees_its_toast(
        self, api_client, shared_game, auth_headers_user, auth_headers_gm, mock_discord_lookups
    ):
        response = self._give(api_client, auth_headers_user, shared_game)

        assert response.status_code == 201
        kudos = response.get_json()
        assert kudos["message"] == "Merci !"
        assert kudos["giver"]["id"] == TEST_REGULAR_USER_ID
        assert kudos["game"]["slug"] == shared_game.slug
        me = api_client.get("/api/v1/users/me/", headers=auth_headers_gm).get_json()
        assert me["unseen_kudos"] == 1
        unseen = api_client.get("/api/v1/users/me/kudos/unseen/", headers=auth_headers_gm)
        assert [k["id"] for k in unseen.get_json()["items"]] == [kudos["id"]]

        seen = api_client.post(f"/api/v1/kudos/{kudos['id']}/seen/", headers=auth_headers_gm)
        assert seen.status_code == 204
        again = api_client.get("/api/v1/users/me/kudos/unseen/", headers=auth_headers_gm)
        assert again.get_json()["total"] == 0

    def test_refusals_carry_their_code(
        self, api_client, shared_game, auth_headers_user, auth_headers_admin, mock_discord_lookups
    ):
        stranger = self._give(api_client, auth_headers_admin, shared_game)
        assert (stranger.status_code, stranger.get_json()["code"]) == (403, "NOT_TABLEMATE")
        self._give(api_client, auth_headers_user, shared_game)
        twice = self._give(api_client, auth_headers_user, shared_game)
        assert (twice.status_code, twice.get_json()["code"]) == (409, "KUDOS_ALREADY_GIVEN")
        missing = api_client.post(
            f"/api/v1/users/{TEST_GM_USER_ID}/kudos/", json={}, headers=auth_headers_user
        )
        assert missing.status_code == 400

    def test_received_kudos_are_private_and_the_profile_shows_their_count(
        self,
        api_client,
        shared_game,
        auth_headers_user,
        auth_headers_gm,
        auth_headers_admin,
        mock_discord_lookups,
    ):
        kudos = self._give(api_client, auth_headers_user, shared_game).get_json()
        received = f"/api/v1/users/{TEST_GM_USER_ID}/kudos/"

        mine = api_client.get(f"{received}?sort=game", headers=auth_headers_gm).get_json()
        assert [k["id"] for k in mine["items"]] == [kudos["id"]]
        assert mine["items"][0]["receiver"]["id"] == TEST_GM_USER_ID
        not_theirs = api_client.get(received, headers=auth_headers_user)
        assert (not_theirs.status_code, not_theirs.get_json()["code"]) == (403, "KUDOS_PRIVATE")
        moderator = api_client.get(received, headers=auth_headers_admin)
        assert moderator.get_json()["total"] == 1
        unknown = api_client.get(f"{received}?sort=nope", headers=auth_headers_gm)
        assert (unknown.status_code, unknown.get_json()["code"]) == (400, "INVALID_SORT")
        profile = api_client.get(
            f"/api/v1/users/{TEST_GM_USER_ID}/profile/", headers=auth_headers_user
        ).get_json()
        assert profile["kudos"] == {"count": 1}

    def test_the_giver_lists_what_they_sent_never_whether_it_was_reported(
        self,
        api_client,
        shared_game,
        auth_headers_user,
        auth_headers_gm,
        mock_discord_lookups,
    ):
        kudos = self._give(api_client, auth_headers_user, shared_game).get_json()
        api_client.post(f"/api/v1/kudos/{kudos['id']}/report/", json={}, headers=auth_headers_gm)

        sent = api_client.get(
            "/api/v1/users/me/kudos/sent/?sort=member", headers=auth_headers_user
        ).get_json()

        assert [(k["id"], k["reported"]) for k in sent["items"]] == [(kudos["id"], False)]
        assert sent["items"][0]["receiver"]["id"] == TEST_GM_USER_ID
        empty = api_client.get("/api/v1/users/me/kudos/sent/", headers=auth_headers_gm)
        assert empty.get_json()["total"] == 0

    def test_the_giver_rewrites_and_withdraws_it(
        self, api_client, shared_game, auth_headers_user, auth_headers_gm, mock_discord_lookups
    ):
        kudos = self._give(api_client, auth_headers_user, shared_game).get_json()
        url = f"/api/v1/kudos/{kudos['id']}/"

        rewritten = api_client.patch(url, json={"message": None}, headers=auth_headers_user)
        assert rewritten.get_json()["message"] is None
        assert api_client.delete(url, headers=auth_headers_gm).status_code == 404
        assert api_client.delete(url, headers=auth_headers_user).status_code == 204

    def test_the_receiver_reports_it(
        self,
        api_client,
        shared_game,
        auth_headers_user,
        auth_headers_gm,
        mock_discord_lookups,
        db_session,
    ):
        kudos = self._give(api_client, auth_headers_user, shared_game).get_json()

        response = api_client.post(
            f"/api/v1/kudos/{kudos['id']}/report/",
            json={"reason": "Déplacé"},
            headers=auth_headers_gm,
        )

        assert response.status_code == 200
        assert response.get_json()["reported"] is True
        task = db_session.query(Todo).order_by(Todo.id.desc()).first()
        assert (task.source, task.created_by_id) == ("report", TEST_GM_USER_ID)
        assert "Déplacé" in task.body

    def test_no_kudos_write_while_an_admin_views_as_the_member(
        self, api_client, test_app, shared_game, auth_headers_user, mock_discord_lookups
    ):
        """The kudos would read as the member's own words: every write is refused."""
        kudos = self._give(api_client, auth_headers_user, shared_game).get_json()
        act = {"sub": TEST_ADMIN_USER_ID, "name": "Admin", "username": "admin"}
        as_gm = make_jwt_token(test_app, TEST_GM_USER_ID, is_gm=True, act=act)
        as_user = make_jwt_token(test_app, TEST_REGULAR_USER_ID, act=act)
        url = f"/api/v1/kudos/{kudos['id']}/"
        writes = [
            ("post", f"/api/v1/users/{TEST_REGULAR_USER_ID}/kudos/", as_gm, {"game_id": 1}),
            ("patch", url, as_user, {"message": "Réécrit"}),
            ("delete", url, as_user, None),
            ("post", f"{url}report/", as_gm, {}),
        ]

        for method, path, token, body in writes:
            response = getattr(api_client, method)(
                path, json=body, headers={"Authorization": f"Bearer {token}"}
            )
            assert (response.status_code, response.get_json()["code"]) == (403, "VIEWING_AS")
        sent = api_client.get("/api/v1/users/me/kudos/sent/", headers=auth_headers_user)
        assert [(k["message"], k["reported"]) for k in sent.get_json()["items"]] == [
            ("Merci !", False)
        ]

"""The search endpoints: GET /search/ and /users/me/saved-searches/."""

from uuid import uuid4

from tests.factories import GameFactory


class TestQuickSearch:
    def test_public_and_shaped(self, api_client, db_session, gm_user, mock_discord_lookups):
        """Anonymous callers get the published games, with their system and GM names."""
        term = f"Quick{uuid4().hex[:6]}"
        game = GameFactory(db_session, name=f"{term} ouverte", gm_id=gm_user.id, status="open")
        GameFactory(db_session, name=f"{term} brouillon", gm_id=gm_user.id, status="draft")

        response = api_client.get(f"/api/v1/search/?q={term}")

        assert response.status_code == 200
        data = response.get_json()
        assert set(data) == {"games", "gms", "members", "systems", "events", "trophies", "help"}
        assert data["members"] == []
        assert [hit["slug"] for hit in data["games"]] == [game.slug]
        hit = data["games"][0]
        assert hit["status"] == "open"
        assert hit["gm"] == game.gm.name
        assert hit["system"] == game.system.name

    def test_the_gm_finds_their_draft(
        self, api_client, db_session, gm_user, auth_headers_gm, mock_discord_lookups
    ):
        term = f"Quick{uuid4().hex[:6]}"
        draft = GameFactory(db_session, name=f"{term} brouillon", gm_id=gm_user.id, status="draft")

        response = api_client.get(f"/api/v1/search/?q={term}", headers=auth_headers_gm)

        assert [hit["slug"] for hit in response.get_json()["games"]] == [draft.slug]


class TestSavedSearches:
    BASE = "/api/v1/users/me/saved-searches/"

    def test_requires_auth(self, api_client):
        assert api_client.get(self.BASE).status_code == 403

    def test_save_list_delete(self, api_client, db_session, auth_headers_user):
        assert api_client.get(self.BASE, headers=auth_headers_user).get_json() == []

        response = api_client.post(
            self.BASE,
            json={"name": "Mes tables", "query": "mine=player"},
            headers=auth_headers_user,
        )
        assert response.status_code == 201
        saved = response.get_json()
        assert saved["name"] == "Mes tables"
        assert api_client.get(self.BASE, headers=auth_headers_user).get_json() == [saved]

        response = api_client.delete(f"{self.BASE}{saved['id']}/", headers=auth_headers_user)
        assert response.status_code == 204
        assert api_client.get(self.BASE, headers=auth_headers_user).get_json() == []

    def test_refusals(self, api_client, db_session, auth_headers_user):
        response = api_client.post(
            self.BASE, json={"name": " ", "query": ""}, headers=auth_headers_user
        )
        assert response.status_code == 400
        assert response.get_json()["details"]["field"] == "name"

        response = api_client.delete(f"{self.BASE}nope/", headers=auth_headers_user)
        assert response.status_code == 404


class TestSavedSearchEdits:
    BASE = "/api/v1/users/me/saved-searches/"

    def test_rename_then_reorder(self, api_client, db_session, auth_headers_user):
        ids = [
            api_client.post(
                self.BASE, json={"name": name, "query": "open=on"}, headers=auth_headers_user
            ).get_json()["id"]
            for name in ("Une", "Deux")
        ]

        response = api_client.patch(
            f"{self.BASE}{ids[0]}/", json={"name": "Première"}, headers=auth_headers_user
        )
        assert response.status_code == 200
        assert response.get_json()["name"] == "Première"

        response = api_client.put(
            f"{self.BASE}order/", json={"ids": ids[::-1]}, headers=auth_headers_user
        )
        assert response.status_code == 200
        assert [item["id"] for item in response.get_json()] == ids[::-1]

        bad = api_client.put(
            f"{self.BASE}order/", json={"ids": ids[:1]}, headers=auth_headers_user
        )
        assert bad.status_code == 400
        missing = api_client.patch(
            f"{self.BASE}nope/", json={"name": "x"}, headers=auth_headers_user
        )
        assert missing.status_code == 404

"""Tests for the moderation endpoints (infractions, ``moderation.manage``)."""

import pytest

from core.models import Infraction
from tests.constants import TEST_ADMIN_USER_ID, TEST_REGULAR_USER_ID
from tests.factories import InfractionFactory, UserFactory


class TestCreate:
    """``POST /users/<id>/infractions/``."""

    def test_records_the_caller_as_moderator(self, admin_api, db_session, published_rules):
        client, headers = admin_api
        user = UserFactory(db_session)
        respect = published_rules.draft("general").articles[0]
        response = client.post(
            f"/api/v1/users/{user.id}/infractions/",
            json={
                "reason": "  Propos déplacés.  ",
                "severity": 2,
                "rule_article_id": respect.id,
                "message_link": "https://discord.com/channels/1/2/3",
                "admin_id": user.id,
            },
            headers=headers,
        )
        assert response.status_code == 201
        body = response.get_json()
        assert body["reason"] == "Propos déplacés."
        assert body["severity"] == 2
        assert body["user"]["id"] == user.id
        assert body["admin"]["id"] == TEST_ADMIN_USER_ID
        assert set(body["user"]) == {"id", "name", "avatar"}
        assert body["rule_article"] is None
        assert body["cited_article"] == {
            "id": respect.id,
            "document": "general",
            "label": "Article 1",
            "emoji": "🤝",
            "title": "Respect",
            "version": 1,
            "breach": None,
        }

    def test_an_article_out_of_force_is_refused(self, admin_api, db_session, published_rules):
        client, headers = admin_api
        user = UserFactory(db_session)
        response = client.post(
            f"/api/v1/users/{user.id}/infractions/",
            json={"reason": "x", "rule_article_id": 999999},
            headers=headers,
        )
        assert response.status_code == 400
        assert response.get_json()["details"]["field"] == "rule_article_id"

    def test_a_breach_is_named_and_the_next_sanction_planned(
        self, admin_api, db_session, published_rules
    ):
        client, headers = admin_api
        user = UserFactory(db_session)
        respect = published_rules.draft("general").articles[0]
        steps = [{"level": "warning"}, {"level": "role", "detail": "+ avertissement"}]
        published_rules.update(respect.id, {"breaches": [{"label": "Absence", "steps": steps}]})
        published_rules.publish("general", None)
        absence = respect.breaches[0]["id"]
        plan_url = f"/api/v1/users/{user.id}/sanction-plan/"
        query = {"article_id": respect.id, "breach_id": absence}

        first = client.get(plan_url, query_string=query, headers=headers).get_json()
        assert first == {
            "occurrence": 1,
            "sanction": {"level": "warning", "name": "Avertissement"},
            "warnings": 0,
        }
        created = client.post(
            f"/api/v1/users/{user.id}/infractions/",
            json={
                "reason": "Absent",
                "severity": 2,
                "rule_article_id": respect.id,
                "rule_breach_id": absence,
            },
            headers=headers,
        ).get_json()
        assert created["cited_article"]["breach"] == {"id": absence, "label": "Absence"}
        second = client.get(plan_url, query_string=query, headers=headers).get_json()
        assert second == {
            "occurrence": 2,
            "sanction": {"level": "role", "name": "Retrait du rôle Joueur·euses + avertissement"},
            "warnings": 1,
        }
        unknown = client.get(
            plan_url, query_string={**query, "breach_id": "nope"}, headers=headers
        )
        assert unknown.status_code == 400
        assert unknown.get_json()["details"]["field"] == "rule_breach_id"

    def test_the_plan_needs_moderation_manage(self, api_client, player_headers):
        response = api_client.get(
            f"/api/v1/users/{TEST_REGULAR_USER_ID}/sanction-plan/", headers=player_headers
        )
        assert response.status_code == 403

    def test_defaults_to_a_reminder_issued_now(self, admin_api, db_session):
        client, headers = admin_api
        user = UserFactory(db_session)
        body = client.post(
            f"/api/v1/users/{user.id}/infractions/", json={"reason": "Rappel"}, headers=headers
        ).get_json()
        assert body["severity"] == 1
        assert body["message_link"] is None
        assert body["created_at"]

    def test_backfilled_date_is_paris_wall_clock(self, admin_api, db_session):
        client, headers = admin_api
        user = UserFactory(db_session)
        body = client.post(
            f"/api/v1/users/{user.id}/infractions/",
            json={"reason": "Historique", "created_at": "2025-07-01T20:00:00"},
            headers=headers,
        ).get_json()
        assert body["created_at"] == "2025-07-01T18:00:00+00:00"

    @pytest.mark.parametrize(
        "payload",
        [
            {"reason": "   "},
            {"reason": "x", "severity": 7},
            {"reason": "x", "message_link": "pas un lien"},
            {"severity": 1},
        ],
    )
    def test_invalid_body(self, admin_api, db_session, payload):
        client, headers = admin_api
        user = UserFactory(db_session)
        response = client.post(
            f"/api/v1/users/{user.id}/infractions/", json=payload, headers=headers
        )
        assert response.status_code == 400

    def test_unknown_user(self, admin_api):
        client, headers = admin_api
        response = client.post(
            "/api/v1/users/no-such-user/infractions/", json={"reason": "x"}, headers=headers
        )
        assert response.status_code == 404

    def test_requires_permission(self, api_client, player_headers):
        response = api_client.post(
            f"/api/v1/users/{TEST_REGULAR_USER_ID}/infractions/",
            json={"reason": "x"},
            headers=player_headers,
        )
        assert response.status_code == 403
        assert response.get_json()["details"]["permission"] == "moderation.manage"


class TestReadUpdateDelete:
    """``/infractions/``, ``/infractions/<id>/`` and ``/users/<id>/infractions/``."""

    def test_list_filters_by_severity(self, admin_api, db_session):
        client, headers = admin_api
        warning = InfractionFactory(db_session, severity=2, reason="Filtre gravité unique")
        InfractionFactory(db_session, severity=0, reason="Filtre gravité unique")
        response = client.get(
            "/api/v1/infractions/?severity=2&search=Filtre gravité unique", headers=headers
        )
        assert response.status_code == 200
        body = response.get_json()
        assert [i["id"] for i in body["items"]] == [warning.id]
        assert body["total"] == 1

    def test_list_for_user(self, admin_api, db_session):
        client, headers = admin_api
        infraction = InfractionFactory(db_session)
        response = client.get(f"/api/v1/users/{infraction.user_id}/infractions/", headers=headers)
        assert [i["id"] for i in response.get_json()] == [infraction.id]

    def test_list_for_unknown_user(self, admin_api):
        client, headers = admin_api
        response = client.get("/api/v1/users/no-such-user/infractions/", headers=headers)
        assert response.status_code == 404

    def test_get(self, admin_api, db_session):
        client, headers = admin_api
        infraction = InfractionFactory(db_session, rule_article="Art. 4 (Mee6)")
        response = client.get(f"/api/v1/infractions/{infraction.id}/", headers=headers)
        assert response.status_code == 200
        body = response.get_json()
        assert body["admin"] is None
        assert (body["rule_article"], body["cited_article"]) == ("Art. 4 (Mee6)", None)

    def test_partial_update(self, admin_api, db_session):
        client, headers = admin_api
        infraction = InfractionFactory(db_session, severity=1, reason="Avant")
        response = client.patch(
            f"/api/v1/infractions/{infraction.id}/",
            json={"severity": 2, "message_link": ""},
            headers=headers,
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body["severity"] == 2
        assert body["reason"] == "Avant"

    def test_update_cannot_move_it_to_someone_else(self, admin_api, db_session):
        client, headers = admin_api
        infraction = InfractionFactory(db_session)
        other = UserFactory(db_session)
        client.patch(
            f"/api/v1/infractions/{infraction.id}/", json={"user_id": other.id}, headers=headers
        )
        db_session.refresh(infraction)
        assert infraction.user_id != other.id

    def test_delete(self, admin_api, db_session):
        client, headers = admin_api
        infraction = InfractionFactory(db_session)
        response = client.delete(f"/api/v1/infractions/{infraction.id}/", headers=headers)
        assert response.status_code == 204
        assert db_session.get(Infraction, infraction.id) is None

    def test_missing(self, admin_api):
        client, headers = admin_api
        assert client.get("/api/v1/infractions/999999/", headers=headers).status_code == 404
        assert client.delete("/api/v1/infractions/999999/", headers=headers).status_code == 404


def test_the_infractions_of_a_deleted_member_stay_readable(admin_api, db_session):
    client, headers = admin_api
    gone = "222222222222222222"
    infraction = InfractionFactory(db_session, user_id=gone, reason="Conservée")
    db_session.commit()
    expected = {"id": gone, "name": f"Ancien membre ({gone})"}

    for url in (
        f"/api/v1/infractions/{infraction.id}/",
        f"/api/v1/infractions/?search={gone}",
        f"/api/v1/users/{gone}/infractions/",
    ):
        body = client.get(url, headers=headers).get_json()
        row = body["items"][0] if "items" in body else body[0] if isinstance(body, list) else body
        assert {k: row["user"][k] for k in expected} == expected, url

    # No account, no infraction: unknown; and nothing new against a deleted account.
    assert (
        client.get("/api/v1/users/333333333333333333/infractions/", headers=headers).status_code
        == 404
    )
    response = client.post(
        f"/api/v1/users/{gone}/infractions/", json={"reason": "x"}, headers=headers
    )
    assert response.status_code == 404


class TestModerationPosts:
    """An infraction linked to its task and its post (``/users/<id>/moderation-posts/``)."""

    POST = "910000000000000001"

    @pytest.fixture
    def task(self, db_session):
        from core.models import Todo

        db_session.query(Todo).delete()
        member = UserFactory(db_session, name="Loup")
        todo = Todo(
            title="Insulte",
            source="message",
            origin_author_id=member.id,
            links=[{"kind": "moderation", "url": f"https://discord.com/channels/1/{self.POST}"}],
        )
        db_session.add(todo)
        db_session.flush()
        return todo

    def test_the_member_s_posts_are_offered(self, admin_api, task):
        client, headers = admin_api
        response = client.get(
            f"/api/v1/users/{task.origin_author_id}/moderation-posts/", headers=headers
        )
        assert response.status_code == 200
        assert response.get_json() == [
            {
                "id": self.POST,
                "name": "Insulte",
                "archived": False,
                "todo": {"id": task.id, "title": "Insulte"},
                "about_member": True,
            }
        ]

    def test_the_list_needs_moderation_manage(self, api_client, player_headers):
        response = api_client.get(
            f"/api/v1/users/{TEST_REGULAR_USER_ID}/moderation-posts/", headers=player_headers
        )
        assert response.status_code == 403

    def test_an_infraction_from_a_task_and_the_task_showing_it(self, admin_api, task):
        client, headers = admin_api
        todo_json = client.get(f"/api/v1/todos/{task.id}/", headers=headers).get_json()
        assert todo_json["sanction_url"] == (
            f"/admin/infractions/user/{task.origin_author_id}?tache={task.id}"
        )

        response = client.post(
            f"/api/v1/users/{task.origin_author_id}/infractions/",
            json={"reason": "Propos", "todo_id": task.id, "message_link": None},
            headers=headers,
        )
        assert response.status_code == 201
        body = response.get_json()
        assert body["todo"] == {"id": task.id, "title": "Insulte"}
        assert body["moderation_post_id"] == self.POST
        assert body["message_link"].endswith(f"/{self.POST}")

        todo_json = client.get(f"/api/v1/todos/{task.id}/", headers=headers).get_json()
        assert todo_json["infractions"] == [{"id": body["id"], "severity": 1}]

    def test_a_post_id_must_be_digits(self, admin_api, task):
        client, headers = admin_api
        response = client.post(
            f"/api/v1/users/{task.origin_author_id}/infractions/",
            json={"reason": "Propos", "moderation_post_id": "abc"},
            headers=headers,
        )
        assert response.status_code == 400

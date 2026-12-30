"""The admins' projects endpoints: /projects/… and /project-kinds/…"""

import pytest

from core.models import Project, ProjectKind, User
from core.services.project import ProjectService
from tests.api.conftest import make_jwt_token
from tests.constants import TEST_ADMIN_USER_ID, TEST_GM_USER_ID
from tests.factories import UserFactory

API = "/api/v1/"
FORUM = "910000000000000001"


@pytest.fixture
def api(admin_api, db_session, test_app, monkeypatch):
    """Call the API as the admin, with a forum, no project and one type."""
    monkeypatch.setitem(test_app.config, "PROJECTS_FORUM_ID", FORUM)
    monkeypatch.setitem(test_app.config, "DISCORD_GUILD_ID", "910000000000000009")
    # A forum stored in the settings (the dev database's) would outrank the configuration.
    monkeypatch.setattr(
        ProjectService, "forum_id", staticmethod(lambda: test_app.config.get("PROJECTS_FORUM_ID"))
    )
    db_session.query(Project).delete()
    db_session.query(ProjectKind).delete()
    db_session.get(User, TEST_ADMIN_USER_ID).admin_seen = True
    db_session.flush()
    client, headers = admin_api

    def call(method, path="", expected=200, **kwargs):
        response = client.open(API + path, method=method, headers=headers, **kwargs)
        assert response.status_code == expected, response.get_json()
        return response.get_json()

    return call


@pytest.fixture
def kind(api):
    return api("POST", "project-kinds/", expected=201, json={"name": "Événement"})


@pytest.fixture
def project(api, kind):
    body = {"title": "Convention", "kind_id": kind["id"], "lead_id": TEST_ADMIN_USER_ID}
    return api("POST", "projects/", expected=201, json=body)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "projects/"),
        ("POST", "projects/"),
        ("GET", "projects/counts/"),
        ("GET", "projects/stats/"),
        ("GET", "projects/admins/"),
        ("GET", "projects/1/"),
        ("PATCH", "projects/1/"),
        ("POST", "projects/1/finish/"),
        ("POST", "projects/1/drop/"),
        ("POST", "projects/1/reopen/"),
        ("PUT", "projects/1/interest/"),
        ("POST", "projects/1/validations/"),
        ("PUT", "projects/1/validations/1/answer/"),
        ("POST", "projects/1/validations/1/close/"),
        ("PUT", "projects/1/validations/1/conclusion/"),
        ("POST", "projects/1/hold/"),
        ("POST", "projects/1/resume/"),
        ("POST", "projects/1/inform/"),
        ("GET", "project-kinds/"),
        ("POST", "project-kinds/"),
        ("PATCH", "project-kinds/1/"),
        ("DELETE", "project-kinds/1/"),
    ],
)
def test_admins_only(api_client, player_headers, method, path):
    refused = api_client.open(API + path, method=method, headers=player_headers, json={})
    assert (refused.status_code, refused.get_json()["code"]) == (403, "ADMIN_REQUIRED")
    assert api_client.open(API + path, method=method, json={}).status_code == 403


def test_no_write_while_viewing_as_someone(
    test_app, api_client, db_session, mock_discord_lookups, admin_user
):
    token = make_jwt_token(test_app, TEST_ADMIN_USER_ID, is_admin=True, act=TEST_GM_USER_ID)
    refused = api_client.post(
        API + "projects/", json={"title": "x"}, headers={"Authorization": f"Bearer {token}"}
    )
    assert (refused.status_code, refused.get_json()["code"]) == (403, "VIEWING_AS")


def test_created_then_listed(api, project, kind):
    assert (project["status"], project["kind"], project["idle_days"]) == ("active", kind, 21)
    assert project["lead"]["id"] == TEST_ADMIN_USER_ID
    assert set(project["lead"]) == {"id", "name", "avatar"}
    assert (project["post_url"], project["interested"], project["tasks"]) == (None, [], [])
    assert (project["last_message_at"], project["validations"]) == (None, [])
    assert [entry["action"] for entry in project["log"]] == ["created"]

    listed = api("GET", "projects/")
    assert (listed["total"], listed["items"]) == (1, [project])
    assert api("GET", f"projects/{project['id']}/") == project
    assert api("GET", "projects/?view=mine")["total"] == 1
    assert api("GET", f"projects/?kind={kind['id']}")["total"] == 1
    assert api("GET", "projects/?search=conv")["total"] == 1
    assert api("GET", "projects/counts/") == {
        "open": 1,
        "mine": 1,
        "to_answer": 0,
        "waiting": 0,
        "closed": 0,
        "forum_set": True,
    }
    assert [admin["id"] for admin in api("GET", "projects/admins/")] == [TEST_ADMIN_USER_ID]


def test_an_unknown_view(api):
    assert api("GET", "projects/?view=all", expected=400)["details"]["field"] == "view"


def test_changed_followed_ended_reopened(api, project):
    path = f"projects/{project['id']}/"

    changed = api("PATCH", path, json={"title": "Convention 27", "status": "done"})
    assert (changed["title"], changed["status"], changed["due_on"]) == (
        "Convention 27",
        "active",
        None,
    )
    dated = api("PATCH", path, json={"due_on": "2027-04-12"})
    assert dated["due_on"] == "2027-04-12"

    followed = api("PUT", path + "interest/", json={"interested": True})
    assert [person["id"] for person in followed["interested"]] == [TEST_ADMIN_USER_ID]

    assert (
        api("POST", path + "drop/", expected=400, json={"note": ""})["details"]["field"] == "note"
    )
    ended = api("POST", path + "finish/", json={"note": "Fait."})
    assert (ended["status"], ended["end_note"]) == ("done", "Fait.")
    assert api("PATCH", path, expected=409, json={"title": "x"})["code"] == "PROJECT_CLOSED"

    assert api("POST", path + "reopen/")["status"] == "active"


def test_a_post_brought_in_twice(api, kind):
    body = {"title": "Ancien", "kind_id": kind["id"], "post": "910000000000000123"}
    first = api("POST", "projects/", expected=201, json=body)

    refused = api("POST", "projects/", expected=409, json=body)

    assert (refused["code"], refused["details"]) == ("PROJECT_POST_KNOWN", {"id": first["id"]})


def test_no_project_without_a_forum(api, kind, test_app, monkeypatch):
    monkeypatch.setitem(test_app.config, "PROJECTS_FORUM_ID", None)

    refused = api("POST", "projects/", expected=409, json={"title": "x", "kind_id": kind["id"]})

    assert refused["code"] == "PROJECT_NO_FORUM"
    assert api("GET", "projects/counts/")["forum_set"] is False


def test_kinds_listed_renamed_deleted(api, kind, project):
    assert api("GET", "project-kinds/") == [kind]
    path = f"project-kinds/{kind['id']}/"

    assert api("PATCH", path, json={"name": "Événements"})["name"] == "Événements"
    assert api("DELETE", path, expected=409)["code"] == "PROJECT_KIND_USED"

    other = api("POST", "project-kinds/", expected=201, json={"name": "Outil"})
    api("DELETE", f"project-kinds/{other['id']}/", expected=204)
    taken = api("POST", "project-kinds/", expected=400, json={"name": "événements"})
    assert taken["code"] == "PROJECT_KIND_TAKEN"


def test_its_tasks_with_their_day_and_finished_with_it(api, project):
    body = {"title": "Salle", "due_on": "2027-03-01", "project_id": project["id"]}
    api("POST", "todos/", expected=201, json=body)
    path = f"projects/{project['id']}/"

    (task,) = api("GET", path)["tasks"]
    assert (task["title"], task["due_on"], task["status"], task["done_at"]) == (
        "Salle",
        "2027-03-01",
        "unassigned",
        None,
    )

    ended = api("POST", path + "finish/", json={"finish_tasks": True})
    (task,) = ended["tasks"]
    assert (task["status"], task["done_by"]["id"]) == ("done", TEST_ADMIN_USER_ID)
    assert task["done_at"] is not None


def test_a_task_due_after_its_deadline_moves_it_if_asked(api, project):
    path = f"projects/{project['id']}/"
    api("PATCH", path, json={"due_on": "2027-03-01"})
    body = {"title": "Salle", "due_on": "2027-03-05", "project_id": project["id"]}

    refused = api("POST", "todos/", expected=409, json=body)
    assert (refused["code"], refused["details"]["due_on"]) == ("TASK_AFTER_DEADLINE", "2027-03-01")
    todo = api("POST", "todos/", expected=201, json={**body, "move_deadline": True})
    assert api("GET", path)["due_on"] == "2027-03-05"

    later = {"due_on": "2027-03-09"}
    assert api("PATCH", f"todos/{todo['id']}/", expected=409, json=later)["code"] == (
        "TASK_AFTER_DEADLINE"
    )
    api("PATCH", f"todos/{todo['id']}/", json={**later, "move_deadline": True})
    refused = api("PATCH", path, expected=409, json={"due_on": "2027-03-01"})
    assert (refused["code"], refused["details"]) == (
        "PROJECT_DEADLINE_BEFORE_TASK",
        {"due_on": "2027-03-09", "title": "Salle"},
    )


def test_a_validation_asked_answered_closed(api, project, monkeypatch):
    # Counted with two thirds, and not closed by the first answer whoever the admins seen are.
    monkeypatch.setattr(
        "core.services.setting.SettingsService.get_decision_majority", lambda self: "two_thirds"
    )
    monkeypatch.setattr(
        "core.services.setting.SettingsService.is_decision_closed_early", lambda self: False
    )
    path = f"projects/{project['id']}/validations/"
    body = {"kind": "validation", "recap": "Le 12 avril ?", "due_on": "2099-04-01"}

    (validation,) = api("POST", path, expected=201, json=body)["validations"]
    assert (validation["kind"], validation["recap"], validation["closed_at"]) == (
        "validation",
        "Le 12 avril ?",
        None,
    )
    assert validation["answers"] == []
    assert api("POST", path, expected=409, json=body)["code"] == "PROJECT_VALIDATION_OPEN"
    assert api("GET", "projects/?view=to_answer")["total"] == 1

    answering = f"{path}{validation['id']}/answer/"
    refused = api("PUT", answering, expected=400, json={"choice": "objection"})
    assert refused["code"] == "PROJECT_OBJECTION_REASON"
    answer = {"choice": "objection", "comment": "Trop tôt."}
    answered = api("PUT", answering, json=answer)["validations"][0]
    assert [(a["user"]["id"], a["choice"], a["comment"]) for a in answered["answers"]] == [
        (TEST_ADMIN_USER_ID, "objection", "Trop tôt.")
    ]
    assert api("GET", "projects/counts/")["to_answer"] == 0

    closing = f"{path}{validation['id']}/close/"
    project_now = api("POST", closing, json={})
    closed = project_now["validations"][0]
    assert (closed["outcome"], closed["conclusion"], closed["closed_by"]["id"]) == (
        "no_quorum",  # one objection: under the 3 votes needed
        None,
        TEST_ADMIN_USER_ID,
    )
    assert project_now["frame_id"] is None
    concluding = f"{path}{validation['id']}/conclusion/"
    assert api("PUT", concluding, expected=400, json={})["details"]["field"] == "conclusion"
    concluded = api("PUT", concluding, json={"conclusion": "Reporté."})["validations"][0]
    assert concluded["conclusion"] == "Reporté."
    again = api("PUT", concluding, expected=409, json={"conclusion": "Encore."})
    assert again["code"] == "PROJECT_NOT_CONCLUDABLE"
    assert api("POST", f"projects/999999/validations/{validation['id']}/close/", expected=404)


def test_an_info_is_no_request(api, project):
    path = f"projects/{project['id']}/validations/"
    body = {"kind": "info", "recap": "La salle est réservée."}

    assert api("POST", path, expected=400, json=body)["details"]["field"] == "kind"


def test_put_on_hold_resumed_and_informed(api, project):
    path = f"projects/{project['id']}/"

    assert api("POST", path + "hold/", expected=400, json={})["details"]["field"] == "note"
    held = api("POST", path + "hold/", json={"note": "Budget"})
    assert (held["status"], held["waiting_for"]) == ("paused", "Budget")
    assert api("GET", "projects/?view=waiting")["total"] == 1
    assert api("GET", "projects/counts/")["waiting"] == 1
    assert api("POST", path + "hold/", expected=409, json={"note": "x"})["code"] == (
        "PROJECT_ON_HOLD"
    )

    informed = api("POST", path + "inform/", json={"note": "Devis reçu."})
    assert (informed["log"][-1]["action"], informed["log"][-1]["detail"]) == (
        "informed",
        "Devis reçu.",
    )

    resumed = api("POST", path + "resume/")
    assert (resumed["status"], resumed["waiting_for"]) == ("active", None)
    assert api("POST", path + "resume/", expected=409)["code"] == "PROJECT_NOT_ON_HOLD"


def test_a_validation_is_closed_by_the_lead(api, kind, db_session):
    lead = UserFactory(db_session, name="Lead")
    lead.admin_seen = True
    db_session.flush()
    body = {"title": "Autre", "kind_id": kind["id"], "lead_id": lead.id}
    made = api("POST", "projects/", expected=201, json=body)
    path = f"projects/{made['id']}/validations/"
    (validation,) = api(
        "POST",
        path,
        expected=201,
        json={"kind": "consultation", "recap": "Ok ?", "due_on": "2099-01-01"},
    )["validations"]

    refused = api(
        "POST", f"{path}{validation['id']}/close/", expected=403, json={"conclusion": "Non."}
    )

    assert refused["code"] == "PROJECT_NOT_LEAD"


def test_a_task_made_for_a_project(api, project):
    body = {"title": "Demander le devis", "project_id": project["id"]}
    todo = api("POST", "todos/", expected=201, json=body)

    assert {"kind": "project", "url": f"/admin/projets/?projet={project['id']}"} in todo["links"]
    shown = api("GET", f"projects/{project['id']}/")
    assert shown["tasks"] == [
        {
            "id": todo["id"],
            "title": "Demander le devis",
            "after": [],
            "blocked": False,
            "status": "unassigned",
            "due_on": None,
            "assignee": None,
            "done_by": None,
            "done_at": None,
        }
    ]
    assert shown["log"][-1]["action"] == "task_added"
    api("POST", "todos/", expected=404, json={"title": "x", "project_id": project["id"] + 1000})


def test_a_project_task_kept_out_of_the_channel(api, project):
    body = {"title": "Devis", "project_id": project["id"], "in_channel": False}
    todo = api("POST", "todos/", expected=201, json=body)
    assert todo["in_channel"] is False

    posted = api("PATCH", f"todos/{todo['id']}/", json={"in_channel": True})
    assert (posted["in_channel"], posted["log"][-1]["action"]) == (True, "posted")
    assert api("POST", "todos/", expected=201, json={"title": "x", "in_channel": False})[
        "in_channel"
    ]


def test_a_project_task_waiting_on_others(api, project):
    devis = api(
        "POST", "todos/", expected=201, json={"title": "Devis", "project_id": project["id"]}
    )
    body = {"title": "Affiche", "project_id": project["id"], "after": [devis["id"]]}
    affiche = api("POST", "todos/", expected=201, json=body)
    assert affiche["after"] == [{"id": devis["id"], "title": "Devis", "done": False}]
    assert (affiche["blocked"], affiche["project_id"]) == (True, project["id"])

    card = api("GET", f"projects/{project['id']}/")
    shown = {task["id"]: (task["after"], task["blocked"]) for task in card["tasks"]}
    assert shown[affiche["id"]] == ([devis["id"]], True)
    refused = api("POST", f"todos/{affiche['id']}/finish/", expected=409)
    assert (refused["code"], refused["details"]["titles"]) == ("TODO_BLOCKED", ["Devis"])
    circle = api("PATCH", f"todos/{devis['id']}/", expected=400, json={"after": [affiche["id"]]})
    assert circle["code"] == "TODO_DEPENDENCY_CYCLE"

    freed = api("PATCH", f"todos/{affiche['id']}/", json={"after": []})
    assert (freed["after"], freed["blocked"]) == ([], False)


def test_the_statistics_of_a_year(api, project):
    figures = api("GET", "projects/stats/")

    assert figures["years"][0] == figures["year"]
    assert figures["total"]["opened"] == 1
    assert figures["kinds"][0]["kind"]["name"] == "Événement"
    assert figures["kinds"][0]["opened"] == 1
    error = api("GET", "projects/stats/?year=1999", expected=400)
    assert error["details"]["field"] == "year"

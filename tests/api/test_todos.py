"""The admins' todo endpoints: /todos/…"""

from base64 import b64decode
from datetime import timedelta
from unittest.mock import patch

import pytest

from config.settings import Settings
from core.models import Media, System, Todo, TodoPicture, TodoReplySetting
from core.services.todo import TodoDraft, TodoOrigin, TodoService
from core.utils.todo_message import today
from tests.api.conftest import make_jwt_token
from tests.constants import TEST_ADMIN_USER_ID, TEST_GM_USER_ID

TODOS = "/api/v1/todos/"
PNG = b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJg"
    "gg=="
)


@pytest.fixture
def api(admin_api, db_session):
    """Call the API as the admin, on an empty todo."""
    db_session.query(Todo).delete()
    db_session.query(TodoReplySetting).delete()
    client, headers = admin_api

    def call(method, path="", expected=200, **kwargs):
        response = client.open(TODOS + path, method=method, headers=headers, **kwargs)
        assert response.status_code == expected, response.get_json()
        return response.get_json()

    return call


@pytest.fixture
def todo(api):
    due = (today() + timedelta(days=2)).isoformat()
    body = {"title": "Archiver les salons", "due_on": due, "steps": ["Lister"]}
    return api("POST", expected=201, json=body)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", ""),
        ("POST", ""),
        ("GET", "counts/"),
        ("GET", "1/"),
        ("PATCH", "1/"),
        ("GET", "reply/"),
        ("PUT", "reply/"),
        ("POST", "1/take/"),
        ("POST", "1/release/"),
        ("POST", "1/finish/"),
        ("POST", "1/reopen/"),
        ("POST", "1/comments/"),
        ("POST", "1/steps/"),
        ("POST", "1/system/"),
        ("POST", "1/gm-role/"),
        ("GET", "1/pictures/"),
        ("POST", "1/pictures/1/media/"),
        ("PATCH", "1/steps/1/"),
        ("DELETE", "1/steps/1/"),
    ],
)
def test_admins_only(api_client, player_headers, method, path):
    refused = api_client.open(TODOS + path, method=method, headers=player_headers, json={})
    assert (refused.status_code, refused.get_json()["code"]) == (403, "ADMIN_REQUIRED")
    assert api_client.open(TODOS + path, method=method, json={}).status_code == 403


def test_no_write_while_viewing_as_someone(
    test_app, api_client, db_session, mock_discord_lookups, admin_user
):
    token = make_jwt_token(test_app, TEST_ADMIN_USER_ID, is_admin=True, act=TEST_GM_USER_ID)
    refused = api_client.post(
        TODOS, json={"title": "x"}, headers={"Authorization": f"Bearer {token}"}
    )
    assert (refused.status_code, refused.get_json()["code"]) == (403, "VIEWING_AS")


def test_created_then_listed(api, todo):
    assert (todo["status"], todo["source"], todo["assignee"]) == ("unassigned", "manual", None)
    assert todo["created_by"]["id"] == TEST_ADMIN_USER_ID
    assert set(todo["created_by"]) == {"id", "name", "avatar"}
    assert [(step["label"], step["done"]) for step in todo["steps"]] == [("Lister", False)]
    assert [entry["action"] for entry in todo["log"]] == ["created"]

    listed = api("GET")
    assert (listed["total"], listed["items"]) == (1, [todo])
    assert api("GET", f"{todo['id']}/") == todo
    assert api("GET", "?view=mine")["items"] == []
    assert api("GET", "?search=salons")["total"] == 1
    counts = api("GET", "counts/")
    assert counts == {
        "open": 1,
        "unassigned": 1,
        "mine": 0,
        "reports": 0,
        "done": 0,
        "finishers": [],
    }


def test_told_that_its_system_exists(api, todo, db_session):
    db_session.get(Todo, todo["id"]).button = {
        "label": "Créer",
        "url": "/admin/systems/new?tache={tache}",
    }
    path = f"{todo['id']}/"
    asked = api("GET", path)
    assert asked["button"] == {"label": "Créer", "url": f"/admin/systems/new?tache={todo['id']}"}
    assert asked["asked_system"] == {"name": None, "reference_url": None}
    system = db_session.query(System).first()
    told = api("POST", f"{path}system/", json={"system_id": system.id})
    assert (told["button"], told["asked_system"]) == (None, None)
    assert api("POST", f"{path}system/", 409, json={"system_id": system.id})["code"] == (
        "TODO_NO_SYSTEM"
    )


def test_its_pictures(api, todo, db_session, tmp_path):
    saved = db_session.get(Todo, todo["id"])
    saved.pictures = [
        TodoPicture(name="a.png", url="https://a.fr", content=PNG, preview=b"x"),
        TodoPicture(name="b.png", url="https://b.fr"),  # not copied yet
    ]
    db_session.flush()
    (picture,) = api("GET", f"{todo['id']}/pictures/")
    assert (picture["name"], picture["preview"]) == ("a.png", "data:image/webp;base64,eA==")
    with patch.object(Settings, "MEDIA_ROOT", str(tmp_path)):
        kept = api("POST", f"{todo['id']}/pictures/{picture['id']}/media/", 201)
        api("POST", f"{todo['id']}/pictures/0/media/", 404)
    media = db_session.get(Media, kept["media_id"])
    assert (media.original_name, media.is_decorative) == ("a.png", True)
    assert (tmp_path / media.path).exists()


def test_its_life(api, todo):
    path = f"{todo['id']}/"
    changed = api("PATCH", path, json={"due_on": None})
    assert (changed["due_on"], changed["title"]) == (None, "Archiver les salons")
    assert api("POST", f"{path}take/")["status"] == "taken"
    assert api("POST", f"{path}release/")["status"] == "unassigned"
    commented = api("POST", f"{path}comments/", 201, json={"message": "Vu"})
    assert (commented["log"][-1]["action"], commented["log"][-1]["detail"]) == ("commented", "Vu")
    added = api("POST", f"{path}steps/", 201, json={"label": "Trier"})
    step = f"{path}steps/{added['steps'][1]['id']}/"
    assert api("PATCH", step, json={"done": True})["steps"][1]["done"] is True
    assert api("PATCH", step, json={"label": " Trier tout "})["steps"][1]["label"] == "Trier tout"
    assert (
        api("PATCH", step, 400, json={"done": False, "label": "x"})["code"] == "VALIDATION_ERROR"
    )
    api("PATCH", step, 400, json={})
    assert len(api("DELETE", step)["steps"]) == 1

    refused = api("POST", f"{path}finish/", 409)
    assert (refused["code"], refused["details"]) == ("TODO_STEPS_LEFT", {"count": 1})
    done = api("POST", f"{path}finish/", json={"force": True})
    assert (done["status"], done["done_by"]["id"]) == ("done", TEST_ADMIN_USER_ID)
    assert api("GET", f"?view=done&done_by={TEST_ADMIN_USER_ID}")["items"] == [done]
    assert api("GET", "counts/")["finishers"][0]["count"] == 1
    assert api("POST", f"{path}take/", 409)["code"] == "TODO_DONE"
    assert api("POST", f"{path}reopen/")["status"] == "taken"


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "?view=other", None),
        ("GET", "?source=other", None),
        ("POST", "", {}),
        ("POST", "", {"title": " "}),
        ("POST", "", {"title": "x", "due_on": "demain"}),
    ],
)
def test_bad_requests(api, method, path, body):
    assert api(method, path, 400, json=body)["code"] == "VALIDATION_ERROR"


def test_ones_usual_reply(api):
    club = {"text": None, "gif_url": None, "gif": "/static/img/todo-done.gif"}
    assert api("GET", "reply/") == club
    mine = {"text": "Et voilà", "gif_url": "https://exemple.org/a.gif"}
    assert api("PUT", "reply/", json=mine) == {**mine, "gif": mine["gif_url"]}
    assert api("GET", "reply/")["text"] == "Et voilà"
    refused = api("PUT", "reply/", 400, json={"text": None, "gif_url": "http://x.org/a.gif"})
    assert refused["details"]["field"] == "gif_url"


def test_a_members_message_is_answered_when_finished(api, db_session):
    origin = TodoOrigin("900000000000000030", "900000000000000031", "Loup")
    made = TodoService().create(TodoDraft("x", origin=origin), TEST_ADMIN_USER_ID)
    todo = api("GET", f"{made.id}/")
    assert (todo["source"], todo["origin_author"], todo["can_reply"]) == ("message", "Loup", True)

    done = api("POST", f"{made.id}/finish/", json={"reply": {"text": "Fait", "gif": False}})

    assert done["can_reply"] is False
    assert [entry["action"] for entry in done["log"]][-2:] == ["replied", "finished"]
    assert made.reply == {"text": "Fait", "gif": None}


def test_an_unknown_task(api):
    assert api("GET", "0/", 404)["code"] == "NOT_FOUND"


def test_the_list_costs_the_same_whatever_its_length(api, todo, count_queries):
    with count_queries() as one:
        api("GET")
    for index in range(4):
        api("POST", expected=201, json={"title": f"t{index}", "steps": ["a", "b"]})
    with count_queries() as five:
        api("GET")
    assert len(five) == len(one)


def test_give_the_gm_role_a_task_asks_for(api, todo, db_session, regular_user):
    assert todo["asks_gm_role"] is False
    assert api("POST", f"{todo['id']}/gm-role/", 409)["code"] == "TODO_NO_GM_ROLE"

    request = TodoService().add_gm_request(regular_user)
    assert api("GET", f"{request.id}/")["asks_gm_role"] is True
    given = api("POST", f"{request.id}/gm-role/")
    assert (given["status"], given["asks_gm_role"]) == ("done", False)
    assert [entry["action"] for entry in given["log"]] == ["created", "gm_role_given", "finished"]

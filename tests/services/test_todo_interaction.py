"""Tests for TodoInteractionService: the buttons and forms of the admins' tasks on Discord."""

from unittest.mock import patch

import pytest

from core.models import DiscordTask, TodoTemplate
from core.services.discord_outbox import DiscordOutboxService
from core.services.todo import TodoDraft, TodoOrigin, TodoService
from core.services.todo_interaction import (
    MSG_BAD_DAY,
    MSG_BAD_TASK,
    MSG_GONE,
    MSG_NO_TEXT,
    MSG_NOT_ADMIN,
    MSG_REFUSED,
    MSG_UNKNOWN,
    TodoInteractionService,
)
from tests.factories import UserFactory

ADMIN_ROLE = "900000000000000002"
CLICK, FORM = 3, 5
MESSAGE, UPDATE, MODAL = 4, 7, 9


@pytest.fixture
def ada(db_session):
    return UserFactory(db_session, name="Ada").id


@pytest.fixture
def todos(db_session, mock_discord):
    db_session.query(TodoTemplate).delete()
    return TodoService(outbox=DiscordOutboxService(discord_service=mock_discord))


@pytest.fixture
def service(todos):
    with patch("core.services.setting.SettingsService.get", return_value=ADMIN_ROLE):
        yield TodoInteractionService(todo_service=todos)


def _payload(kind, action, todo_id, user_id, *, roles=(ADMIN_ROLE,), inputs=()):
    return {
        "type": kind,
        "member": {"user": {"id": user_id, "username": "ada"}, "roles": list(roles)},
        "data": {
            "custom_id": f"todo:{action}:{todo_id}",
            "components": [{"type": 18, "component": field} for field in inputs],
        },
    }


def _ticked(*steps):
    return {"type": 22, "custom_id": "steps-0", "values": [str(step.id) for step in steps]}


def _refusal(answer):
    assert (answer["type"], answer["data"]["flags"]) == (MESSAGE, 64)
    return answer["data"]["content"]


def test_only_handles_the_tasks_clicks_and_forms(service):
    assert service.handles(_payload(CLICK, "take", 1, "1"))
    assert not service.handles({"type": 2, "data": {"name": "todo"}})
    assert not service.handles({"type": 3, "data": {"custom_id": "other:1"}})
    assert not service.handles({"type": 99})


@pytest.mark.parametrize("kind", [CLICK, FORM])
@pytest.mark.parametrize("roles", [(), ("1",)])
def test_each_click_and_form_needs_the_admin_role(service, todos, ada, kind, roles):
    todo = todos.create(TodoDraft("x"), ada)

    answer = service.handle(_payload(kind, "finish", todo.id, ada, roles=roles))

    assert _refusal(answer) == MSG_NOT_ADMIN
    assert todo.done_at is None


def test_refused_while_no_admin_role_is_configured(todos, ada):
    todo = todos.create(TodoDraft("x"), ada)
    with patch("core.services.setting.SettingsService.get", return_value=None):
        answer = TodoInteractionService(todo_service=todos).handle(
            _payload(CLICK, "take", todo.id, ada, roles=())
        )
    assert _refusal(answer) == MSG_NOT_ADMIN


def test_take_updates_the_message_at_once(service, todos, ada):
    todo = todos.create(TodoDraft("x"), ada)

    answer = service.handle(_payload(CLICK, "take", todo.id, ada))

    assert (answer["type"], todo.assignee_id) == (UPDATE, ada)
    assert f"Prise par <@{ada}>" in answer["data"]["embeds"][0]["description"]


def test_take_is_refused_once_someone_else_did(service, todos, ada, db_session):
    todo = todos.create(TodoDraft("x", take=True), ada)
    other = UserFactory(db_session, name="Bob").id

    assert "déjà pris" in _refusal(service.handle(_payload(CLICK, "take", todo.id, other)))
    assert todo.assignee_id == ada


def test_an_admin_never_seen_gets_an_account(service, todos, ada, db_session):
    todo = todos.create(TodoDraft("x"), ada)
    with (
        patch("core.models.user.get_user_profile", return_value={"name": "Zoé", "avatar": "/a"}),
    ):
        service.handle(_payload(CLICK, "take", todo.id, "900000000000000077"))
    assert todo.assignee_id == "900000000000000077"


def test_finish_without_subtasks_left_ends_it(service, todos, ada):
    todo = todos.create(TodoDraft("x"), ada)

    answer = service.handle(_payload(CLICK, "finish", todo.id, ada))

    assert (answer["type"], answer["data"]["components"]) == (UPDATE, [])
    assert todo.done_by_id == ada
    again = service.handle(_payload(CLICK, "finish", todo.id, ada))
    assert "déjà terminée" in _refusal(again)


def test_finish_with_subtasks_left_asks_first(service, todos, ada):
    todo = todos.create(TodoDraft("x", steps=("a", "b")), ada)
    first, second = todo.steps
    todos.set_step(todo.id, first.id, ada, True)

    form = service.handle(_payload(CLICK, "finish", todo.id, ada))
    assert (form["type"], form["data"]["custom_id"]) == (MODAL, f"todo:finish:{todo.id}")
    assert todo.done_at is None
    group = form["data"]["components"][0]["component"]
    assert [(o["label"], o["default"]) for o in group["options"]] == [("a", True), ("b", False)]
    assert group["required"] is False

    service.handle(_payload(FORM, "finish", todo.id, ada, inputs=[_ticked(second)]))
    assert todo.done_at is not None
    assert [step.done for step in todo.steps] == [False, True]
    assert todo.logs[-1].detail == "1"


def test_subtasks_are_ticked_in_a_form(service, todos, ada):
    todo = todos.create(TodoDraft("x", steps=("a", "b")), ada)
    form = service.handle(_payload(CLICK, "steps", todo.id, ada))
    assert (form["type"], form["data"]["custom_id"]) == (MODAL, f"todo:steps:{todo.id}")

    answer = service.handle(_payload(FORM, "steps", todo.id, ada, inputs=[_ticked(todo.steps[0])]))

    assert "☑ a\n☐ b" in answer["data"]["embeds"][0]["description"]
    assert todo.done_at is None


def test_the_subtasks_button_of_an_old_message_updates_it(service, todos, ada):
    todo = todos.create(TodoDraft("x"), ada)
    assert service.handle(_payload(CLICK, "steps", todo.id, ada))["type"] == UPDATE


def test_a_comment_is_typed_in_a_form(service, todos, ada):
    todo = todos.create(TodoDraft("x"), ada)
    form = service.handle(_payload(CLICK, "comment", todo.id, ada))
    field = form["data"]["components"][0]["component"]
    assert (form["type"], field["type"], field["max_length"]) == (MODAL, 4, 500)

    typed = {"type": 4, "custom_id": field["custom_id"], "value": "Vu"}
    answer = service.handle(_payload(FORM, "comment", todo.id, ada, inputs=[typed]))

    assert f"💬 <@{ada}> : Vu" in answer["data"]["embeds"][0]["description"]
    assert todo.assignee_id is None  # commenting takes nothing
    empty = service.handle(_payload(FORM, "comment", todo.id, ada))
    assert _refusal(empty) == MSG_REFUSED


def test_a_task_gone_and_an_unknown_action(service, ada):
    assert _refusal(service.handle(_payload(CLICK, "take", 0, ada))) == MSG_GONE
    assert _refusal(service.handle(_payload(CLICK, "dance", 0, ada))) == MSG_UNKNOWN


MEMBER_MESSAGE = {
    "id": "900000000000000021",
    "content": "Salut <@5> <:wave:77>\nOn peut renommer le salon ?",
    "author": {"id": "6", "username": "loup", "global_name": "Loup : MJ"},
    "mentions": [{"id": "5", "username": "ines", "global_name": "Inès"}],
}


def _command(user_id, message=MEMBER_MESSAGE, *, roles=(ADMIN_ROLE,)):
    return {
        "type": 2,
        "channel_id": "900000000000000020",
        "member": {"user": {"id": user_id, "username": "ada"}, "roles": list(roles)},
        "data": {
            "name": "Ajouter à la todo",
            "type": 3,
            "target_id": message["id"],
            "resolved": {"messages": {message["id"]: message}},
        },
    }


def _filled(form, **values):
    """A form sent back, its fields as proposed but for these."""
    fields = [row["component"] for row in form["data"]["components"]]
    return [
        {
            **field,
            "value": values.get(field["custom_id"], field.get("value")),
            "values": values.get(
                field["custom_id"],
                [option["value"] for option in field.get("options", []) if option.get("default")],
            ),
        }
        for field in fields
    ]


def _send(service, form, user_id, **values):
    payload = _payload(FORM, "x", 0, user_id, inputs=_filled(form, **values))
    payload["data"]["custom_id"] = form["data"]["custom_id"]
    return service.handle(payload)


class TestAddFromAMessage:
    @pytest.fixture
    def form(self, service, ada):
        command = _command(ada)
        assert service.handles(command)
        return service.handle(command)

    def test_the_form_is_filled_from_the_message(self, form):
        assert form["type"] == MODAL
        assert len(form["data"]["custom_id"]) <= 100
        fields = _filled(form)
        assert fields[0]["value"] == "Salut @Inès :wave:"
        assert [field["custom_id"] for field in fields] == ["title", "due", "steps", "take"]
        assert not fields[2]["value"]

    def test_sent_it_makes_the_task_once(self, service, todos, ada, form):
        due = "24/12/2030"
        answer = _send(
            service, form, ada, title="Renommer", due=due, steps="a\n\nb", take=["take"]
        )

        todo = todos.by_message(MEMBER_MESSAGE["id"])
        assert "Tâche créée" in _refusal(answer)
        assert (todo.title, todo.source, todo.assignee_id) == ("Renommer", "message", ada)
        assert (todo.origin_author, todo.origin_author_id) == ("Loup : MJ", "6")
        assert todo.body == "Salut @Inès :wave:\nOn peut renommer le salon ?"
        assert (todo.due_on.isoformat(), [s.label for s in todo.steps]) == (
            "2030-12-24",
            ["a", "b"],
        )
        for again in (service.handle(_command(ada)), _send(service, form, ada)):
            assert "déjà" in _refusal(again)
            assert f"tache={todo.id}" in _refusal(again)

    @pytest.mark.parametrize(
        ("values", "text"),
        [({"due": "demain"}, MSG_BAD_DAY), ({"title": " "}, MSG_BAD_TASK)],
    )
    def test_a_bad_form_makes_nothing(self, service, todos, ada, form, values, text):
        assert _refusal(_send(service, form, ada, **values)) == text
        assert todos.by_message(MEMBER_MESSAGE["id"]) is None

    def test_a_message_without_text(self, service, ada):
        form = service.handle(_command(ada, {"id": "900000000000000022", "author": {"id": "6"}}))
        assert _filled(form)[0]["value"] == MSG_NO_TEXT

    def test_admins_only(self, service, ada):
        assert _refusal(service.handle(_command(ada, roles=()))) == MSG_NOT_ADMIN


def test_a_template_fills_the_form_and_gives_its_button(service, todos, ada):
    todos.templates.create(
        {
            "name": "Système",
            "origins": ["message"],
            "keywords": ["systeme"],
            "steps": ["Créer le système"],
            "button_label": "Voir",
            "button_url": "/admin/systems/new?tache={tache}",
        }
    )
    message = {**MEMBER_MESSAGE, "id": "900000000000000024", "content": "Un système en plus ?"}
    message["attachments"] = [
        {"filename": "a.png", "url": "https://a.fr/a.png", "content_type": "image/png"},
        {"filename": "b.pdf", "url": "https://a.fr/b.pdf", "content_type": "application/pdf"},
    ]
    form = service.handle(_command(ada, message))
    assert len(form["data"]["custom_id"]) <= 100
    assert _filled(form)[2]["value"] == "Créer le système"

    _send(service, form, ada)

    todo = todos.by_message(message["id"])
    assert todo.button == {"label": "Voir", "url": "/admin/systems/new?tache={tache}"}
    assert [(picture.name, picture.url) for picture in todo.pictures] == [
        ("a.png", "https://a.fr/a.png")
    ]


class TestFinishAndReply:
    @pytest.fixture
    def todo(self, todos, ada):
        origin = TodoOrigin("900000000000000020", "900000000000000023", "Loup")
        todos.save_reply(ada, "Et voilà !", None)
        return todos.create(TodoDraft("x", steps=("a",), origin=origin), ada)

    def test_the_form_proposes_the_admins_reply(self, service, todo, ada):
        form = service.handle(_payload(CLICK, "finish", todo.id, ada))
        labels = [row["label"] for row in form["data"]["components"]]
        assert labels == ["Il reste des sous-tâches", "Prévenir Loup", "Message (facultatif)"]
        assert _filled(form)[2]["value"] == "Et voilà !"

        _send(service, form, ada)

        assert (todo.reply, todo.logs[-1].detail) == ({"text": "Et voilà !", "gif": None}, "1")

    def test_without_answering(self, service, todos, todo, ada):
        todos.set_steps(todo.id, ada, {todo.steps[0].id})
        form = service.handle(_payload(CLICK, "finish", todo.id, ada))
        assert len(form["data"]["components"]) == 2  # no subtask left to recall

        _send(service, form, ada, reply=[])

        assert todo.done_at is not None
        assert todo.steps[0].done is True  # not asked: as they were
        assert todo.reply is None


def test_give_the_gm_role_from_the_message(service, todos, ada, db_session):
    bob = UserFactory(db_session, name="Bob")
    todo = todos.add_gm_request(bob)

    refused = service.handle(_payload(CLICK, "gm-role", todo.id, bob.id, roles=()))
    assert (_refusal(refused), todo.done_at) == (MSG_NOT_ADMIN, None)

    answer = service.handle(_payload(CLICK, "gm-role", todo.id, ada))
    assert (answer["type"], answer["data"]["components"]) == (UPDATE, [])
    assert todo.done_by_id == ada
    task = db_session.query(DiscordTask).filter_by(task_type="give_gm_role").one()
    assert task.payload == {"user_id": bob.id}


def _moderation_button(answer):
    rows = answer["data"]["components"]
    return [
        b
        for row in rows
        for b in row["components"]
        if b.get("custom_id", "").startswith("todo:moderation:")
    ]


def test_open_a_moderation_post_from_the_message(service, todos, ada, db_session):
    origin = TodoOrigin("900000000000000020", "900000000000000021", "Loup", "Grr", author_id="6")
    todo = todos.create(TodoDraft("Insulte", origin=origin), ada)

    answer = service.handle(_payload(CLICK, "moderation", todo.id, ada))

    assert answer["type"] == UPDATE
    assert _moderation_button(answer) == []
    assert [entry.action for entry in todo.logs][-1] == "moderation_post"
    task = db_session.query(DiscordTask).filter_by(task_type="open_moderation_post").one()
    assert task.payload == {"todo_id": todo.id}
    again = service.handle(_payload(CLICK, "moderation", todo.id, ada))
    assert "déjà demandé" in _refusal(again)


def test_no_moderation_post_without_a_forum(todos, ada):
    origin = TodoOrigin("900000000000000020", "900000000000000021", "Loup", "Grr", author_id="6")
    todo = todos.create(TodoDraft("Insulte", origin=origin), ada)
    settings = {"DISCORD_ADMIN_ROLE_ID": ADMIN_ROLE}
    with patch("core.services.setting.SettingsService.get", side_effect=settings.get):
        answer = TodoInteractionService(todo_service=todos).handle(
            _payload(CLICK, "moderation", todo.id, ada)
        )
    assert "Aucun forum de modération" in _refusal(answer)
    assert all(entry.action != "moderation_post" for entry in todo.logs)

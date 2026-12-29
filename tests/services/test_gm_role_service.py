"""Tests of the GM role: who may ask for it, take it or give it, and what follows on Discord."""

from unittest.mock import Mock

import pytest

from core.exceptions import DiscordAPIError, NotFoundError, TodoStateError, UnauthorizedError
from core.models import DiscordTask, Todo
from core.permissions import GM_ROLE_GRANT
from core.services.discord_outbox import DiscordOutboxService, _give_gm_role
from core.services.gm_role import GmRoleService
from core.services.setting import SettingsService
from core.services.todo import TodoDraft, TodoService
from core.utils.todo_message import todo_message
from tests.factories import UserFactory

PLAYER, GM = "42", "43"


@pytest.fixture
def discord():
    mock = Mock()
    mock.get_user.return_value = {"roles": [PLAYER]}
    return mock


@pytest.fixture
def service(test_app, db_session, discord, monkeypatch):
    monkeypatch.setitem(test_app.config, "DISCORD_PLAYER_ROLE_ID", PLAYER)
    monkeypatch.setitem(test_app.config, "DISCORD_GM_ROLE_ID", GM)
    db_session.query(DiscordTask).delete()
    db_session.query(Todo).delete()
    outbox = DiscordOutboxService(discord_service=discord)
    return GmRoleService(outbox=outbox, todos=TodoService(outbox=outbox))


def _member(db_session, *permissions, name="Ada"):
    user = UserFactory(db_session, name=name)
    user.is_admin, user.permissions = False, set(permissions)
    return user


@pytest.fixture
def ada(db_session):
    return _member(db_session)


@pytest.fixture
def host(db_session):
    return _member(db_session, GM_ROLE_GRANT, name="Bob")


def _mode(mode):
    SettingsService().update(operational={"gm_role_mode": mode})


def _given(db_session):
    tasks = db_session.query(DiscordTask).filter_by(task_type="give_gm_role").all()
    return [task.payload["user_id"] for task in tasks]


def _code(refusal):
    return refusal.value.code


class TestAsk:
    def test_by_default_the_staff_gives_it(self, db_session, service, ada):
        with pytest.raises(UnauthorizedError) as refusal:
            service.ask(ada, [PLAYER])
        assert _code(refusal) == "GM_ROLE_GIVEN_ONLY"
        assert (_given(db_session), db_session.query(Todo).count()) == ([], 0)

    def test_in_self_service_it_is_given_at_once(self, service, discord, ada):
        _mode("self_service")
        assert service.ask(ada, [PLAYER]) is True
        service.outbox.drain()
        discord.add_role_to_user.assert_called_once_with(ada.id, GM)
        discord.send_message.assert_not_called()

    def test_on_request_the_admins_get_a_single_task(self, db_session, service, ada):
        _mode("request")
        assert service.ask(ada, [PLAYER]) is False
        with pytest.raises(UnauthorizedError) as refusal:
            service.ask(ada, [PLAYER])

        assert _code(refusal) == "GM_ROLE_PENDING"
        assert _given(db_session) == []
        todo = db_session.query(Todo).one()
        assert (todo.source, todo.title) == ("gm_role", "Demande le rôle MJ : Ada")
        buttons = todo_message(todo)["components"][-1]["components"]
        assert [(b["label"], b["custom_id"]) for b in buttons] == [
            ("Donner le rôle", f"todo:gm-role:{todo.id}")
        ]

    @pytest.mark.parametrize("mode", ["given", "request", "self_service"])
    def test_whoever_may_give_it_takes_it(self, db_session, service, host, mode):
        _mode(mode)
        assert service.ask(host, [PLAYER]) is True
        assert _given(db_session) == [host.id]

    @pytest.mark.parametrize(
        ("roles", "code"), [([], "NOT_A_PLAYER"), ([PLAYER, GM], "ALREADY_GM")]
    )
    def test_the_player_role_comes_first_and_once_is_enough(
        self, db_session, service, ada, host, roles, code
    ):
        _mode("self_service")
        for attempt in (
            lambda: service.ask(ada, roles),
            lambda: service.give(ada.id, roles, host),
        ):
            with pytest.raises(UnauthorizedError) as refusal:
                attempt()
            assert _code(refusal) == code
        assert _given(db_session) == []


class TestGive:
    def test_the_staff_gives_it_whatever_the_setting(self, db_session, service, ada, host):
        service.give(ada.id, [PLAYER], host)
        assert _given(db_session) == [ada.id]

    def test_giving_it_finishes_the_request(self, db_session, service, ada, host):
        _mode("request")
        service.ask(ada, [PLAYER])
        service.give(ada.id, [PLAYER], host)
        todo = db_session.query(Todo).one()
        assert todo.done_by_id == host.id
        assert [e.action for e in todo.logs] == ["created", "gm_role_given", "finished"]

    def test_a_member_gives_nothing(self, db_session, service, ada, host):
        _mode("self_service")
        with pytest.raises(UnauthorizedError) as refusal:
            service.give(host.id, [PLAYER], ada)
        assert _code(refusal) == "GM_ROLE_NOT_GRANTER"
        assert _given(db_session) == []

    def test_an_unknown_member_is_refused(self, service, host):
        with pytest.raises(NotFoundError):
            service.give("999999999999999999", [PLAYER], host)


class TestAccept:
    @pytest.fixture
    def request_todo(self, db_session, service, ada):
        _mode("request")
        service.ask(ada, [PLAYER])
        return db_session.query(Todo).one()

    def test_gives_the_role_and_finishes_the_task_once(
        self, db_session, service, ada, host, request_todo
    ):
        done = service.accept(request_todo.id, host.id)
        assert (done.done_by_id, todo_message(done)["components"]) == (host.id, [])
        with pytest.raises(TodoStateError) as refusal:
            service.accept(request_todo.id, host.id)
        assert _code(refusal) == "TODO_DONE"
        assert _given(db_session) == [ada.id]

    def test_finishing_the_task_gives_nothing_and_they_may_ask_again(
        self, db_session, service, ada, host, request_todo
    ):
        service.todos.finish(request_todo.id, host.id)
        assert _given(db_session) == []
        assert service.ask(ada, [PLAYER]) is False

    def test_another_task_gives_no_role(self, db_session, service, host):
        todo = service.todos.create(TodoDraft("x"), host.id)
        with pytest.raises(TodoStateError) as refusal:
            service.accept(todo.id, host.id)
        assert _code(refusal) == "TODO_NO_GM_ROLE"

    def test_nor_does_that_of_a_deleted_account(self, db_session, service, host, request_todo):
        request_todo.created_by_id = None
        db_session.flush()
        with pytest.raises(TodoStateError) as refusal:
            service.accept(request_todo.id, host.id)
        assert _code(refusal) == "TODO_NO_GM_ROLE"
        assert "Donner le rôle'" not in str(todo_message(request_todo)["components"])


class TestOnDiscord:
    def _drained(self, db_session, service, ada, host):
        service.give(ada.id, [PLAYER], host)
        service.outbox.drain()
        return db_session.query(DiscordTask).filter_by(task_type="give_gm_role").one()

    def test_someone_who_left_needs_no_role(self, db_session, service, discord, ada, host):
        discord.add_role_to_user.side_effect = DiscordAPIError("x", 404, {"code": 10007})
        assert self._drained(db_session, service, ada, host).status == "done"

    def test_a_role_out_of_reach_is_a_failure(self, db_session, service, discord, ada, host):
        discord.add_role_to_user.side_effect = DiscordAPIError("Missing Permissions", 403)
        assert self._drained(db_session, service, ada, host).status == "failed"

    def test_the_role_is_given_to_a_player(self, db_session, service, discord, ada, host):
        assert self._drained(db_session, service, ada, host).status == "done"
        discord.add_role_to_user.assert_called_once_with(ada.id, GM)

    def test_someone_who_lost_the_player_role_meanwhile_is_not_given_it(
        self, db_session, service, discord, ada, host
    ):
        """Asked days ago, the player role since taken away: « Donner le rôle » gives nothing."""
        _mode("request")
        service.ask(ada, [PLAYER])
        discord.get_user.return_value = {"roles": []}
        service.accept(db_session.query(Todo).one().id, host.id)
        service.outbox.drain()
        task = db_session.query(DiscordTask).filter_by(task_type="give_gm_role").one()
        assert task.status == "done"
        discord.add_role_to_user.assert_not_called()

    def test_without_a_player_role_configured_nothing_is_checked(
        self, test_app, monkeypatch, service, discord, ada
    ):
        """No player role to check: the GM role is given, not silently skipped."""
        monkeypatch.setitem(test_app.config, "DISCORD_PLAYER_ROLE_ID", "")
        _give_gm_role(discord, {"user_id": ada.id})
        discord.get_user.assert_not_called()
        discord.add_role_to_user.assert_called_once_with(ada.id, GM)

    def test_someone_who_left_before_the_check_needs_no_role(
        self, db_session, service, discord, ada, host
    ):
        discord.get_user.side_effect = DiscordAPIError("x", 404, {"code": 10007})
        assert self._drained(db_session, service, ada, host).status == "done"
        discord.add_role_to_user.assert_not_called()

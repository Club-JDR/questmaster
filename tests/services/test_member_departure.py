"""Tests of a member's departure from the server: the admins' task, and their return."""

from unittest.mock import patch

import pytest

from core.models import DiscordTask, Todo, User
from core.services.user import UserService
from core.utils.timezone import now_utc
from core.utils.todo_message import todo_message
from tests.factories import GameFactory, UserFactory

PROFILE = {"name": "Ada", "avatar": "/a.png", "username": "ada"}


@pytest.fixture(autouse=True)
def no_tasks(db_session):
    db_session.query(Todo).delete()


@pytest.fixture
def ada(db_session):
    return UserFactory(db_session, name="Ada")


@pytest.fixture
def make(db_session, gm_user, default_system):
    def _make(name, **overrides):
        fields = {"gm_id": gm_user.id, "status": "closed", "type": "campaign", **overrides}
        players = fields.pop("players", [])
        game = GameFactory(db_session, name=name, system_id=default_system.id, **fields)
        game.players.extend(players)
        db_session.flush()
        return game

    return _make


def _departures(db_session):
    return db_session.query(Todo).filter_by(source="departure").all()


def test_a_gm_and_player_who_leaves_becomes_a_task(db_session, ada, make):
    make("A sans MJ", gm_id=ada.id, status="open")
    make("B en pause", players=[ada], paused_at=now_utc())
    make("C finie", players=[ada], status="archived")
    make("D des autres")

    UserService().mark_inactive(ada.id)

    [todo] = _departures(db_session)
    assert todo.title == "Départ du serveur (MJ) : Ada"
    assert [step.label for step in todo.steps] == [
        "« A sans MJ » : archiver, ou trouver un·e MJ",
        "« B en pause » : libérer la place (en pause)",
    ]
    assert todo.links == [{"kind": "member_games", "url": f"/admin/users/{ada.id}/games"}]
    queued = db_session.query(DiscordTask).filter_by(task_type="sync_todo_message").all()
    assert todo.id in [task.payload["todo_id"] for task in queued]


def test_without_a_game_under_way_nobody_is_told(db_session, ada, make):
    make("Finie", players=[ada], status="archived")

    assert UserService().mark_inactive(ada.id).not_player_as_of is not None
    assert _departures(db_session) == []


def test_a_departure_is_told_once(db_session, ada, make):
    make("Une partie", players=[ada])
    since = UserService().mark_inactive(ada.id).not_player_as_of

    assert UserService().mark_inactive(ada.id).not_player_as_of == since
    [todo] = _departures(db_session)
    assert [entry.action for entry in todo.logs] == ["departed"]


def test_the_stored_name_is_kept(db_session, ada, make):
    """Discord no longer knows them: the task, and their account, keep their name."""
    make("Une partie", players=[ada])
    user_id = ada.id
    db_session.flush()
    db_session.expunge(ada)

    def forget(self):
        self.name = "Inconnu"

    with patch.object(User, "_keep_stored_profile", forget):
        UserService().mark_inactive(user_id)

    assert _departures(db_session)[0].title.endswith(": Ada")
    assert db_session.query(User.name).filter_by(id=user_id).scalar() == "Ada"


def test_the_task_says_when_they_are_back_then_gone_again(db_session, ada, make):
    make("Une partie", players=[ada])
    service = UserService()
    service.mark_inactive(ada.id)
    service.persist_profile(ada.id, PROFILE, reactivate=True)

    [todo] = _departures(db_session)
    assert [entry.action for entry in todo.logs] == ["departed", "returned"]
    assert "De retour" in todo_message(todo)["embeds"][0]["description"]

    db_session.refresh(ada)
    service.mark_inactive(ada.id)
    assert _departures(db_session) == [todo]
    assert "De retour" not in todo_message(todo)["embeds"][0]["description"]


def test_coming_back_without_a_task_tells_nobody(db_session, ada):
    UserService().mark_inactive(ada.id)
    UserService().persist_profile(ada.id, PROFILE, reactivate=True)

    assert _departures(db_session) == []


def test_the_people_of_live_games(db_session, ada, make):
    gone, idle = UserFactory(db_session, not_player_as_of=now_utc()), UserFactory(db_session)
    game = make("Une partie", players=[ada, gone])
    make("Finie", players=[idle], status="archived")

    ids = UserService().get_ids_in_live_games()

    assert {ada.id, game.gm_id} <= set(ids)
    assert not {gone.id, idle.id} & set(ids)
    assert len(ids) == len(set(ids))

"""Tests of the members' age brackets: who sets, sees and shows them, and what follows on Discord."""

import logging
from datetime import timedelta
from unittest.mock import Mock

import pytest

from core.exceptions import DiscordAPIError, NotFoundError, UnauthorizedError, ValidationError
from core.models import DiscordTask, Todo, User
from core.permissions import MEMBER_WELCOME
from core.services.age_bracket import AgeBracketService
from core.services.discord_outbox import DiscordOutboxService
from core.services.todo import TodoService
from core.utils.timezone import now_utc
from core.utils.todo_message import todo_message
from tests.factories import UserFactory

HOST_ID = "111111111111111111"
CHANNEL = "777"


@pytest.fixture
def discord():
    return Mock()


@pytest.fixture
def service(test_app, db_session, discord, monkeypatch):
    monkeypatch.setitem(test_app.config, "HELPLINE_CHANNEL_ID", CHANNEL)
    monkeypatch.setitem(test_app.config, "DISCORD_PLAYER_ROLE_ID", "42")
    db_session.query(DiscordTask).delete()
    return AgeBracketService(outbox=DiscordOutboxService(discord_service=discord))


@pytest.fixture
def ada(db_session):
    return UserFactory(db_session, name="Ada")


def _viewer(user_id=HOST_ID, is_admin=False, permissions=()):
    viewer = Mock(id=user_id, is_admin=is_admin)
    viewer.has_permission = lambda key: is_admin or key in permissions
    return viewer


class TestWelcome:
    def test_a_minor_gets_the_role_and_the_helpline_and_nothing_is_posted(
        self, service, discord, ada
    ):
        service.welcome(ada.id, "15-17", HOST_ID)
        service.outbox.drain()

        discord.add_role_to_user.assert_called_once_with(ada.id, "42")
        discord.set_channel_permission.assert_called_once_with(CHANNEL, ada.id, "68608")
        discord.send_message.assert_not_called()
        discord.send_embed.assert_not_called()
        assert service.get(ada.id).bracket == "15-17"

    def test_an_adult_gets_the_role_only(self, service, discord, ada):
        service.welcome(ada.id, "18+", HOST_ID)
        service.outbox.drain()

        discord.add_role_to_user.assert_called_once()
        discord.set_channel_permission.assert_not_called()
        # An access someone gave them by hand is not ours to remove.
        discord.delete_channel_permission.assert_not_called()

    def test_without_a_helpline_channel_the_role_is_still_given(
        self, test_app, service, discord, ada, monkeypatch
    ):
        monkeypatch.setitem(test_app.config, "HELPLINE_CHANNEL_ID", None)
        service.welcome(ada.id, "15-17", HOST_ID)
        service.outbox.drain()

        discord.add_role_to_user.assert_called_once()
        discord.set_channel_permission.assert_not_called()

    def test_a_member_who_left_meanwhile_ends_the_task(self, db_session, service, discord, ada):
        discord.add_role_to_user.side_effect = DiscordAPIError("x", 404, {"code": 10007})
        service.welcome(ada.id, "15-17", HOST_ID)
        service.outbox.drain()

        discord.set_channel_permission.assert_not_called()
        assert db_session.query(DiscordTask).one().status == "done"

    def test_without_a_player_role_nothing_is_sent(
        self, test_app, db_session, service, discord, ada, monkeypatch
    ):
        monkeypatch.setitem(test_app.config, "DISCORD_PLAYER_ROLE_ID", None)
        service.welcome(ada.id, "18+", HOST_ID)
        service.outbox.drain()

        discord.add_role_to_user.assert_not_called()
        assert "No player role" in db_session.query(DiscordTask).one().last_error

    def test_neither_the_task_nor_the_logs_give_the_bracket(
        self, db_session, service, ada, caplog
    ):
        with caplog.at_level(logging.INFO):
            service.welcome(ada.id, "15-17", HOST_ID)
            task = db_session.query(DiscordTask).one()
            service.outbox.drain()

        assert task.task_type == "sync_member_access"
        assert task.payload == {"user_id": ada.id, "player_role": True}
        assert "15-17" not in caplog.text
        assert CHANNEL not in caplog.text

    @pytest.mark.parametrize("bracket", ["-15", "25-34", "", None])
    def test_only_the_two_brackets_are_given(self, db_session, service, ada, bracket):
        with pytest.raises(ValidationError):
            service.welcome(ada.id, bracket, HOST_ID)
        assert db_session.query(DiscordTask).count() == 0

    def test_nobody_records_their_own(self, service, ada):
        with pytest.raises(UnauthorizedError) as refusal:
            service.welcome(ada.id, "18+", ada.id)
        assert refusal.value.code == "OWN_AGE_BRACKET"

    def test_an_unknown_member_is_refused(self, service):
        with pytest.raises(NotFoundError):
            service.welcome("999999999999999999", "18+", HOST_ID)


class TestStaffChange:
    def test_turning_18_closes_the_helpline(self, service, discord, ada):
        service.welcome(ada.id, "15-17", HOST_ID)
        service.outbox.drain()
        discord.reset_mock()
        discord.delete_channel_permission.side_effect = DiscordAPIError("Unknown", 404)

        service.set_by_staff(ada.id, "18+", HOST_ID)
        service.outbox.drain()

        discord.delete_channel_permission.assert_called_once_with(CHANNEL, ada.id)
        discord.add_role_to_user.assert_not_called()
        assert ada.helpline_channel_id is None

    def test_a_finer_bracket_is_kept(self, service, ada):
        service.update_own(ada.id, "25-34", True)
        assert service.set_by_staff(ada.id, "18+", HOST_ID).bracket == "25-34"

    def test_back_to_a_minor_the_profile_hides_it(self, service, ada):
        service.update_own(ada.id, "18-24", True)
        seen = service.set_by_staff(ada.id, "15-17", HOST_ID)
        assert (seen.bracket, seen.shown) == ("15-17", False)
        # Even a switch left on in the database shows nothing.
        ada.age_bracket_shown = True
        assert service.seen_by(ada, _viewer()) is None


class TestOwn:
    def test_an_adult_gives_a_finer_one_and_shows_it(self, service, ada):
        service.set_by_staff(ada.id, "18+", HOST_ID)
        seen = service.update_own(ada.id, "35-44", True)
        assert (seen.bracket, seen.shown) == ("35-44", True)
        assert seen.set_at is not None

    def test_a_minor_shows_nothing_and_has_no_finer_one(self, service, ada):
        service.set_by_staff(ada.id, "15-17", HOST_ID)
        assert service.update_own(ada.id, "15-17", True).shown is False
        assert ada.age_bracket_shown is False
        for bracket in ("18-24", None):
            with pytest.raises(ValidationError):
                service.update_own(ada.id, bracket, True)

    def test_a_known_one_is_not_removed(self, service, ada):
        assert service.update_own(ada.id, None, True).shown is False
        service.update_own(ada.id, "45+", False)
        with pytest.raises(ValidationError):
            service.update_own(ada.id, None, False)


class TestSaysMinor:
    """Saying one is 15-17 opens nothing: the admins check first."""

    @pytest.fixture(autouse=True)
    def no_todo(self, db_session):
        db_session.query(Todo).delete()

    def test_nothing_opens_and_the_admins_get_a_task(self, db_session, service, discord, ada):
        service.update_own(ada.id, "25-34", True)
        seen = service.update_own(ada.id, "15-17", True)

        assert (seen.bracket, seen.shown, seen.pending) == ("25-34", False, True)
        assert service.get(ada.id).pending is True
        tasks = [task.task_type for task in db_session.query(DiscordTask).all()]
        assert tasks == ["sync_todo_message"]
        assert ada.helpline_channel_id is None
        todo = db_session.query(Todo).one()
        assert (todo.source, todo.title) == (
            "age_request",
            "Se déclare dans la tranche 15-17 ans : Ada",
        )
        message = str(todo_message(todo))
        assert "Âge à valider" in message and f"/admin/users/{ada.id}/edit" in message

    @pytest.mark.parametrize("bracket", ["15-17", "18-24", None])
    def test_a_single_request_which_waits(self, db_session, service, ada, bracket):
        service.update_own(ada.id, "15-17", False)
        with pytest.raises(UnauthorizedError) as refusal:
            service.update_own(ada.id, bracket, False)
        assert refusal.value.code == "AGE_BRACKET_PENDING"
        assert db_session.query(Todo).count() == 1

    def test_the_staff_s_agreement_opens_the_helpline_and_finishes_the_task(
        self, db_session, service, discord, ada
    ):
        admin = UserFactory(db_session)
        service.update_own(ada.id, "15-17", False)
        service.set_by_staff(ada.id, "15-17", admin.id)
        db_session.query(DiscordTask).filter_by(task_type="sync_todo_message").delete()
        service.outbox.drain()

        discord.set_channel_permission.assert_called_once_with(CHANNEL, ada.id, "68608")
        todo = db_session.query(Todo).one()
        assert todo.done_at is not None and todo.done_by_id == admin.id
        assert service.get(ada.id).pending is False

    def test_turning_18_waits_for_the_admins_too(self, db_session, service, discord, ada):
        service.welcome(ada.id, "15-17", HOST_ID)
        service.outbox.drain()
        seen = service.update_own(ada.id, "18+", True)

        assert (seen.bracket, seen.shown, seen.pending) == ("15-17", False, True)
        assert (
            db_session.query(Todo).one().title == "Se déclare dans la tranche 18 ans et plus : Ada"
        )
        assert ada.helpline_channel_id == CHANNEL

        assert service.set_by_staff(ada.id, "18+", HOST_ID).bracket == "18+"
        assert service.get(ada.id).pending is False

    def test_a_host_without_an_account_finishes_it_too(self, db_session, service, ada):
        service.update_own(ada.id, "15-17", False)
        service.welcome(ada.id, "18+", HOST_ID)
        todo = db_session.query(Todo).one()
        assert todo.done_at is not None and todo.done_by_id is None

    def test_a_refusal_changes_nothing(self, db_session, service, discord, ada):
        admin = UserFactory(db_session)
        service.update_own(ada.id, "15-17", False)
        TodoService().finish(db_session.query(Todo).one().id, admin.id)

        seen = service.get(ada.id)
        assert (seen.bracket, seen.pending) == (None, False)
        assert db_session.query(DiscordTask).filter_by(task_type="sync_member_access").count() == 0

    def test_only_one_s_own_request_counts(self, db_session, service, ada):
        service.update_own(ada.id, "15-17", False)
        other = UserFactory(db_session)
        assert service.get(other.id).pending is False
        assert service.seen_by(ada, _viewer(is_admin=True)).pending is False
        # The yearly task is another matter.
        assert TodoService().add_age_check(["Bob"]) is not None


class TestSeenBy:
    def test_private_by_default(self, service, ada):
        service.update_own(ada.id, "25-34", False)

        assert service.seen_by(ada, _viewer()) is None
        assert service.seen_by(ada, _viewer(ada.id)).bracket == "25-34"
        assert service.seen_by(ada, _viewer(is_admin=True)).bracket == "25-34"
        host = _viewer(permissions=(MEMBER_WELCOME,))
        assert service.seen_by(ada, host).bracket == "18+"

    def test_shown_to_everyone_once_the_member_says_so(self, service, ada):
        service.update_own(ada.id, "25-34", True)
        assert service.seen_by(ada, _viewer()).bracket == "25-34"

    def test_never_in_the_user_s_own_json(self, service, ada):
        service.update_own(ada.id, "25-34", True)
        assert "25-34" not in str(ada.to_dict()) + str(ada.to_public_dict())


def test_club_counts_leave_the_small_brackets_out(db_session, service):
    db_session.query(User).update({"age_bracket": None}, synchronize_session=False)
    for bracket, count in (("15-17", 4), ("18+", 5), ("25-34", 6)):
        for _ in range(count):
            UserFactory(db_session).age_bracket = bracket
    UserFactory(db_session, not_player_as_of=now_utc()).age_bracket = "15-17"
    db_session.flush()

    assert service.club_counts() == [
        {"bracket": "18+", "label": "18 ans et plus", "n": 5},
        {"bracket": "25-34", "label": "25-34 ans", "n": 6},
    ]


class TestYearlyCheck:
    @pytest.fixture(autouse=True)
    def only_ada(self, db_session, ada):
        db_session.query(Todo).delete()
        db_session.query(User).update({"age_bracket": None}, synchronize_session=False)
        db_session.expire_all()
        ada.age_bracket = "15-17"
        ada.age_bracket_set_at = now_utc() - timedelta(days=366)
        db_session.flush()

    def test_one_task_a_year_lists_them(self, db_session, service):
        assert service.ask_about_minors() == 1
        [todo] = db_session.query(Todo).filter_by(source="age").all()
        assert [step.label for step in todo.steps] == ["Ada"]
        assert "Rappel annuel" in str(todo_message(todo))

        assert service.ask_about_minors() == 0
        todo.done_at = now_utc()
        assert service.ask_about_minors() == 0
        todo.created_at = now_utc() - timedelta(days=366)
        db_session.flush()
        assert service.ask_about_minors() == 1

    def test_a_confirmed_bracket_waits_another_year(self, service, ada):
        service.set_by_staff(ada.id, "15-17", HOST_ID)
        assert service.ask_about_minors() == 0

    def test_a_long_list_says_how_many_are_left(self, db_session):
        todo = TodoService().add_age_check([f"M{n}" for n in range(23)])
        assert len(todo.steps) == 20
        assert "3 autre(s)" in todo.body

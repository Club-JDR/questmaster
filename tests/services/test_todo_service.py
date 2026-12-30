"""Tests for TodoService: the admins' tasks, their message on Discord and their reminders."""

from dataclasses import replace
from datetime import timedelta
from io import BytesIO
from unittest.mock import call, patch

import pytest
from PIL import Image

from config.constants import EMBED_COLOR_RED, TODO_REPORT_STEP
from core.client.picture import Picture
from core.exceptions import (
    DiscordAPIError,
    NotFoundError,
    ProjectStateError,
    TodoStateError,
    ValidationError,
)
from core.models import (
    DiscordTask,
    Project,
    ProjectKind,
    System,
    Todo,
    TodoPicture,
    TodoRecap,
    TodoTemplate,
)
from core.repositories.todo import TodoFilters
from core.services.discord_outbox import DiscordOutboxService
from core.services.todo import (
    ProposedReply,
    TodoDraft,
    TodoEnding,
    TodoOrigin,
    TodoReply,
    TodoReport,
    TodoService,
    asked_system,
    due_reminder,
    todo_status,
)
from core.utils.timezone import now_utc, to_local
from core.utils.todo_message import reminder_text, steps_modal, task_button, today, todo_message
from tests.factories import UserFactory

ADMIN_CHANNEL = "900000000000000001"
ADMIN_ROLE = "900000000000000002"


@pytest.fixture
def service(db_session, mock_discord, test_app):
    """The service on an empty outbox, its messages numbered from ``msg-1``."""
    db_session.query(DiscordTask).filter_by(status="pending").delete()
    db_session.query(Todo).delete()
    db_session.query(TodoTemplate).delete()
    sent = iter(range(1, 100))
    mock_discord.create_message.side_effect = lambda *args, **kwargs: {"id": f"msg-{next(sent)}"}
    values = {"ADMIN_CHANNEL_ID": ADMIN_CHANNEL, "DISCORD_ADMIN_ROLE_ID": ADMIN_ROLE}
    with patch("core.services.setting.SettingsService.get", lambda self, key: values.get(key)):
        yield TodoService(outbox=DiscordOutboxService(discord_service=mock_discord))


@pytest.fixture
def ada(db_session):
    return UserFactory(db_session, name="Ada").id


@pytest.fixture
def bob(db_session):
    return UserFactory(db_session, name="Bob").id


def _actions(todo):
    return [entry.action for entry in todo.logs]


def _code(error):
    return error.value.code


def _labels(row):
    return [button["label"] for button in row["components"]]


class TestCreate:
    def test_a_task_with_its_subtasks_taken_at_once(self, service, ada):
        todo = service.create(
            TodoDraft("  Archiver  ", today(), ("Lister", " ", "Archiver"), True), ada
        )

        assert (todo.title, todo.body, todo.source) == ("Archiver", None, "manual")
        assert [step.label for step in todo.steps] == ["Lister", "Archiver"]
        assert (todo.assignee_id, todo_status(todo)) == (ada, "taken")
        assert _actions(todo) == ["created", "taken"]

    @pytest.mark.parametrize(
        ("draft", "field"),
        [
            (TodoDraft(" "), "title"),
            (TodoDraft(None), "title"),
            (TodoDraft("x" * 121), "title"),
            (TodoDraft("x", steps=("x" * 101,)), "steps"),
            (TodoDraft("x", steps=("a",) * 21), "steps"),
        ],
    )
    def test_refused(self, service, ada, draft, field):
        with pytest.raises(ValidationError) as error:
            service.create(draft, ada)
        assert error.value.field == field


class TestLifeCycle:
    def test_taken_by_one_admin_at_a_time(self, service, ada, bob):
        todo = service.create(TodoDraft("x"), ada)
        service.take(todo.id, ada)
        service.take(todo.id, ada)  # already theirs: not logged again
        with pytest.raises(TodoStateError) as error:
            service.take(todo.id, bob)
        assert _code(error) == "TODO_ALREADY_TAKEN"

        service.take(todo.id, bob, take_over=True)
        assert todo.assignee_id == bob
        assert _actions(todo) == ["created", "taken", "taken"]

    def test_given_back_by_who_took_it(self, service, ada, bob):
        todo = service.create(TodoDraft("x", take=True), ada)
        with pytest.raises(TodoStateError) as error:
            service.release(todo.id, bob)
        assert _code(error) == "TODO_NOT_YOURS"

        assert todo_status(service.release(todo.id, ada)) == "unassigned"

    def test_finishing_an_untaken_task_takes_it(self, service, ada):
        todo = service.finish(service.create(TodoDraft("x"), ada).id, ada)

        assert (todo_status(todo), todo.assignee_id, todo.done_by_id) == ("done", ada, ada)
        assert todo.logs[-1].detail is None

    def test_subtasks_left_need_force_and_are_logged(self, service, ada):
        todo = service.create(TodoDraft("x", steps=("a", "b", "c")), ada)
        with pytest.raises(TodoStateError) as error:
            service.finish(todo.id, ada)
        assert (_code(error), error.value.details["count"]) == ("TODO_STEPS_LEFT", 3)

        service.finish(todo.id, ada, TodoEnding({todo.steps[1].id}, force=True))
        assert [step.done for step in todo.steps] == [False, True, False]
        assert (todo.logs[-1].action, todo.logs[-1].detail) == ("finished", "2")

    def test_a_finished_task_only_takes_comments_until_reopened(self, service, ada, bob):
        todo = service.create(TodoDraft("x", steps=("a",)), ada)
        service.finish(todo.id, ada, TodoEnding(force=True))
        step = todo.steps[0].id
        for write in (
            lambda: service.take(todo.id, bob),
            lambda: service.release(todo.id, ada),
            lambda: service.finish(todo.id, ada),
            lambda: service.update(todo.id, ada, {"title": "y"}),
            lambda: service.add_step(todo.id, ada, "b"),
            lambda: service.set_step(todo.id, step, ada, True),
            lambda: service.remove_step(todo.id, step, ada),
            lambda: service.rename_step(todo.id, step, ada, "b"),
        ):
            with pytest.raises(TodoStateError) as error:
                write()
            assert _code(error) == "TODO_DONE"
        service.comment(todo.id, bob, "Merci")

        service.reopen(todo.id, bob)
        assert (todo.done_at, todo.done_by_id, todo.assignee_id) == (None, None, bob)
        with pytest.raises(TodoStateError) as error:
            service.reopen(todo.id, bob)
        assert _code(error) == "TODO_NOT_DONE"

    def test_an_unknown_task_or_subtask(self, service, ada):
        with pytest.raises(NotFoundError):
            service.take(0, ada)
        with pytest.raises(NotFoundError):
            service.get(0)
        todo = service.create(TodoDraft("x"), ada)
        with pytest.raises(NotFoundError):
            service.set_step(todo.id, 0, ada, True)


class TestChanges:
    def test_only_what_changes_is_logged(self, service, ada):
        todo = service.create(TodoDraft("x"), ada)
        service.update(todo.id, ada, {"title": "x", "due_on": None})
        assert _actions(todo) == ["created"]

        due = today() + timedelta(days=3)
        service.update(todo.id, ada, {"title": "z", "due_on": due})
        assert (todo.title, todo.due_on) == ("z", due)
        service.update(todo.id, ada, {"due_on": None})
        assert _actions(todo)[1:] == ["edited", "due_set", "due_removed"]
        assert todo.logs[2].detail == due.isoformat()

    def test_subtasks_are_added_ticked_and_removed(self, service, ada):
        todo = service.create(TodoDraft("x"), ada)
        service.add_step(todo.id, ada, " a ")
        service.add_step(todo.id, ada, "b")
        first, second = todo.steps
        service.set_step(todo.id, first.id, ada, True)
        service.set_steps(todo.id, ada, {second.id})
        assert [step.done for step in todo.steps] == [False, True]
        service.remove_step(todo.id, first.id, ada)

        assert [step.label for step in todo.steps] == ["b"]
        assert _actions(todo)[1:] == [
            "step_added",
            "step_added",
            "step_checked",
            "step_unchecked",
            "step_checked",
            "step_removed",
        ]

    def test_a_subtask_is_reworded_without_a_log_line(self, service, mock_discord, ada):
        todo = service.create(TodoDraft("x", steps=("Lister",)), ada)
        step = todo.steps[0]
        service.outbox.drain()

        service.rename_step(todo.id, step.id, ada, " Lister les salons ")

        assert step.label == "Lister les salons"
        assert _actions(todo) == ["created"]
        service.outbox.drain()
        assert (
            "☐ Lister les salons"
            in mock_discord.update_message.call_args.kwargs["embeds"][0]["description"]
        )
        with pytest.raises(ValidationError):
            service.rename_step(todo.id, step.id, ada, "  ")
        with pytest.raises(NotFoundError):
            service.rename_step(todo.id, 0, ada, "y")

    def test_twenty_subtasks_at_most(self, service, ada):
        todo = service.create(TodoDraft("x", steps=("a",) * 20), ada)
        with pytest.raises(ValidationError) as error:
            service.add_step(todo.id, ada, "b")
        assert _code(error) == "TODO_TOO_MANY_STEPS"

    @pytest.mark.parametrize("message", [None, "  ", "x" * 501])
    def test_a_comment_needs_a_text(self, service, ada, message):
        todo = service.create(TodoDraft("x"), ada)
        with pytest.raises(ValidationError):
            service.comment(todo.id, ada, message)


class TestLists:
    def _titles(self, service, **filters):
        return [t.title for t in service.list_paginated(TodoFilters(**filters), 1, 50).items]

    def test_by_deadline_then_oldest_those_to_take_first(self, service, ada):
        soon, late = today() + timedelta(days=1), today() - timedelta(days=1)
        service.create(TodoDraft("pris", due_on=late, take=True), ada)
        service.create(TodoDraft("ancien"), ada)
        service.create(TodoDraft("récent"), ada)
        service.create(TodoDraft("demain", due_on=soon), ada)
        service.create(TodoDraft("en retard", due_on=late), ada)

        assert self._titles(service) == ["en retard", "demain", "ancien", "récent", "pris"]

    def test_views_search_and_counts(self, service, ada, bob):
        service.create(TodoDraft("à prendre 100%"), ada)
        mine = service.create(TodoDraft("à moi", take=True), bob)
        service.comment(mine.id, ada, "Voir le règlement")
        done = service.finish(service.create(TodoDraft("finie"), ada).id, bob)

        assert self._titles(service, view="unassigned") == ["à prendre 100%"]
        assert self._titles(service, view="mine", user_id=bob) == ["à moi"]
        assert self._titles(service, view="done", done_by_id=bob) == [done.title]
        assert self._titles(service, view="done", done_by_id=ada) == []
        assert self._titles(service, source="report") == []
        assert self._titles(service, search="100%") == ["à prendre 100%"]
        assert self._titles(service, search="RÈGLEMENT") == ["à moi"]
        assert self._titles(service, search="bob") == ["à moi"]
        counts = service.counts(bob)
        assert [(user.id, count) for user, count in counts.pop("finishers")] == [(bob, 1)]
        assert counts == {"open": 2, "unassigned": 1, "mine": 1, "reports": 0, "done": 1}


class TestMessage:
    def test_posted_then_edited_then_removed(self, service, mock_discord, ada):
        todo = service.create(TodoDraft("x", steps=("a",)), ada)
        service.outbox.drain()

        sent = mock_discord.create_message.call_args
        assert sent.args == (ADMIN_CHANNEL,)
        embed = sent.kwargs["embeds"][0]
        assert embed["title"] == "x"
        assert embed["url"].endswith(f"/admin/todo/?tache={todo.id}")
        for text in ("☐ a", "À prendre · Créée à la main", f"<@{ada}>"):
            assert text in embed["description"]
        assert [b["label"] for b in sent.kwargs["components"][0]["components"]] == [
            "Prendre",
            "Terminer",
            "Cocher les sous-tâches",
            "Commenter",
            "Ouvrir dans QM",
        ]
        assert (todo.channel_id, todo.message_id) == (ADMIN_CHANNEL, "msg-1")

        service.take(todo.id, ada)
        service.comment(todo.id, ada, "Presque\nfini")
        service.outbox.drain()
        edited = mock_discord.update_message.call_args
        assert edited.args == ("msg-1", ADMIN_CHANNEL)
        assert edited.kwargs["content"] == ""
        description = edited.kwargs["embeds"][0]["description"]
        assert f"Prise par <@{ada}>" in description
        assert f"💬 <@{ada}> : Presque fini" in description
        labels = [b["label"] for b in edited.kwargs["components"][0]["components"]]
        assert "Prendre" not in labels

        service.finish(todo.id, ada, TodoEnding(force=True))
        service.outbox.drain()
        mock_discord.delete_message.assert_called_once_with("msg-1", ADMIN_CHANNEL)
        assert todo.message_id is None
        service.reopen(todo.id, ada)
        service.outbox.drain()
        assert todo.message_id == "msg-2"

    def test_a_message_deleted_by_hand_is_posted_again(self, service, mock_discord, ada):
        todo = service.create(TodoDraft("x"), ada)
        service.outbox.drain()
        mock_discord.update_message.side_effect = DiscordAPIError("Unknown", status_code=404)

        service.take(todo.id, ada)
        service.outbox.drain()

        assert todo.message_id == "msg-2"

    def test_another_failure_is_retried_not_posted_twice(self, service, mock_discord, ada):
        todo = service.create(TodoDraft("x"), ada)
        service.outbox.drain()
        mock_discord.update_message.side_effect = DiscordAPIError("Down", status_code=503)

        service.take(todo.id, ada)
        service.outbox.drain()

        assert mock_discord.create_message.call_count == 1
        assert service.outbox.count_by_status()["pending"] == 1

    def test_the_fullest_task_stays_within_discords_limit(self, service, mock_discord, ada):
        origin = replace(ORIGIN, text="b\n" * 2000)
        todo = service.create(TodoDraft("x" * 120, today(), ("s" * 100,) * 20, False, origin), ada)
        service.comment(todo.id, ada, "c" * 500)
        service.comment(todo.id, ada, "c" * 500)
        service.outbox.drain()

        embed = mock_discord.create_message.call_args.kwargs["embeds"][0]
        assert len(embed["description"]) <= 4096
        assert "💬" in embed["description"]
        groups = [row["component"] for row in steps_modal(todo)["components"]]
        assert [len(group["options"]) for group in groups] == [10, 10]

    def test_without_an_admin_channel_nothing_is_posted(self, service, mock_discord, ada):
        with patch("core.services.setting.SettingsService.get", return_value=None):
            todo = service.create(TodoDraft("x"), ada)
            service.outbox.drain()

        mock_discord.create_message.assert_not_called()
        assert todo.message_id is None


class TestReminders:
    def _todo(self, *, due=None, changed=0, reminded=None):
        """A task due in, changed and reminded some days ago."""
        now = now_utc()
        return Todo(
            title="x",
            due_on=None if due is None else today() + timedelta(days=due),
            changed_at=now - timedelta(days=changed),
            reminded_at=None if reminded is None else now - timedelta(days=reminded),
        )

    @pytest.mark.parametrize(
        ("task", "reason"),
        [
            ({"due": 3}, None),
            ({"due": 2}, "soon"),
            ({"due": 0}, "soon"),
            ({"due": 1, "reminded": 1}, None),
            ({"due": 0, "reminded": 0}, None),
            ({"due": -1, "reminded": 3}, "late"),
            ({"due": -1, "reminded": 1}, "late"),
            ({"due": -5}, "late"),
            ({"due": -2, "reminded": 1}, None),
            ({"due": -30, "changed": 30, "reminded": 29}, None),
            ({"changed": 6}, None),
            ({"changed": 7}, "idle"),
            ({"changed": 9, "reminded": 2}, None),
            ({"changed": 14, "reminded": 7}, "idle"),
            ({"changed": 1, "reminded": 8}, None),
        ],
    )
    def test_when(self, task, reason):
        assert due_reminder(self._todo(**task), today()) == reason

    @pytest.mark.parametrize(
        ("task", "text"),
        [
            ({"due": 2}, "Rappel : date limite dans 2 jours."),
            ({"due": 1}, "Rappel : date limite demain."),
            ({"due": 0}, "Rappel : date limite aujourd'hui."),
            ({"due": -1}, "Rappel : date limite dépassée."),
            ({"changed": 8}, "Rappel : aucun changement depuis 8 jours."),
        ],
    )
    def test_says_why(self, task, text):
        assert reminder_text(self._todo(**task)) == text

    def test_posted_again_mentioning_who_took_it(self, service, mock_discord, ada):
        late = today() - timedelta(days=1)
        todo = service.create(TodoDraft("x", due_on=late, take=True), ada)
        service.outbox.drain()
        changed = todo.changed_at

        assert service.remind_due() == 1
        service.outbox.drain()

        sent = mock_discord.create_message.call_args.kwargs
        assert sent["content"] == f"<@{ada}> Rappel : date limite dépassée."
        assert sent["allowed_mentions"] == {"parse": [], "users": [ada]}
        assert sent["embeds"][0]["color"] == EMBED_COLOR_RED
        mock_discord.delete_message.assert_called_once_with("msg-1", ADMIN_CHANNEL)
        assert todo.message_id == "msg-2"
        assert todo.changed_at == changed
        assert (todo.logs[-1].action, todo.logs[-1].detail) == ("reminded", "late")
        assert todo.logs[-1].user_id is None
        assert service.remind_due() == 0  # once

    def test_the_role_is_mentioned_when_nobody_took_it(self, service, mock_discord, ada):
        service.create(TodoDraft("x", due_on=today()), ada)
        service.remind_due()
        service.outbox.drain()

        sent = mock_discord.create_message.call_args.kwargs
        assert sent["content"].startswith(f"<@&{ADMIN_ROLE}> ")
        assert sent["allowed_mentions"] == {"parse": [], "roles": [ADMIN_ROLE]}

    def test_a_new_deadline_is_recalled_anew(self, service, ada):
        todo = service.create(TodoDraft("x", due_on=today()), ada)
        assert service.remind_due() == 1
        service.update(todo.id, ada, {"due_on": today() + timedelta(days=1)})
        assert service.remind_due() == 1

    def test_none_once_finished_meanwhile(self, service, mock_discord, ada):
        todo = service.create(TodoDraft("x", due_on=today()), ada)
        service.remind_due()
        service.finish(todo.id, ada)
        service.outbox.drain()

        mock_discord.create_message.assert_not_called()
        assert service.remind_due() == 0


ORIGIN = TodoOrigin("900000000000000010", "900000000000000011", "Loup")


class TestFromAMessage:
    """A task made from a member's message: the link, the mark, the reply."""

    @pytest.fixture(autouse=True)
    def download(self):
        """No picture can be downloaded, unless the test says otherwise."""
        with patch("core.services.discord_outbox.download_picture", return_value=None) as download:
            yield download

    @pytest.fixture
    def todo(self, service, mock_discord, ada):
        service.save_reply(ada, "Et voilà !", "https://exemple.org/dragon.gif")
        return service.create(TodoDraft("Renommer", origin=ORIGIN), ada)

    def _reply(self, service, mock_discord, todo, admin, **reply):
        """What the bot answers once the admin finishes the task."""
        service.finish(todo.id, admin, TodoEnding(reply=TodoReply(**reply)))
        service.outbox.drain()
        return mock_discord.create_message.call_args

    def test_one_task_per_message_finished_or_not(self, service, todo, ada, bob):
        assert (todo.source, todo.origin_author) == ("message", "Loup")
        service.finish(todo.id, ada)

        with pytest.raises(TodoStateError) as error:
            service.create(TodoDraft("encore", origin=ORIGIN), bob)

        assert (_code(error), error.value.details) == ("TODO_MESSAGE_KNOWN", {"id": todo.id})

    def test_two_admins_at_once_make_one_task(self, service, todo, bob):
        with (
            patch.object(service, "_check_new", side_effect=[None, TodoStateError("x")]),
            pytest.raises(TodoStateError),
        ):
            service.create(TodoDraft("encore", origin=ORIGIN), bob)

    def test_its_message_links_to_the_members(self, service, mock_discord, ada):
        values = {"ADMIN_CHANNEL_ID": ADMIN_CHANNEL, "DISCORD_GUILD_ID": "900000000000000009"}
        with patch("core.services.setting.SettingsService.get", lambda self, key: values.get(key)):
            service.create(TodoDraft("x", origin=ORIGIN), ada)
            service.outbox.drain()

        embed = mock_discord.create_message.call_args.kwargs["embeds"][0]
        url = (
            "https://discord.com/channels/900000000000000009/900000000000000010/900000000000000011"
        )
        assert f"[Voir le message]({url})" in embed["description"]
        assert "Message Discord de Loup" in embed["description"]

    def test_noted_once_it_is_a_task(self, service, mock_discord, todo):
        service.outbox.drain()

        assert mock_discord.set_own_reaction.call_args_list == [
            call(ORIGIN.message_id, ORIGIN.channel_id, "\U0001f5d2\ufe0f", True),
            call(ORIGIN.message_id, ORIGIN.channel_id, "👀", False),
        ]

    def test_marked_while_someone_has_it(self, service, mock_discord, todo, ada, bob):
        mark = mock_discord.set_own_reaction
        service.outbox.drain()
        mark.reset_mock()

        service.take(todo.id, ada)
        service.outbox.drain()
        mark.assert_called_with(ORIGIN.message_id, ORIGIN.channel_id, "👀", True)
        service.take(todo.id, bob, take_over=True)
        service.outbox.drain()
        assert mark.call_count == 2
        service.release(todo.id, bob)
        service.outbox.drain()
        assert mark.call_args.args[-1] is False

    def test_a_mark_discord_refuses_is_given_up(self, service, mock_discord, todo, ada):
        mock_discord.set_own_reaction.side_effect = DiscordAPIError("Unknown", status_code=404)
        service.take(todo.id, ada)
        service.outbox.drain()
        assert service.outbox.count_by_status().get("failed", 0) == 0

    def test_answered_under_the_admins_name(self, service, mock_discord, todo, ada):
        profile = {"name": "Ada", "avatar": "/static/img/avatar.webp"}
        with patch("core.models.user.get_user_profile", return_value=profile):
            sent = self._reply(service, mock_discord, todo, ada, text=" Et voilà ! ", gif=True)

        assert sent.args == (ORIGIN.channel_id,)
        assert sent.kwargs["reply_to"] == ORIGIN.message_id
        assert sent.kwargs["allowed_mentions"] == {"parse": [], "replied_user": True}
        assert sent.kwargs["content"] is None
        embed = sent.kwargs["embeds"][0]
        assert embed["author"]["name"] == "Ada"
        assert embed["author"]["icon_url"].startswith("http")
        assert embed["description"] == "Et voilà !"
        assert embed["image"] == {"url": "https://exemple.org/dragon.gif"}
        assert _actions(todo)[-2:] == ["replied", "finished"]

    def test_its_gif_is_uploaded(self, service, mock_discord, todo, ada, download):
        download.return_value = Picture("reponse.gif", b"GIF89a", "image/gif")

        sent = self._reply(service, mock_discord, todo, ada, gif=True)

        download.assert_called_once_with("https://exemple.org/dragon.gif")
        assert sent.kwargs["picture"] is download.return_value
        assert sent.kwargs["embeds"][0]["image"] == {"url": "attachment://reponse.gif"}

    def test_a_gifs_page_is_left_to_discords_preview(
        self, service, mock_discord, todo, ada, download
    ):
        page = "https://tenor.com/view/dragon-gif-123"
        service.save_reply(ada, None, page)

        sent = self._reply(service, mock_discord, todo, ada, gif=True)

        download.assert_not_called()
        assert sent.kwargs["content"] == page
        assert "image" not in sent.kwargs["embeds"][0]

    def test_the_clubs_gif_stands_in(self, service, mock_discord, todo, bob):
        sent = self._reply(service, mock_discord, todo, bob, gif=True)
        assert sent.kwargs["embeds"][0]["image"]["url"].endswith("/static/img/todo-done.gif")
        assert sent.kwargs["embeds"][0]["image"]["url"].startswith("http")

    def test_nothing_to_say_answers_nothing(self, service, mock_discord, todo, ada):
        service.outbox.drain()
        service.finish(todo.id, ada, TodoEnding(reply=TodoReply(" ")))
        service.outbox.drain()
        mock_discord.create_message.assert_called_once()  # the task's own message
        assert todo.reply is None

    def test_answered_once_even_reopened(self, service, mock_discord, todo, ada):
        self._reply(service, mock_discord, todo, ada, text="Fait")
        service.reopen(todo.id, ada)
        service.finish(todo.id, ada, TodoEnding(reply=TodoReply("Encore")))
        assert todo.reply["text"] == "Fait"
        assert _actions(todo).count("replied") == 1

    def test_the_admin_is_told_when_the_message_is_gone(self, service, mock_discord, todo, ada):
        service.outbox.drain()
        answers = [DiscordAPIError("Unknown message", status_code=400), {"id": "m"}]
        mock_discord.create_message.side_effect = answers

        sent = self._reply(service, mock_discord, todo, ada, text="Fait")

        assert sent.args == (ADMIN_CHANNEL,)
        assert sent.kwargs["content"].startswith(f"<@{ada}> [« Renommer »](")
        assert sent.kwargs["allowed_mentions"] == {"parse": [], "users": [ada]}
        assert (todo_status(todo), todo.logs[-1].action) == ("done", "reply_failed")

    def test_a_discord_outage_is_retried(self, service, mock_discord, todo, ada):
        service.outbox.drain()
        mock_discord.create_message.side_effect = DiscordAPIError("Down", status_code=503)
        self._reply(service, mock_discord, todo, ada, text="Fait")
        assert service.outbox.count_by_status()["pending"] == 1
        assert todo.logs[-1].action == "finished"


class TestUsualReply:
    def test_the_clubs_gif_until_something_is_set(self, service, ada):
        club = "/static/img/todo-done.gif"
        assert service.proposed_reply(ada) == ProposedReply(None, None, club)
        assert service.save_reply(ada, " Fait ", "") == ProposedReply("Fait", None, None)
        gif = "https://exemple.org/a.gif"
        assert service.save_reply(ada, "", gif) == ProposedReply(None, gif, gif)
        assert service.save_reply(ada, None, None).gif == club

    @pytest.mark.parametrize(
        ("text", "gif_url", "field"),
        [
            ("x" * 501, None, "text"),
            (None, "http://exemple.org/a.gif", "gif_url"),
            (None, "javascript:alert(1)", "gif_url"),
            (None, "https://", "gif_url"),
            (None, "https://[", "gif_url"),
            (None, "https://exemple.org/a b.gif", "gif_url"),
            (None, "https://exemple.org/" + "a" * 500, "gif_url"),
        ],
    )
    def test_refused(self, service, ada, text, gif_url, field):
        with pytest.raises(ValidationError) as error:
            service.save_reply(ada, text, gif_url)
        assert error.value.field == field


class TestTemplates:
    @pytest.fixture
    def sanction(self, service):
        return service.templates.create(
            {
                "name": "Personne",
                "origins": ["report_person"],
                "keywords": [],
                "steps": ["Contacter les témoins", TODO_REPORT_STEP],
                "button_label": "Sanctionner",
                "button_url": "/admin/infractions/user/{personne}",
            }
        )

    @pytest.fixture
    def system(self, service):
        return service.templates.create(
            {
                "name": "Système",
                "origins": ["message"],
                "keywords": ["système"],
                "steps": ["Vérifier", "créer le SYSTEME"],
                "button_label": "Créer le système",
                "button_url": "/admin/systems/new?tache={tache}",
            }
        )

    @pytest.fixture
    def request_todo(self, service, system, ada):
        origin = TodoOrigin("20", "900000000000000031", "Loup", "Ajoutez le système Mausritter")
        draft = TodoDraft("Mausritter", steps=tuple(system.steps), origin=origin)
        return service.create(replace(draft, template_id=system.id), ada)

    def test_a_report_gets_its_subtasks_and_button(self, service, sanction, ada, bob):
        about_bob = service.report(TodoReport("Signalement", "Propos", ada, bob))
        assert [step.label for step in about_bob.steps] == [
            TODO_REPORT_STEP,
            "Contacter les témoins",
        ]
        message = todo_message(about_bob)
        (button,) = message["components"][1]["components"]
        assert button["label"] == "Sanctionner"
        assert button["url"].endswith(f"/admin/infractions/user/{bob}")
        assert "Modérer la personne" not in message["embeds"][0]["description"]

        for other in (
            TodoReport("Signalement", "x", ada),
            TodoReport("Remerciement", "x", ada, bob, origin="report_thanks"),
        ):
            todo = service.report(other)
            assert ([step.label for step in todo.steps], todo.button) == ([TODO_REPORT_STEP], None)

    def test_no_sanction_button_without_an_account(self, service, sanction, ada):
        todo = service.report(TodoReport("Signalement", "x", ada, "77"))
        rows = todo_message(todo)["components"]
        assert (task_button(todo), _labels(rows[1])) == (None, ["Ouvrir un post de modération"])

    def test_the_button_stays_out_when_the_template_did_not_fit(self, service, system, ada):
        draft = TodoDraft("x", steps=("Autre chose",), template_id=system.id)
        assert service.create(draft, ada).button is None
        assert service.create(replace(draft, template_id=0), ada).button is None

    def test_the_message_is_quoted(self, request_todo):
        text = "> Ajoutez le système Mausritter"
        assert todo_message(request_todo)["embeds"][0]["description"].startswith(text)

    def test_the_pictures_are_copied_then_dropped(self, service, system, ada, db_session):
        sent = tuple({"name": f"{n}.png", "url": f"https://a.fr/{n}"} for n in range(6))
        origin = TodoOrigin("20", "900000000000000032", "Loup", "Un système", sent)
        draft = TodoDraft("x", steps=tuple(system.steps), origin=origin, template_id=system.id)
        todo = service.create(draft, ada)
        assert len(todo.pictures) == 4

        png = BytesIO()
        Image.new("RGB", (800, 400)).save(png, "PNG")
        found = [Picture("a.png", png.getvalue(), "image/png"), None]
        found += [Picture("b.png", b"not a picture", "image/png")] * 2
        with patch("core.services.discord_outbox.download_picture", side_effect=found):
            service.outbox.drain()

        (kept,) = service.pictures(todo.id)
        assert kept.content == png.getvalue()
        assert Image.open(BytesIO(kept.preview)).size == (320, 160)
        service.finish(todo.id, ada, TodoEnding(force=True))
        assert db_session.query(TodoPicture).filter_by(todo_id=todo.id).count() == 0

    def test_told_once_that_its_system_exists(self, service, request_todo, ada, db_session):
        assert asked_system(request_todo) == {"name": "Mausritter", "reference_url": None}
        (button,) = todo_message(request_todo)["components"][1]["components"]
        assert button["url"].endswith(f"/admin/systems/new?tache={request_todo.id}")

        system = db_session.query(System).first()
        todo = service.system_created(request_todo.id, ada, system.id)

        assert [step.done for step in todo.steps] == [False, True]
        assert todo.links[-1] == {"kind": "system", "url": f"/admin/systems/{system.id}/edit"}
        assert _actions(todo) == ["created", "system_created", "step_checked"]
        rows = todo_message(todo)["components"]
        assert (asked_system(todo), _labels(rows[1])) == (None, ["Ouvrir un post de modération"])
        with pytest.raises(TodoStateError) as error:
            service.system_created(todo.id, ada, system.id)
        assert _code(error) == "TODO_NO_SYSTEM"
        with pytest.raises(NotFoundError):
            service.system_created(todo.id, ada, 0)


class TestPrune:
    def test_a_year_after_its_end_a_task_is_only_counted(self, service, db_session, ada, bob):
        db_session.query(TodoRecap).delete()
        old = now_utc() - timedelta(days=366)
        for title, admin in (("a", ada), ("b", ada), ("c", bob)):
            todo = service.finish(service.create(TodoDraft(title), ada).id, admin)
            service.comment(todo.id, ada, "Vu")
            todo.done_at = old
        recent = service.finish(service.create(TodoDraft("récente"), ada).id, ada)
        recent.done_at = now_utc() - timedelta(days=364)
        still_open = service.create(TodoDraft("ouverte"), ada)
        still_open.created_at = old - timedelta(days=100)

        assert service.prune() == 3
        assert service.prune() == 0

        assert {todo.title for todo in db_session.query(Todo)} == {"récente", "ouverte"}
        month = to_local(old).date().replace(day=1)
        rows = {(r.user_id, r.month, r.source, r.count) for r in db_session.query(TodoRecap)}
        assert rows == {(ada, month, "manual", 2), (bob, month, "manual", 1)}

    def test_the_next_day_adds_to_the_same_count(self, service, db_session, ada):
        db_session.query(TodoRecap).delete()
        old = to_local(now_utc() - timedelta(days=400)).replace(day=15)
        for _ in range(2):
            service.finish(service.create(TodoDraft("x"), ada).id, ada).done_at = old
            service.prune()
        assert [row.count for row in db_session.query(TodoRecap)] == [2]


class TestModerationPost:
    FORUM = "900000000000000050"

    @pytest.fixture
    def forum(self, service, mock_discord):
        """A moderation forum configured, its posts numbered from ``post-1``."""
        posted = iter(range(1, 100))
        mock_discord.create_forum_post.side_effect = lambda *args: {"id": f"post-{next(posted)}"}
        values = {
            "ADMIN_CHANNEL_ID": ADMIN_CHANNEL,
            "DISCORD_GUILD_ID": "900000000000000099",
            "MODERATION_FORUM_ID": self.FORUM,
            "MODERATION_POST_PREFIX": "[Modo]",
        }
        with patch("core.services.setting.SettingsService.get", lambda self, key: values.get(key)):
            yield mock_discord.create_forum_post

    def test_a_message_opens_a_post_naming_its_author(self, service, forum, ada):
        origin = TodoOrigin("20", "900000000000000041", "Loup", "Tu es nul", author_id="66")
        todo = service.create(TodoDraft("Insulte", origin=origin), ada)

        service.open_moderation_post(todo.id, ada)
        service.outbox.drain()

        ((forum_id, name, message),) = [call.args for call in forum.call_args_list]
        assert (forum_id, name) == (self.FORUM, "[Modo] Loup")
        assert "**Personne concernée :** Loup · <@66> · ID `66`" in message["content"]
        assert f"tache={todo.id}" in message["content"]
        assert "> Tu es nul" in message["content"]
        assert message["allowed_mentions"] == {"parse": []}
        assert _actions(todo)[-1] == "moderation_post"
        url = "https://discord.com/channels/900000000000000099/post-1"
        assert {"kind": "moderation", "url": url} in todo.links
        description = todo_message(todo)["embeds"][0]["description"]
        assert f"[Voir le post de modération]({url})" in description

    def test_a_report_names_the_person_reported(self, service, forum, ada, db_session):
        bob = UserFactory(db_session, name="Bob").id
        todo = service.report(TodoReport("Signalement", "Propos", ada, bob))

        service.open_moderation_post(todo.id, ada)
        profile = {"name": "Bob", "avatar": "/a"}
        with patch("core.models.user.get_user_profile", return_value=profile):
            service.outbox.drain()

        (_, name, message) = forum.call_args.args
        assert name == "[Modo] Bob"
        assert f"<@{bob}> · ID `{bob}`" in message["content"]

    def test_once_only_and_on_a_member_s_task_only(self, service, forum, ada):
        todo = service.report(TodoReport("Signalement", "x", ada))
        manual = service.create(TodoDraft("Ranger"), ada)

        service.open_moderation_post(todo.id, ada)
        with pytest.raises(TodoStateError) as again:
            service.open_moderation_post(todo.id, ada)
        with pytest.raises(TodoStateError) as other:
            service.open_moderation_post(manual.id, ada)
        assert (_code(again), _code(other)) == ("TODO_NO_MODERATION", "TODO_NO_MODERATION")
        service.outbox.drain()
        service.outbox.drain()
        assert forum.call_count == 1
        assert forum.call_args.args[1] == "[Modo] Signalement"

    def test_refused_without_a_forum_and_once_finished(self, service, ada):
        todo = service.report(TodoReport("Signalement", "x", ada))
        with pytest.raises(TodoStateError) as no_forum:
            service.open_moderation_post(todo.id, ada)
        service.finish(todo.id, ada, TodoEnding(force=True))
        with pytest.raises(TodoStateError) as done:
            service.open_moderation_post(todo.id, ada)
        assert (_code(no_forum), _code(done)) == ("TODO_NO_FORUM", "TODO_DONE")


class TestProjectTasks:
    """A task made for one of the admins' projects."""

    @pytest.fixture
    def project(self, db_session, service):
        made = Project(title="Convention", kind=ProjectKind(name="Essai des tâches"))
        db_session.add(made)
        db_session.flush()
        return made

    def test_linked_to_its_project_and_logged_there(self, service, mock_discord, project, ada):
        todo = service.create(TodoDraft("Demander le devis", project_id=project.id), ada)
        service.outbox.drain()

        assert todo.project_id == project.id
        assert project.tasks == [todo]
        assert {"kind": "project", "url": f"/admin/projets/?projet={project.id}"} in todo.links
        assert (project.logs[-1].action, project.logs[-1].detail) == (
            "task_added",
            "Demander le devis",
        )
        embed = mock_discord.create_message.call_args.kwargs["embeds"][0]
        assert f"/admin/projets/?projet={project.id})" in embed["description"]
        assert "[Voir le projet](" in embed["description"]

    def test_refused_for_an_ended_or_unknown_project(self, service, project, ada):
        project.status = "done"
        with pytest.raises(ProjectStateError) as error:
            service.create(TodoDraft("x", project_id=project.id), ada)
        assert _code(error) == "PROJECT_CLOSED"
        with pytest.raises(NotFoundError):
            service.create(TodoDraft("x", project_id=project.id + 1000), ada)

    def test_finished_it_is_in_its_project_log(self, service, project, ada):
        todo = service.create(TodoDraft("Réserver la salle", project_id=project.id), ada)

        service.finish(todo.id, ada)

        assert (project.logs[-1].action, project.logs[-1].detail, project.logs[-1].user_id) == (
            "task_done",
            "Réserver la salle",
            ada,
        )

    def test_added_and_finished_it_is_written_in_its_project_post(
        self, service, mock_discord, project, ada
    ):
        project.post_id = "777"
        todo = service.create(
            TodoDraft("Réserver la salle", project_id=project.id, in_channel=False), ada
        )
        service.outbox.drain()
        service.finish(todo.id, ada)
        service.outbox.drain()

        lines = [
            call.kwargs["content"]
            for call in mock_discord.create_message.call_args_list
            if call.args == ("777",)
        ]
        assert lines == [
            f"📝 Tâche « Réserver la salle » ajoutée par <@{ada}>.",
            f"✅ Tâche « Réserver la salle » terminée par <@{ada}>.",
        ]
        assert mock_discord.create_message.call_count == 2

    def test_not_recalled_while_its_project_is_on_hold(self, service, project, ada):
        todo = service.create(TodoDraft("Devis", due_on=today(), project_id=project.id), ada)
        project.status = "paused"

        assert service.remind_due() == 0

        project.status = "active"
        assert service.remind_due() == 1
        assert todo.reminded_at is not None

    def test_past_its_day_it_is_in_its_project_log(self, service, project, ada):
        late = today() - timedelta(days=1)
        service.create(TodoDraft("Devis", due_on=late, project_id=project.id), ada)

        service.remind_due()

        assert (project.logs[-1].action, project.logs[-1].detail, project.logs[-1].user_id) == (
            "task_late",
            "Devis",
            None,
        )
        service.remind_due()  # recalled once: written once
        assert [log.action for log in project.logs].count("task_late") == 1

    def test_never_due_after_its_project_deadline(self, service, project, ada):
        project.due_on = today() + timedelta(days=10)
        later = today() + timedelta(days=12)
        with pytest.raises(ProjectStateError) as error:
            service.create(TodoDraft("Devis", due_on=later, project_id=project.id), ada)
        assert _code(error) == "TASK_AFTER_DEADLINE"
        assert error.value.details["due_on"] == project.due_on.isoformat()

        todo = service.create(
            TodoDraft("Devis", due_on=later, project_id=project.id, move_deadline=True), ada
        )

        assert project.due_on == later == todo.due_on
        assert (project.logs[-2].action, project.logs[-2].detail) == ("due_set", later.isoformat())

    def test_its_new_day_stays_within_its_project_deadline(self, service, project, ada):
        project.due_on = today() + timedelta(days=10)
        todo = service.create(TodoDraft("Devis", project_id=project.id), ada)
        later = today() + timedelta(days=12)
        with pytest.raises(ProjectStateError) as error:
            service.update(todo.id, ada, {"due_on": later})
        assert _code(error) == "TASK_AFTER_DEADLINE"

        service.update(todo.id, ada, {"due_on": today() + timedelta(days=10)})  # on the day: fits
        service.update(todo.id, ada, {"due_on": later, "move_deadline": True})

        assert project.due_on == later == todo.due_on

    def test_any_day_without_a_deadline_or_once_ended(self, service, project, ada):
        todo = service.create(TodoDraft("Devis", project_id=project.id), ada)
        service.update(todo.id, ada, {"due_on": today() + timedelta(days=30)})
        project.due_on, project.status = today(), "done"

        service.update(todo.id, ada, {"due_on": today() + timedelta(days=40)})

        assert project.due_on == today()

    def test_kept_out_of_the_channel_when_asked(self, service, mock_discord, project, ada):
        draft = TodoDraft("Devis", project_id=project.id, in_channel=False)
        todo = service.create(draft, ada)
        service.outbox.drain()
        assert (todo.in_channel, todo.message_id) == (False, None)
        mock_discord.create_message.assert_not_called()

        service.update(todo.id, ada, {"in_channel": True})
        service.outbox.drain()
        assert todo.message_id == "msg-1"
        todo.due_on = today()
        service.remind_due()  # queued, then out of the channel before it is sent
        service.update(todo.id, ada, {"in_channel": False})
        service.outbox.drain()
        mock_discord.delete_message.assert_called_once_with("msg-1", ADMIN_CHANNEL)
        assert mock_discord.create_message.call_count == 1
        assert todo.message_id is None
        assert _actions(todo)[-3:] == ["posted", "reminded", "unposted"]

    def test_a_task_of_no_project_is_always_in_the_channel(self, service, ada):
        todo = service.create(TodoDraft("x", in_channel=False), ada)
        service.update(todo.id, ada, {"in_channel": False})
        assert todo.in_channel is True
        assert _actions(todo) == ["created"]

    def test_out_of_the_channel_it_is_recalled_in_its_project_post(
        self, service, mock_discord, project, ada
    ):
        project.post_id, project.lead_id = "post-1", ada
        draft = TodoDraft("Devis", due_on=today(), project_id=project.id, in_channel=False)
        todo = service.create(draft, ada)
        service.outbox.drain()

        assert service.remind_due() == 1
        service.outbox.drain()

        sent = mock_discord.create_message.call_args
        assert sent.args == ("post-1",)
        assert sent.kwargs["content"].startswith(f"<@{ada}> ⏰ Tâche « Devis » : date limite <t:")
        assert f"/admin/todo/?tache={todo.id})" in sent.kwargs["content"]
        assert sent.kwargs["allowed_mentions"] == {"users": [ada]}
        assert todo.message_id is None

    def test_out_of_the_channel_it_is_never_recalled_for_being_idle(self, service, project, ada):
        draft = TodoDraft("Devis", project_id=project.id, in_channel=False)
        todo = service.create(draft, ada)
        todo.changed_at = now_utc() - timedelta(days=30)

        assert service.remind_due() == 0

    def test_kept_with_its_project_a_year_after_its_end(self, service, db_session, project, ada):
        db_session.query(TodoRecap).delete()
        todo = service.finish(service.create(TodoDraft("x", project_id=project.id), ada).id, ada)
        todo.done_at = now_utc() - timedelta(days=400)

        assert service.prune() == 0
        assert db_session.get(Todo, todo.id) is todo


class TestProjectTaskOrder:
    """« Après… »: a project's task waiting on others of its project."""

    @pytest.fixture
    def project(self, db_session, service):
        made = Project(title="Convention", kind=ProjectKind(name="Essai de l'ordre"))
        db_session.add(made)
        db_session.flush()
        return made

    @pytest.fixture
    def task(self, service, project, ada):
        def make(title, **fields):
            fields.setdefault("in_channel", True)
            return service.create(TodoDraft(title, project_id=project.id, **fields), ada)

        return make

    def test_posted_once_the_last_task_it_waits_on_is_done(self, service, mock_discord, task, ada):
        devis, salle = task("Devis"), task("Salle")
        service.outbox.drain()
        affiche = task("Affiche", after=(devis.id, salle.id))
        service.outbox.drain()
        assert (affiche.blockers, affiche.message_id) == ([devis, salle], None)
        assert _actions(affiche) == ["created", "after_set"]
        assert affiche.logs[-1].detail == "Devis\nSalle"

        service.finish(devis.id, ada)
        service.outbox.drain()
        assert affiche.message_id is None
        service.finish(salle.id, ada)
        service.outbox.drain()

        assert affiche.message_id is not None
        assert (affiche.logs[-1].action, affiche.logs[-1].detail) == ("unblocked", "Salle")

    def test_out_of_the_channel_it_stays_out_once_free(self, service, task, ada):
        devis = task("Devis")
        affiche = task("Affiche", after=(devis.id,), in_channel=False)
        service.finish(devis.id, ada)
        service.outbox.drain()

        assert affiche.message_id is None

    def test_waiting_again_its_message_leaves_the_channel(self, service, mock_discord, task, ada):
        devis = task("Devis")
        affiche = task("Affiche", after=(devis.id,))
        service.finish(devis.id, ada)
        service.outbox.drain()
        posted = affiche.message_id

        service.reopen(devis.id, ada)
        service.outbox.drain()

        mock_discord.delete_message.assert_any_call(posted, ADMIN_CHANNEL)
        assert affiche.message_id is None

    def test_set_from_its_pencil_its_message_leaves_or_comes(self, service, task, ada):
        devis, affiche = task("Devis"), task("Affiche")
        service.outbox.drain()
        assert affiche.message_id is not None

        service.update(affiche.id, ada, {"after": [devis.id]})
        service.outbox.drain()
        assert affiche.message_id is None
        service.update(affiche.id, ada, {"after": []})
        service.outbox.drain()

        assert affiche.message_id is not None
        assert _actions(affiche)[-2:] == ["after_set", "after_set"]
        assert affiche.logs[-1].detail is None
        service.update(affiche.id, ada, {"after": []})
        assert _actions(affiche)[-1] == "after_set"  # unchanged: not logged again

    def test_not_recalled_while_it_waits(self, service, task):
        devis = task("Devis")
        affiche = task("Affiche", due_on=today(), after=(devis.id,))
        affiche.changed_at = devis.changed_at = now_utc() - timedelta(days=30)

        assert service.remind_due() == 1  # « Devis », idle
        assert "reminded" not in _actions(affiche)

    def test_finished_while_it_waits_only_when_forced(self, service, task, ada):
        devis = task("Devis")
        affiche = task("Affiche", after=(devis.id,))

        with pytest.raises(TodoStateError) as refused:
            service.finish(affiche.id, ada)
        assert (_code(refused), refused.value.details) == ("TODO_BLOCKED", {"titles": ["Devis"]})
        service.finish(affiche.id, ada, TodoEnding(force=True))
        assert affiche.done_at is not None

    def test_only_on_tasks_of_its_project(self, service, db_session, task, ada):
        other = Project(title="Autre", kind=ProjectKind(name="Essai de l'ordre bis"))
        db_session.add(other)
        db_session.flush()
        stranger = service.create(TodoDraft("Ailleurs", project_id=other.id), ada)
        loose = service.create(TodoDraft("Sans projet"), ada)
        affiche = task("Affiche")

        for blocker in (stranger, loose, affiche):
            with pytest.raises(ValidationError) as refused:
                service.update(affiche.id, ada, {"after": [blocker.id]})
            assert _code(refused) == "TODO_BLOCKER_INVALID"
        with pytest.raises(ValidationError) as refused:
            service.create(TodoDraft("x", after=(affiche.id,)), ada)
        assert _code(refused) == "TODO_BLOCKER_INVALID"
        with pytest.raises(NotFoundError):
            service.update(affiche.id, ada, {"after": [affiche.id + 1000]})

    def test_never_in_a_circle(self, service, task, ada):
        devis = task("Devis")
        salle = task("Salle", after=(devis.id,))
        affiche = task("Affiche", after=(salle.id,))

        with pytest.raises(ValidationError) as refused:
            service.update(devis.id, ada, {"after": [affiche.id]})
        assert (_code(refused), refused.value.details["title"]) == (
            "TODO_DEPENDENCY_CYCLE",
            "Affiche",
        )

    def test_never_due_before_a_dated_task_it_waits_on(self, service, task, ada):
        devis = task("Devis", due_on=today() + timedelta(days=5))

        with pytest.raises(TodoStateError) as refused:
            task("Affiche", due_on=today() + timedelta(days=2), after=(devis.id,))
        assert _code(refused) == "TASK_BEFORE_BLOCKER"
        assert refused.value.details["title"] == "Devis"
        affiche = task("Affiche", due_on=today() + timedelta(days=5), after=(devis.id,))
        with pytest.raises(TodoStateError) as refused:
            service.update(devis.id, ada, {"due_on": today() + timedelta(days=6)})
        assert _code(refused) == "TASK_AFTER_DEPENDENT"
        with pytest.raises(TodoStateError) as refused:
            service.update(affiche.id, ada, {"due_on": today()})
        assert _code(refused) == "TASK_BEFORE_BLOCKER"

    def test_a_done_task_it_waited_on_sets_no_day(self, service, task, ada):
        devis = task("Devis", due_on=today() + timedelta(days=5))
        affiche = task("Affiche", after=(devis.id,))
        service.finish(devis.id, ada)

        service.update(affiche.id, ada, {"due_on": today()})

        assert affiche.due_on == today()

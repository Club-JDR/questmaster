"""Infractions linked to moderation posts: the picker, the task, and the bot's report in the post."""

from unittest.mock import patch

import pytest

from config.constants import INFRACTION_SEVERITY_WARNING, TODO_SOURCE_MESSAGE
from core.exceptions import DiscordAPIError, ValidationError
from core.extensions import cache
from core.models import DiscordTask, Infraction, Todo
from core.services.discord_directory import DIRECTORY_CACHE_KEY, DiscordDirectoryService
from core.services.discord_outbox import DiscordOutboxService
from core.services.moderation import ModerationService
from core.utils.todo_message import todo_message
from tests.factories import UserFactory

GUILD = "900000000000000099"
FORUM = "900000000000000050"
TASK_POST = "910000000000000001"
HAND_POST = "910000000000000002"
OTHER_POST = "910000000000000003"


@pytest.fixture
def settings():
    values = {"DISCORD_GUILD_ID": GUILD, "MODERATION_FORUM_ID": FORUM}
    with patch("core.services.setting.SettingsService.get", lambda self, key: values.get(key)):
        yield values


@pytest.fixture
def service(db_session, mock_discord, settings):
    """The service on an empty outbox, the bot's messages numbered from ``msg-1``."""
    db_session.query(DiscordTask).filter_by(status="pending").delete()
    db_session.query(Todo).delete()
    sent = iter(range(1, 100))
    mock_discord.create_message.side_effect = lambda *args, **kwargs: {"id": f"msg-{next(sent)}"}
    yield ModerationService(outbox=DiscordOutboxService(discord_service=mock_discord))
    cache.delete(DIRECTORY_CACHE_KEY)


@pytest.fixture
def loup(db_session):
    return UserFactory(db_session, name="Loup")


@pytest.fixture
def admin(db_session):
    return UserFactory(db_session, name="Ada")


@pytest.fixture
def task(db_session, loup, admin):
    """A task about Loup that opened its post in the moderation forum."""
    todo = Todo(
        title="Insulte",
        source=TODO_SOURCE_MESSAGE,
        origin_author="Loup",
        origin_author_id=loup.id,
        created_by_id=admin.id,
        links=[{"kind": "moderation", "url": f"https://discord.com/channels/{GUILD}/{TASK_POST}"}],
    )
    db_session.add(todo)
    db_session.flush()
    return todo


@pytest.fixture
def forum_copy():
    """The scheduler's copy of the forum: a post opened by hand naming Loup, and another."""
    posts = [
        {"id": OTHER_POST, "name": "[Modo] Bob", "archived": False},
        {"id": HAND_POST, "name": "[Modo] loup, encore", "archived": True},
        {"id": TASK_POST, "name": "[Modo] Loup", "archived": False},
    ]
    cache.set(DIRECTORY_CACHE_KEY, {"moderation_posts": posts}, timeout=0)


def _create(service, loup, admin, **data):
    return service.create(loup.id, {"reason": "Propos", "admin_id": admin.id, **data})


class TestPicker:
    def test_the_member_s_posts_come_first(self, service, loup, task, forum_copy):
        posts = service.moderation_posts(loup.id)
        assert [(p.id, p.about_member) for p in posts] == [
            (TASK_POST, True),
            (HAND_POST, True),
            (OTHER_POST, False),
        ]
        assert posts[0].name == "[Modo] Loup"
        assert posts[0].todo == task
        assert posts[1].archived is True

    def test_a_task_s_post_counts_before_the_forum_is_read(self, service, loup, task):
        (post,) = service.moderation_posts(loup.id)
        assert (post.id, post.name, post.about_member) == (TASK_POST, "Insulte", True)


class TestLinks:
    def test_an_infraction_from_a_task_takes_its_post(self, service, loup, admin, task):
        infraction = _create(service, loup, admin, todo_id=task.id)
        assert infraction.todo == task
        assert infraction.moderation_post_id == TASK_POST
        assert infraction.message_link == f"https://discord.com/channels/{GUILD}/{TASK_POST}"
        assert task.infractions == [infraction]

    def test_a_post_opened_by_hand_can_be_chosen(self, service, loup, admin, forum_copy):
        infraction = _create(service, loup, admin, moderation_post_id=HAND_POST)
        assert infraction.message_link.endswith(f"/{HAND_POST}")

    def test_a_post_must_be_of_the_forum(self, service, loup, admin, forum_copy):
        with pytest.raises(ValidationError) as error:
            _create(service, loup, admin, moderation_post_id="123")
        assert error.value.field == "moderation_post_id"

    def test_its_own_post_is_kept_once_out_of_the_copy(self, service, loup, admin, forum_copy):
        infraction = _create(service, loup, admin, moderation_post_id=HAND_POST)
        cache.delete(DIRECTORY_CACHE_KEY)  # Redis lost, or the post past the archived pages read
        service.update(infraction.id, {"reason": "Autre", "moderation_post_id": HAND_POST})
        assert (infraction.reason, infraction.moderation_post_id) == ("Autre", HAND_POST)
        with pytest.raises(ValidationError) as error:
            service.update(infraction.id, {"moderation_post_id": OTHER_POST})
        assert error.value.field == "moderation_post_id"

    def test_a_task_about_someone_else_is_refused(self, service, admin, task, db_session):
        other = UserFactory(db_session)
        with pytest.raises(ValidationError) as error:
            service.create(other.id, {"reason": "x", "todo_id": task.id})
        assert error.value.field == "todo_id"

    def test_the_free_link_stays_without_a_post(self, service, loup, admin):
        infraction = _create(service, loup, admin, message_link="https://example.org/a")
        assert (infraction.moderation_post_id, infraction.message_link) == (
            None,
            "https://example.org/a",
        )

    def test_the_task_page_offers_to_sanction_its_member(self, service, loup, task):
        buttons = [b for row in todo_message(task)["components"] for b in row["components"]]
        sanction = next(b for b in buttons if b["label"] == "Sanctionner")
        assert sanction["url"].endswith(f"/admin/infractions/user/{loup.id}?tache={task.id}")


class TestReport:
    def test_the_bot_reports_the_infraction_in_its_post(
        self, service, mock_discord, loup, admin, task, published_rules
    ):
        respect = published_rules.draft("general").articles[0]
        infraction = service.create(
            loup.id,
            {
                "reason": "Propos",
                "admin_id": admin.id,
                "todo_id": task.id,
                "severity": INFRACTION_SEVERITY_WARNING,
                "rule_article_id": respect.id,
            },
        )
        service.outbox.drain()

        (post_id,), message = mock_discord.create_message.call_args
        assert post_id == TASK_POST
        assert message["allowed_mentions"] == {"parse": []}
        assert f"<@{admin.id}> : **Avertissement**" in message["content"]
        assert f"**Article :** Article 1 – {respect.title}" in message["content"]
        assert f"/admin/infractions/user/{loup.id})" in message["content"]
        assert "\n> Propos\n" in message["content"]
        assert infraction.post_message_id == "msg-1"

    def test_an_edit_updates_the_message(self, service, mock_discord, loup, admin, task):
        infraction = _create(service, loup, admin, todo_id=task.id)
        service.outbox.drain()
        service.update(infraction.id, {"severity": INFRACTION_SEVERITY_WARNING})
        service.outbox.drain()

        message_id, post_id = mock_discord.update_message.call_args.args
        assert (message_id, post_id) == ("msg-1", TASK_POST)
        assert "**Avertissement**" in mock_discord.update_message.call_args.kwargs["content"]

    def test_a_message_deleted_by_hand_is_posted_again(
        self, service, mock_discord, loup, admin, task
    ):
        infraction = _create(service, loup, admin, todo_id=task.id)
        service.outbox.drain()
        mock_discord.update_message.side_effect = DiscordAPIError("Unknown Message", 404)
        service.update(infraction.id, {"reason": "Autre"})
        service.outbox.drain()
        assert infraction.post_message_id == "msg-2"

    def test_moving_it_to_another_post_moves_its_message(
        self, service, mock_discord, loup, admin, task, forum_copy
    ):
        infraction = _create(service, loup, admin, todo_id=task.id)
        service.outbox.drain()
        service.update(infraction.id, {"moderation_post_id": HAND_POST})
        service.outbox.drain()

        mock_discord.delete_message.assert_called_once_with("msg-1", TASK_POST)
        assert mock_discord.create_message.call_args.args == (HAND_POST,)
        assert infraction.post_message_id == "msg-2"

    def test_a_deleted_infraction_removes_its_message(
        self, service, mock_discord, loup, admin, task, db_session
    ):
        infraction = _create(service, loup, admin, todo_id=task.id)
        service.outbox.drain()
        service.delete(infraction.id)
        service.outbox.drain()

        mock_discord.delete_message.assert_called_once_with("msg-1", TASK_POST)
        assert db_session.get(Infraction, infraction.id) is None

    def test_no_post_no_message(self, service, mock_discord, loup, admin):
        _create(service, loup, admin)
        service.outbox.drain()
        mock_discord.create_message.assert_not_called()

    def test_a_post_deleted_on_discord_is_given_up(self, service, mock_discord, loup, admin, task):
        mock_discord.create_message.side_effect = DiscordAPIError("Unknown Channel", 404)
        infraction = _create(service, loup, admin, todo_id=task.id)
        service.outbox.drain()
        assert infraction.post_message_id is None


class TestForumReading:
    def test_the_directory_keeps_the_forum_s_posts(self, settings, mock_discord):
        mock_discord.bot.guild_id = GUILD
        mock_discord.list_guild_channels.return_value = []
        mock_discord.list_roles.return_value = []
        mock_discord.list_active_threads.return_value = [
            {"id": TASK_POST, "name": "[Modo] Loup", "parent_id": FORUM},
            {"id": "920000000000000009", "name": "Autre forum", "parent_id": "1"},
        ]
        archived = {
            "id": HAND_POST,
            "name": "[Modo] Loup bis",
            "thread_metadata": {"archived": True, "archive_timestamp": "2026-12-01T10:00:00Z"},
        }
        mock_discord.list_archived_threads.side_effect = [
            {"threads": [archived], "has_more": True},
            {"threads": [], "has_more": False},
        ]
        service = DiscordDirectoryService(mock_discord)
        try:
            assert service.refresh() is True
            assert service.moderation_posts() == [
                {"id": HAND_POST, "name": "[Modo] Loup bis", "archived": True},
                {"id": TASK_POST, "name": "[Modo] Loup", "archived": False},
            ]
            assert mock_discord.list_archived_threads.call_args.args == (
                FORUM,
                "2026-12-01T10:00:00Z",
            )

            mock_discord.list_active_threads.side_effect = DiscordAPIError("down", 503)
            assert service.refresh() is True
            assert len(service.moderation_posts()) == 2  # the last copy kept
        finally:
            cache.delete(DIRECTORY_CACHE_KEY)

"""The cached copy of the server's channels and roles (``DiscordDirectoryService``)."""

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from core.exceptions import DiscordAPIError
from core.extensions import cache
from core.services.discord_directory import (
    DIRECTORY_CACHE_KEY,
    REFRESH_FLAG_KEY,
    DiscordDirectoryService,
)
from core.services.setting import SettingsService
from tests.factories import ChannelFactory, UserFactory

GUILD = "100"
NOW = datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc)

CHANNELS = [
    {"id": "10", "type": 4, "name": "Admins", "position": 2},
    {"id": "11", "type": 0, "name": "admin-todo", "parent_id": "10", "position": 1},
    {"id": "12", "type": 15, "name": "projets", "parent_id": "10", "position": 0},
    {"id": "13", "type": 2, "name": "vocal", "parent_id": "10", "position": 3},
    {"id": "20", "type": 4, "name": "Accueil", "position": 0},
    {"id": "21", "type": 5, "name": "annonces", "parent_id": "20", "position": 0},
    {"id": "30", "type": 0, "name": "sans-categorie", "position": 0},
]
ROLES = [
    {"id": GUILD, "name": "@everyone", "position": 0},
    {"id": "51", "name": "Joueur", "position": 1},
    {"id": "52", "name": "Admin", "position": 5},
    {"id": "53", "name": "QuestMaster", "position": 6, "managed": True},
]


@pytest.fixture
def discord():
    mock = MagicMock()
    mock.bot.guild_id = GUILD
    mock.list_guild_channels.return_value = CHANNELS
    mock.list_roles.return_value = ROLES
    return mock


@pytest.fixture(autouse=True)
def empty_cache(test_app):
    with test_app.app_context():
        cache.delete(DIRECTORY_CACHE_KEY)
        cache.delete(REFRESH_FLAG_KEY)
        yield
        cache.delete(DIRECTORY_CACHE_KEY)
        cache.delete(REFRESH_FLAG_KEY)


def test_nothing_is_known_before_the_first_reading(discord):
    assert DiscordDirectoryService(discord).get() == {
        "channels": [],
        "roles": [],
        "read_at": None,
        "refreshing": False,
    }
    discord.list_guild_channels.assert_not_called()


def test_a_reading_keeps_the_channels_by_category_and_the_roles_one_may_give(discord):
    service = DiscordDirectoryService(discord)
    assert service.refresh(NOW) is True
    copy = service.get()
    assert copy["channels"] == [
        {
            "id": "30",
            "name": "sans-categorie",
            "kind": "text",
            "category": None,
            "category_id": None,
        },
        {"id": "20", "name": "Accueil", "kind": "category", "category": None, "category_id": None},
        {
            "id": "21",
            "name": "annonces",
            "kind": "text",
            "category": "Accueil",
            "category_id": "20",
        },
        {"id": "10", "name": "Admins", "kind": "category", "category": None, "category_id": None},
        {
            "id": "12",
            "name": "projets",
            "kind": "forum",
            "category": "Admins",
            "category_id": "10",
        },
        {
            "id": "11",
            "name": "admin-todo",
            "kind": "text",
            "category": "Admins",
            "category_id": "10",
        },
    ]
    assert copy["roles"] == [{"id": "52", "name": "Admin"}, {"id": "51", "name": "Joueur"}]
    assert copy["read_at"] == NOW.isoformat()


def test_a_refused_reading_keeps_the_last_copy_and_the_request(discord):
    service = DiscordDirectoryService(discord)
    service.refresh(NOW)
    service.ask_refresh()
    discord.list_roles.side_effect = DiscordAPIError("down", 503)
    assert service.refresh(NOW + timedelta(hours=2)) is False
    copy = service.get()
    assert copy["read_at"] == NOW.isoformat()
    assert copy["refreshing"] is True


def test_it_reads_again_only_when_asked_or_stale(discord):
    service = DiscordDirectoryService(discord)
    assert service.refresh_if_due(NOW) is True  # never read
    assert service.refresh_if_due(NOW + timedelta(minutes=30)) is False
    assert discord.list_guild_channels.call_count == 1

    service.ask_refresh()
    assert service.get()["refreshing"] is True
    assert service.refresh_if_due(NOW + timedelta(minutes=31)) is True
    assert service.get()["refreshing"] is False

    assert service.refresh_if_due(NOW + timedelta(minutes=31 + 60)) is True  # an hour old
    assert discord.list_guild_channels.call_count == 3


def test_an_admin_may_post_in_any_text_channel_but_the_games_own(discord, db_session):
    admin = UserFactory(db_session)
    admin.admin_seen = True
    service = DiscordDirectoryService(discord)
    assert service.postable_channels(admin.id) == []  # nothing read yet
    service.refresh(NOW)
    ChannelFactory(db_session, id="10")  # « Admins » is a game category here
    assert service.postable_channels(admin.id) == [
        {"channel_id": "30", "label": "sans-categorie", "category": None, "delegates": False},
        {"channel_id": "21", "label": "annonces", "category": "Accueil", "delegates": False},
    ]
    assert service.postable_channel("21", admin.id) == {
        "channel_id": "21",
        "label": "annonces",
        "category": "Accueil",
        "delegates": False,
    }
    for not_postable in ("11", "12", "20", "999", None):
        assert service.postable_channel(not_postable, admin.id) is None


def test_anyone_else_posts_in_the_delegates_list_only(discord, db_session):
    delegate = UserFactory(db_session)
    service = DiscordDirectoryService(discord)
    service.refresh(NOW)
    SettingsService().set_delegate_channels([{"id": "21", "label": "annonces"}], None)

    assert [c["channel_id"] for c in service.postable_channels(delegate.id)] == ["21"]
    assert [c["channel_id"] for c in service.postable_channels(None)] == ["21"]
    assert service.postable_channel("30", delegate.id) is None
    assert SettingsService().get_delegate_channel_ids() == ["21"]

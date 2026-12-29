"""Tests for PostAnnouncementService: an article is announced on Discord once, when online."""

from datetime import timedelta
from unittest.mock import Mock

import pytest

from core.exceptions import ValidationError
from core.extensions import cache
from core.models import DiscordTask, Post
from core.services.content import ContentService
from core.services.discord_directory import DIRECTORY_CACHE_KEY
from core.services.discord_outbox import DiscordOutboxService
from core.services.post_announcement import PostAnnouncementService
from core.services.setting import SettingsService
from core.utils.timezone import now_utc
from tests.factories import MediaFactory, PostFactory, UserFactory

NEWS, OTHER = "920000000000000001", "920000000000000002"


@pytest.fixture
def discord():
    return Mock()


@pytest.fixture
def service(test_app, db_session, discord, monkeypatch):
    monkeypatch.setitem(test_app.config, "NEWS_CHANNEL_ID", NEWS)
    db_session.query(DiscordTask).delete()
    db_session.query(Post).update({"announce": False})
    return PostAnnouncementService(outbox=DiscordOutboxService(discord_service=discord))


@pytest.fixture(autouse=True)
def _no_channels_read(test_app):
    yield
    with test_app.app_context():
        cache.delete(DIRECTORY_CACHE_KEY)


@pytest.fixture
def admin(db_session):
    """An admin, as QuestMaster last saw them: every channel is theirs."""
    user = UserFactory(db_session)
    user.admin_seen = True
    return user


def _read_channels(ids):
    """The server's text channels as the scheduler would have read them."""
    channels = [
        {"id": i, "name": "communication", "kind": "text", "category": "Club"} for i in ids
    ]
    cache.set(DIRECTORY_CACHE_KEY, {"channels": channels, "read_at": "2026-12-28T10:00:00"})


def _online(db_session, **fields):
    published_at = now_utc() - timedelta(minutes=1)
    defaults = {"announce": True, "status": "published", "published_at": published_at}
    return PostFactory(db_session, **{**defaults, **fields})


def _announce(service):
    count = service.announce_due()
    service.outbox.drain()
    return count


class TestAnnounce:
    def test_once_with_its_link_excerpt_and_cover(self, service, discord, db_session):
        cover = MediaFactory(db_session)
        post = _online(db_session, title="La rentrée", excerpt="On joue.", cover_media_id=cover.id)
        assert (_announce(service), _announce(service)) == (1, 0)

        call = discord.create_message.call_args
        assert call.args == (NEWS,)
        assert call.kwargs["allowed_mentions"] == {"parse": []}
        embed = call.kwargs["embeds"][0]
        assert (embed["title"], embed["description"]) == ("La rentrée", "On joue.")
        assert embed["url"].endswith(f"/actualites/{post.slug}/")
        assert embed["image"]["url"].endswith(cover.path)
        assert post.announced_at is not None
        assert discord.create_message.call_count == 1

    @pytest.mark.parametrize(
        "fields",
        [
            {"announce": False},
            {"status": "draft"},
            {"published_at": now_utc() + timedelta(days=1)},  # scheduled: at its date
        ],
    )
    def test_not_unticked_nor_before_it_is_online(self, service, db_session, fields):
        _online(db_session, **fields)
        assert service.announce_due() == 0

    def test_in_the_article_s_own_channel(self, service, discord, db_session):
        _online(db_session, announce_channel_id=OTHER)
        _announce(service)
        assert discord.create_message.call_args.args == (OTHER,)

    def test_waits_for_a_channel(self, service, test_app, monkeypatch, db_session):
        post = _online(db_session)
        monkeypatch.setitem(test_app.config, "NEWS_CHANNEL_ID", None)
        assert service.announce_due() == 0
        assert post.announced_at is None

    @pytest.mark.parametrize("gone", ["deleted", "draft"])
    def test_nothing_is_posted_once_taken_offline(self, service, discord, db_session, gone):
        post = _online(db_session)
        service.announce_due()
        if gone == "deleted":
            db_session.delete(post)
        else:
            post.status = "draft"
        db_session.commit()
        service.outbox.drain()
        discord.create_message.assert_not_called()


class TestOnTheForm:
    @pytest.fixture(autouse=True)
    def no_default(self, service, test_app, monkeypatch):
        monkeypatch.setitem(test_app.config, "NEWS_CHANNEL_ID", None)

    def test_publishing_needs_a_channel(self):
        content = ContentService()
        data = {"title": "Annonce sans salon", "announce": True}
        assert content.create_post(data, None).announce is True  # a draft has time
        with pytest.raises(ValidationError) as error:
            content.create_post({**data, "title": "Autre annonce", "status": "published"}, None)
        assert error.value.code == "ANNOUNCE_NO_CHANNEL"

    def test_the_channel_is_one_of_the_postable_ones(self, admin):
        content = ContentService()
        data = {"title": "Avec salon", "announce": True, "announce_channel_id": OTHER}
        with pytest.raises(ValidationError) as error:
            content.create_post(data, admin.id)
        assert error.value.field == "announce_channel_id"

        _read_channels([OTHER])
        online = {**data, "status": "published"}
        post = content.create_post(online, admin.id)
        # No longer postable: the article already saved keeps it.
        _read_channels([])
        content.update_post(post.id, online, admin.id)
        assert post.announce_channel_id == OTHER

    def test_a_writer_who_is_no_admin_has_the_delegates_list(self, db_session, service):
        writer = UserFactory(db_session)
        _read_channels([NEWS, OTHER])
        SettingsService().set_delegate_channels([{"id": NEWS, "label": "communication"}], None)

        assert [c["channel_id"] for c in service.channels(writer.id)["channels"]] == [NEWS]
        data = {"title": "Délégué", "announce": True, "announce_channel_id": OTHER}
        with pytest.raises(ValidationError) as error:
            ContentService().create_post(data, writer.id)
        assert error.value.field == "announce_channel_id"

    def test_lists_the_server_text_channels(self, service, admin):
        _read_channels([OTHER])
        found = service.channels(admin.id)
        assert found["has_default"] is False
        assert found["channels"] == [
            {"channel_id": OTHER, "label": "communication", "category": "Club", "delegates": False}
        ]

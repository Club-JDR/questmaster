"""Tests for ShowcaseService (QuestMaster data shown on the public site)."""

from datetime import datetime, timedelta
from unittest.mock import MagicMock

import pytest

from core.exceptions import DiscordAPIError
from core.extensions import cache
from core.services.showcase import (
    DISCORD_URL_CACHE_KEY,
    DISCORD_URL_CACHE_TIMEOUT,
    DISCORD_URL_DEGRADED_CACHE_TIMEOUT,
    KEY_FIGURES_CACHE_KEY,
    ROLE_COUNTS_CACHE_KEY,
    ShowcaseService,
)
from tests.factories import GameFactory

ROLE_IDS = {"DISCORD_PLAYER_ROLE_ID": "111", "DISCORD_GM_ROLE_ID": "222"}


def _service(counts=None, error=None, role_ids=ROLE_IDS):
    """Showcase service with Discord and settings mocked."""
    discord = MagicMock()
    if error:
        discord.get_role_member_counts.side_effect = error
    else:
        discord.get_role_member_counts.return_value = counts or {"111": 80, "222": 12}
    settings = MagicMock()
    settings.get.side_effect = role_ids.get
    return ShowcaseService(discord_service=discord, settings_service=settings)


@pytest.fixture
def no_cached_figures():
    cache.delete_many(KEY_FIGURES_CACHE_KEY, ROLE_COUNTS_CACHE_KEY)
    yield
    cache.delete_many(KEY_FIGURES_CACHE_KEY, ROLE_COUNTS_CACHE_KEY)


def test_list_upcoming_games_only_returns_open_games(db_session):
    soon = datetime.now() + timedelta(days=2)
    open_game = GameFactory(db_session, status="open", date=soon)
    draft = GameFactory(db_session, status="draft", date=soon)
    closed = GameFactory(db_session, status="closed", date=soon)

    ids = [g.id for g in ShowcaseService().list_upcoming_games(limit=50)]

    assert open_game.id in ids
    assert draft.id not in ids
    assert closed.id not in ids


def test_list_upcoming_games_respects_limit(db_session):
    soon = datetime.now() + timedelta(days=3)
    for _ in range(3):
        GameFactory(db_session, status="open", date=soon)

    assert len(ShowcaseService().list_upcoming_games(limit=2)) == 2


def test_get_key_figures_counts_and_caches(db_session, no_cached_figures):
    GameFactory(db_session, status="open", date=datetime.now() + timedelta(days=1))

    figures = _service().get_key_figures()

    assert set(figures) == {"players", "gms", "open_games", "games_total", "systems"}
    assert figures["players"] == 80
    assert figures["gms"] == 12
    assert figures["open_games"] >= 1
    assert figures["games_total"] >= figures["open_games"]
    assert figures["systems"] >= 1
    assert cache.get(KEY_FIGURES_CACHE_KEY) == figures


def test_get_key_figures_role_nobody_holds_counts_zero(db_session, no_cached_figures):
    figures = _service(counts={"111": 5}).get_key_figures()

    assert figures["players"] == 5
    assert figures["gms"] == 0


def test_get_key_figures_unconfigured_role_is_none(db_session, no_cached_figures):
    figures = _service(role_ids={"DISCORD_PLAYER_ROLE_ID": "111"}).get_key_figures()

    assert figures["players"] == 80
    assert figures["gms"] is None


@pytest.mark.parametrize(
    "error", [DiscordAPIError("down", status_code=503), RuntimeError("no bot")]
)
def test_get_key_figures_degrades_when_discord_fails(db_session, no_cached_figures, error):
    figures = _service(error=error).get_key_figures()

    assert figures["players"] is None
    assert figures["gms"] is None
    assert figures["systems"] >= 1


def test_get_key_figures_served_from_cache(db_session):
    cached = {"players": 7, "gms": 2, "open_games": 3, "games_total": 42, "systems": 5}
    cache.set(KEY_FIGURES_CACHE_KEY, cached)
    service = _service()
    try:
        assert service.get_key_figures() == cached
        service.discord.get_role_member_counts.assert_not_called()
    finally:
        cache.delete(KEY_FIGURES_CACHE_KEY)


def test_games_total_counts_every_status_but_draft(db_session, no_cached_figures):
    cache.delete(KEY_FIGURES_CACHE_KEY)
    service = _service()
    before = service.get_key_figures()["games_total"]
    cache.delete(KEY_FIGURES_CACHE_KEY)
    for status in ("draft", "open", "closed", "archived"):
        GameFactory(db_session, status=status, date=datetime.now() + timedelta(days=1))

    try:
        assert service.get_key_figures()["games_total"] == before + 3
    finally:
        cache.delete(KEY_FIGURES_CACHE_KEY)


def test_role_counts_outlive_the_figures_cache(db_session, no_cached_figures):
    service = _service()
    service.get_key_figures()
    cache.delete(KEY_FIGURES_CACHE_KEY)  # figures expire, role counts do not

    figures = service.get_key_figures()

    assert figures["players"] == 80
    service.discord.get_role_member_counts.assert_called_once()


# -- Discord link (server widget invite) -----------------------------------------


def _link_service(widget=None, error=None, guild_id="123"):
    discord = MagicMock()
    if error:
        discord.get_guild_widget.side_effect = error
    else:
        discord.get_guild_widget.return_value = widget or {}
    settings = MagicMock()
    settings.get.side_effect = {"DISCORD_GUILD_ID": guild_id}.get
    return ShowcaseService(discord_service=discord, settings_service=settings)


@pytest.fixture
def no_cached_discord_url(test_app):
    with test_app.app_context():
        cache.delete(DISCORD_URL_CACHE_KEY)
        yield
        cache.delete(DISCORD_URL_CACHE_KEY)


def test_discord_url_is_the_widget_invite(no_cached_discord_url, monkeypatch):
    service = _link_service(widget={"instant_invite": "https://discord.com/invite/abc"})
    set_calls = []
    monkeypatch.setattr(cache, "set", lambda *a, **kw: set_calls.append(kw["timeout"]))

    assert service.get_discord_url() == "https://discord.com/invite/abc"
    assert set_calls == [DISCORD_URL_CACHE_TIMEOUT]


@pytest.mark.parametrize(
    "widget, error",
    [
        (None, DiscordAPIError("Widget Disabled", status_code=403)),
        (None, RuntimeError("Discord bot not initialized")),
        ({"instant_invite": None}, None),
    ],
)
def test_discord_url_falls_back_to_server_link(no_cached_discord_url, monkeypatch, widget, error):
    service = _link_service(widget=widget, error=error)
    set_calls = []
    monkeypatch.setattr(cache, "set", lambda *a, **kw: set_calls.append(kw["timeout"]))

    assert service.get_discord_url() == "https://discord.com/channels/123"
    assert set_calls == [DISCORD_URL_DEGRADED_CACHE_TIMEOUT]


def test_discord_url_is_none_without_server_id(no_cached_discord_url):
    service = _link_service(error=RuntimeError("no bot"), guild_id=None)

    assert service.get_discord_url() is None


def test_discord_url_is_cached(no_cached_discord_url):
    service = _link_service(widget={"instant_invite": "https://discord.com/invite/abc"})

    service.get_discord_url()
    service.get_discord_url()

    service.discord.get_guild_widget.assert_called_once()

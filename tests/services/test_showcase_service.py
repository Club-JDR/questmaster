"""Tests for ShowcaseService (QuestMaster data shown on the public site)."""

from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

from core.exceptions import DiscordAPIError
from core.extensions import cache
from core.services.showcase import (
    KEY_FIGURES_CACHE_KEY,
    ROLE_COUNTS_CACHE_KEY,
    RUNNING_EVENTS_CACHE_KEY,
    SITE_PAGES_VERSION_KEY,
    ShowcaseService,
)
from tests.factories import GameFactory, GameSessionFactory, SpecialEventFactory, UserFactory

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


def test_list_upcoming_games_leaves_out_full_games(db_session):
    soon = datetime.now() + timedelta(days=2)
    full = GameFactory(db_session, status="open", date=soon, party_size=1)
    full.players.append(UserFactory(db_session))
    one_left = GameFactory(db_session, status="open", date=soon, party_size=2)
    one_left.players.append(UserFactory(db_session))
    db_session.flush()

    ids = [g.id for g in ShowcaseService().list_upcoming_games(limit=1000)]

    assert one_left.id in ids
    assert full.id not in ids


def test_list_upcoming_games_keeps_a_full_game_picking_its_players(db_session):
    soon = datetime.now() + timedelta(days=2)
    picking = GameFactory(db_session, status="open", date=soon, party_size=1, party_selection=True)
    picking.players.extend([UserFactory(db_session), UserFactory(db_session)])
    db_session.flush()

    ids = [g.id for g in ShowcaseService().list_upcoming_games(limit=1000)]

    assert picking.id in ids


def test_list_upcoming_games_respects_limit(db_session):
    soon = datetime.now() + timedelta(days=3)
    for _ in range(3):
        GameFactory(db_session, status="open", date=soon)

    assert len(ShowcaseService().list_upcoming_games(limit=2)) == 2


def _game_with_sessions(db_session, status, *days_ahead):
    """A game with one session ``days_ahead`` days from now for each value."""
    game = GameFactory(db_session, status=status)
    for days in days_ahead:
        start = datetime.now() + timedelta(days=days)
        GameSessionFactory(
            db_session, game_id=game.id, start=start, end=start + timedelta(hours=3)
        )
    return game


def _upcoming(limit=1000):
    """The next sessions as ``(game id, session start)`` pairs."""
    return [(s.game_id, s.start) for s in ShowcaseService().list_upcoming_sessions(limit=limit)]


def test_list_upcoming_sessions_keeps_open_and_closed_games(db_session):
    open_game = _game_with_sessions(db_session, "open", 2)
    closed = _game_with_sessions(db_session, "closed", 2)
    draft = _game_with_sessions(db_session, "draft", 2)
    archived = _game_with_sessions(db_session, "archived", 2)

    ids = [game_id for game_id, _ in _upcoming()]

    assert open_game.id in ids
    assert closed.id in ids
    assert draft.id not in ids
    assert archived.id not in ids


def test_list_upcoming_sessions_one_per_game_its_next_one(db_session):
    game = _game_with_sessions(db_session, "open", -1, 9, 4)

    starts = [start for game_id, start in _upcoming() if game_id == game.id]

    assert len(starts) == 1
    expected = (datetime.now() + timedelta(days=4)).astimezone()
    assert abs(starts[0] - expected) < timedelta(minutes=1)


def test_list_upcoming_sessions_soonest_first_and_limited(db_session):
    later = _game_with_sessions(db_session, "open", 3)
    sooner = _game_with_sessions(db_session, "closed", 1)
    ids = [game_id for game_id, _ in _upcoming()]

    assert ids.index(sooner.id) < ids.index(later.id)
    starts = [start for _, start in _upcoming()]
    assert starts == sorted(starts)
    assert len(_upcoming(limit=1)) == 1


def test_get_key_figures_counts_and_caches(db_session, no_cached_figures):
    GameFactory(db_session, status="open", date=datetime.now() + timedelta(days=1))

    figures = _service().get_key_figures()

    assert set(figures) == {"players", "gms", "open_games", "games_total", "systems", "members"}
    assert figures["members"] >= 0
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


# -- Discord link ----------------------------------------------------------------


@pytest.mark.parametrize(
    "invite, url",
    [
        ("PQtFvW9JGE", "https://discord.gg/PQtFvW9JGE"),
        ("https://discord.com/invite/abc", "https://discord.gg/abc"),
        ("not an invite", None),
        (None, None),
    ],
)
def test_discord_url_is_the_configured_invite(invite, url):
    settings = MagicMock()
    settings.get.side_effect = {"DISCORD_INVITE": invite}.get
    service = ShowcaseService(discord_service=MagicMock(), settings_service=settings)

    assert service.get_discord_url() == url


@pytest.fixture
def no_cached_events():
    cache.delete(RUNNING_EVENTS_CACHE_KEY)
    yield
    cache.delete(RUNNING_EVENTS_CACHE_KEY)


def test_running_events_with_their_open_games(db_session, no_cached_events):
    running = SpecialEventFactory(db_session, active=True, emoji="🎃", color=0xFF7A00)
    stopped = SpecialEventFactory(db_session, active=False)
    soon = datetime.now() + timedelta(days=2)
    for status in ("open", "open", "closed", "draft"):
        GameFactory(db_session, status=status, date=soon, special_event_id=running.id)

    events = {e["id"]: e for e in ShowcaseService().list_running_events()}

    assert stopped.id not in events
    assert events[running.id] == {
        "id": running.id,
        "name": running.name,
        "emoji": "🎃",
        "color": "#ff7a00",
        "open_games": 2,
    }


def test_running_events_are_cached(db_session, no_cached_events):
    first = ShowcaseService().list_running_events()
    SpecialEventFactory(db_session, active=True)

    assert ShowcaseService().list_running_events() == first


@pytest.fixture
def no_pages_version(test_app):
    cache.delete(SITE_PAGES_VERSION_KEY)
    yield
    cache.delete(SITE_PAGES_VERSION_KEY)


def test_pages_version_is_created_once_and_kept(no_pages_version):
    version = ShowcaseService.get_pages_version()

    assert version
    assert ShowcaseService.get_pages_version() == version


def test_pages_version_keeps_the_token_another_worker_added_first(no_pages_version):
    # Both workers read nothing; the other one adds its token first.
    cache.set(SITE_PAGES_VERSION_KEY, "theirs", timeout=0)
    with patch.object(cache, "get", side_effect=[None, "theirs"]):
        version = ShowcaseService.get_pages_version()

    assert version == "theirs"
    assert cache.get(SITE_PAGES_VERSION_KEY) == "theirs"


def test_purge_site_pages_starts_a_new_version(no_pages_version):
    before = ShowcaseService.get_pages_version()

    ShowcaseService.purge_site_pages()

    assert ShowcaseService.get_pages_version() != before

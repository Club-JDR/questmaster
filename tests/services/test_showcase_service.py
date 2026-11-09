"""Tests for ShowcaseService (QuestMaster data shown on the public site)."""

from datetime import datetime, timedelta

from core.extensions import cache
from core.services.showcase import KEY_FIGURES_CACHE_KEY, ShowcaseService
from tests.factories import GameFactory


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


def test_get_key_figures_counts_and_caches(db_session):
    cache.delete(KEY_FIGURES_CACHE_KEY)
    GameFactory(db_session, status="open", date=datetime.now() + timedelta(days=1))

    figures = ShowcaseService().get_key_figures()

    assert set(figures) == {"members", "open_games", "games_total", "systems"}
    assert figures["members"] >= 1
    assert figures["open_games"] >= 1
    assert figures["games_total"] >= figures["open_games"]
    assert figures["systems"] >= 1
    assert cache.get(KEY_FIGURES_CACHE_KEY) == figures
    cache.delete(KEY_FIGURES_CACHE_KEY)


def test_get_key_figures_served_from_cache(db_session):
    cached = {"members": 7, "open_games": 3, "games_total": 42, "systems": 5}
    cache.set(KEY_FIGURES_CACHE_KEY, cached)
    try:
        assert ShowcaseService().get_key_figures() == cached
    finally:
        cache.delete(KEY_FIGURES_CACHE_KEY)


def test_games_total_counts_every_status_but_draft(db_session):
    cache.delete(KEY_FIGURES_CACHE_KEY)
    service = ShowcaseService()
    before = service.get_key_figures()["games_total"]
    cache.delete(KEY_FIGURES_CACHE_KEY)
    for status in ("draft", "open", "closed", "archived"):
        GameFactory(db_session, status=status, date=datetime.now() + timedelta(days=1))

    try:
        assert service.get_key_figures()["games_total"] == before + 3
    finally:
        cache.delete(KEY_FIGURES_CACHE_KEY)

"""Tests for ContentService (public site news articles, read side)."""

from datetime import datetime, timedelta, timezone

import pytest

from config.constants import CONTENT_STATUS_PUBLISHED
from core.exceptions import NotFoundError
from core.services.content import ContentService
from tests.factories import PostFactory


def _published(session, days_ago: float, **overrides):
    return PostFactory(
        session,
        status=CONTENT_STATUS_PUBLISHED,
        published_at=datetime.now(timezone.utc) - timedelta(days=days_ago),
        **overrides,
    )


def test_list_recent_posts_hides_drafts_and_scheduled_posts(db_session):
    visible = _published(db_session, days_ago=1)
    draft = PostFactory(db_session)
    scheduled = _published(db_session, days_ago=-3)

    slugs = [p.slug for p in ContentService().list_published_posts(per_page=1000).items]

    assert visible.slug in slugs
    assert draft.slug not in slugs
    assert scheduled.slug not in slugs


def test_a_news_page_past_the_last_one_is_not_found(db_session):
    _published(db_session, days_ago=1)
    service = ContentService()
    last = service.list_published_posts().pages

    assert service.list_published_posts(last).items
    with pytest.raises(NotFoundError):
        service.list_published_posts(last + 1)


def test_list_recent_posts_is_newest_first_and_limited(db_session):
    older = _published(db_session, days_ago=0.02)
    newer = _published(db_session, days_ago=0.01)

    posts = ContentService().list_recent_posts(limit=2)

    assert [p.id for p in posts] == [newer.id, older.id]


def test_get_published_post_returns_visible_post(db_session):
    post = _published(db_session, days_ago=1)

    assert ContentService().get_published_post(post.slug).id == post.id


@pytest.mark.parametrize(
    "overrides",
    [
        {},  # draft
        {
            "status": CONTENT_STATUS_PUBLISHED,
            "published_at": datetime.now(timezone.utc) + timedelta(days=2),
        },  # scheduled
    ],
    ids=["draft", "scheduled"],
)
def test_get_published_post_hides_non_public_posts(db_session, overrides):
    post = PostFactory(db_session, **overrides)
    service = ContentService()

    with pytest.raises(NotFoundError):
        service.get_published_post(post.slug)


def test_get_published_post_unknown_slug(db_session):
    service = ContentService()

    with pytest.raises(NotFoundError):
        service.get_published_post("does-not-exist")


def test_list_related_posts_excludes_current_post(db_session):
    current = _published(db_session, days_ago=0.01)
    other = _published(db_session, days_ago=0.02)

    related = ContentService().list_related_posts(current, limit=5)

    assert current.id not in [p.id for p in related]
    assert other.id in [p.id for p in related]

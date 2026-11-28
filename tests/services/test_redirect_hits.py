"""Redirection hits: counted in Redis when served, stored by the scheduler."""

from datetime import datetime, timezone
from unittest.mock import patch
from uuid import uuid4

import pytest
import redis

from core.services.content import ContentService
from core.services.redirect_hits import FLUSHING_KEY, HITS_KEY, RedirectHitService
from tests.factories import RedirectFactory


@pytest.fixture
def hits(test_app):
    """The service, on the tests' Redis database, without counts left over."""
    service = RedirectHitService()
    service.client.delete(HITS_KEY, FLUSHING_KEY)
    yield service
    service.client.delete(HITS_KEY, FLUSHING_KEY)


@pytest.fixture
def redirect(db_session):
    item = RedirectFactory(db_session, source_path=f"/ancien-{uuid4().hex[:8]}/")
    db_session.commit()
    return item


def test_serving_a_redirect_counts_it_and_the_flush_stores_it(hits, redirect, db_session):
    ContentService.clear_cache()
    content = ContentService()

    content.serve_redirect(redirect.source_path)
    content.serve_redirect(redirect.source_path.rstrip("/"))  # the same redirection

    assert hits.flush() == 1
    db_session.refresh(redirect)
    assert redirect.hits == 2
    assert redirect.last_hit_at is not None
    assert not hits.client.exists(HITS_KEY, FLUSHING_KEY)


def test_finding_a_redirect_does_not_count_it(hits, redirect):
    ContentService.clear_cache()

    ContentService().find_redirect(redirect.source_path)

    assert hits.flush() == 0


def test_flush_adds_to_the_stored_count_and_keeps_the_latest_hit(hits, redirect, db_session):
    later = datetime(2030, 1, 1, tzinfo=timezone.utc)
    redirect.hits = 5
    redirect.last_hit_at = later
    db_session.commit()

    hits.record(redirect.source_path)
    hits.flush()

    db_session.refresh(redirect)
    assert redirect.hits == 6
    assert redirect.last_hit_at == later


def test_flush_without_hits_does_nothing(hits):
    assert hits.flush() == 0


def test_hits_of_a_deleted_redirect_are_dropped(hits, redirect, db_session):
    hits.record("/supprimee/")

    assert hits.flush() == 0
    assert not hits.client.exists(FLUSHING_KEY)


def test_a_failed_flush_keeps_its_hits_for_the_next_run(hits, redirect, db_session):
    hits.record(redirect.source_path)
    with (
        patch.object(hits.repo, "add_hits", side_effect=RuntimeError("db down")),
        pytest.raises(RuntimeError),
    ):
        hits.flush()
    db_session.rollback()
    hits.record(redirect.source_path)  # counted while the first flush was failing

    hits.flush()  # the failed flush's hit
    hits.flush()  # the newer one
    db_session.refresh(redirect)

    assert redirect.hits == 2


def test_record_survives_redis_errors(hits):
    with patch.object(RedirectHitService, "_client") as client:
        client.pipeline.return_value.execute.side_effect = redis.ConnectionError("down")
        hits.record("/ancien/")  # no exception

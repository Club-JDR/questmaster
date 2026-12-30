"""Tests for the API health endpoint."""

from datetime import timedelta
from unittest.mock import patch

from core.extensions import cache, db
from core.services.scheduler_heartbeat import (
    HEARTBEAT_KEY,
    HEARTBEAT_MAX_AGE,
    SchedulerHeartbeatService,
)
from core.utils.timezone import now_utc


def test_health_returns_ok(api_client):
    """GET /api/v1/health returns 200 with expected JSON fields."""
    response = api_client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.content_type == "application/json"

    data = response.get_json()
    assert data["status"] == "ok"
    assert data["database"] == "ok"
    assert data["cache"] == "ok"
    assert "version" in data
    assert "uptime" in data
    assert "timestamp" in data


def test_health_no_auth_required(api_client):
    """Health endpoint should not require authentication."""
    response = api_client.get("/api/v1/health")
    assert response.status_code == 200


def test_health_reports_unhealthy_on_database_failure(api_client):
    """A DB probe failure fails the healthcheck (503), not a silent 200.

    Without this, the container healthcheck (`curl -f`) would keep passing
    while the app can't serve a single real page.
    """
    with patch.object(db.session, "execute", side_effect=Exception("connection refused")):
        response = api_client.get("/api/v1/health")

    assert response.status_code == 503
    data = response.get_json()
    assert data["status"] == "error"
    assert data["database"] == "error"


def test_health_reports_unhealthy_on_cache_failure(api_client):
    """A cache (Redis) probe failure also fails the healthcheck (503)."""
    with patch.object(cache, "get", side_effect=Exception("connection refused")):
        response = api_client.get("/api/v1/health")

    assert response.status_code == 503
    data = response.get_json()
    assert data["status"] == "error"
    assert data["cache"] == "error"


def test_liveness_answers_without_auth(api_client):
    response = api_client.get("/api/v1/health/live/")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_liveness_stays_ok_when_the_database_and_cache_are_down(api_client):
    """A restart would not help a down DB or Redis: liveness never probes them."""
    with (
        patch.object(db.session, "execute", side_effect=Exception("down")) as execute,
        patch.object(cache, "get", side_effect=Exception("down")) as get,
    ):
        response = api_client.get("/api/v1/health/live/")

    assert response.status_code == 200
    execute.assert_not_called()
    get.assert_not_called()


def _beat(age):
    """Store a heartbeat ``age`` old."""
    cache.set(HEARTBEAT_KEY, (now_utc() - age).isoformat())


def test_scheduler_health_is_ok_after_a_recent_beat(api_client):
    SchedulerHeartbeatService().beat()

    response = api_client.get("/api/v1/health/scheduler/")

    assert response.status_code == 200
    data = response.get_json()
    assert data["status"] == "ok"
    assert data["last_beat"] is not None


def test_scheduler_health_fails_on_an_old_beat(api_client):
    _beat(HEARTBEAT_MAX_AGE + timedelta(seconds=1))

    response = api_client.get("/api/v1/health/scheduler/")

    assert response.status_code == 503
    assert response.get_json()["status"] == "stale"


def test_scheduler_health_fails_without_any_beat(api_client):
    cache.delete(HEARTBEAT_KEY)

    response = api_client.get("/api/v1/health/scheduler/")

    assert response.status_code == 503
    assert response.get_json() == {"status": "missing", "last_beat": None}


def test_scheduler_health_fails_when_the_cache_is_down(api_client):
    with patch.object(cache, "get", side_effect=Exception("connection refused")):
        response = api_client.get("/api/v1/health/scheduler/")

    assert response.status_code == 503
    assert response.get_json()["status"] == "error"


def test_a_stopped_scheduler_does_not_fail_the_api_health(api_client):
    """The front waits for the API's check: a stopped scheduler must not hold it back."""
    cache.delete(HEARTBEAT_KEY)

    response = api_client.get("/api/v1/health/")

    assert response.status_code == 200
    assert response.get_json()["scheduler"] == "missing"


def test_a_cache_failure_on_beat_does_not_raise(test_app):
    with test_app.app_context(), patch.object(cache, "set", side_effect=Exception("down")):
        SchedulerHeartbeatService().beat()

"""Rate limits: the service (real Redis, keys of its own), and where they apply."""

from datetime import timedelta
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
import redis

from core.exceptions import RateLimitedError
from core.services.discord_command import MSG_RATE_LIMITED, DiscordCommandService
from core.services.rate_limit import ALERT_LIMIT, NOTIFY_LIMIT, RateLimit, RateLimitService
from tests.api.conftest import make_jwt_token
from tests.constants import TEST_GM_USER_ID
from tests.factories import GameFactory

TWICE = RateLimit(f"test-{uuid4().hex}", 2, timedelta(minutes=1))


@pytest.fixture
def limits(test_app, monkeypatch):
    monkeypatch.setitem(test_app.config, "RATE_LIMITS_ENABLED", True)
    service = RateLimitService()
    service.reset()
    yield service
    service.reset()


def test_refuses_past_the_limit_per_key(limits):
    limits.hit(TWICE, "a")
    limits.hit(TWICE, "a")
    with pytest.raises(RateLimitedError) as refused:
        limits.hit(TWICE, "a")
    assert 1 <= refused.value.details["retry_after"] <= 60
    limits.hit(TWICE, "b")


def test_insisting_does_not_extend_the_window(limits):
    limits.hit(TWICE, "a")
    name = f"QuestMaster:rate:{TWICE.scope}:a"
    limits.client.expire(name, 5)
    for _ in range(3):
        try:
            limits.hit(TWICE, "a")
        except RateLimitedError:
            pass
    assert limits.client.ttl(name) <= 5


def test_an_ipv6_network_is_one_client(limits):
    limits.hit_from_address(TWICE, "2001:db8::1")
    limits.hit_from_address(TWICE, "2001:db8::2")
    with pytest.raises(RateLimitedError):
        limits.hit_from_address(TWICE, "2001:db8::3")
    limits.hit_from_address(TWICE, "2001:db8:0:1::1")


def test_without_redis_nothing_is_limited(limits):
    broken = MagicMock()
    broken.pipeline.side_effect = redis.ConnectionError("down")
    with patch.object(RateLimitService, "_client", broken):
        for _ in range(5):
            limits.hit(TWICE, "a")


def test_token_exchange_is_limited_per_address(limits, api_client):
    def ask(address):
        return api_client.post(
            "/api/v1/auth/token/", json={}, headers={"X-Forwarded-For": address}
        )

    for _ in range(20):
        assert ask("192.0.2.1").status_code == 400
    refused = ask("192.0.2.1")
    assert (refused.status_code, refused.get_json()["code"]) == (429, "RATE_LIMITED")
    assert int(refused.headers["Retry-After"]) >= 1
    assert ask("192.0.2.2").status_code == 400


def test_a_login_over_the_limit_comes_back_with_the_reason(limits, api_client):
    with (
        patch("qm.api.auth._callback_error", return_value=None),
        patch("qm.api.auth.rate_limits.hit_from_address", side_effect=RateLimitedError("x")),
        patch("qm.api.auth.auth_service.login_with_discord_code") as login,
    ):
        response = api_client.get("/api/v1/auth/discord/callback/?code=c&state=s")
    assert response.headers["Location"] == "/?auth_error=RATE_LIMITED"
    login.assert_not_called()


@pytest.mark.parametrize(("path", "limit"), [("alert", ALERT_LIMIT), ("notify", NOTIFY_LIMIT)])
def test_messages_are_limited_per_member(
    limits, test_app, api_client, db_session, mock_discord_lookups, path, limit
):
    game = GameFactory(db_session, status="open", gm_id=TEST_GM_USER_ID, channel="1")
    db_session.commit()
    headers = {"Authorization": f"Bearer {make_jwt_token(test_app, TEST_GM_USER_ID)}"}
    url = f"/api/v1/games/{game.slug}/{path}/"

    with patch("qm.api.game_page.game_service.discord") as discord:
        # An empty message is refused before it counts.
        assert api_client.post(url, json={"message": " "}, headers=headers).status_code == 400
        for _ in range(limit.count):
            response = api_client.post(url, json={"message": "x"}, headers=headers)
            assert response.status_code == 204, response.get_json()
        sent = len(discord.mock_calls)
        assert api_client.post(url, json={"message": "x"}, headers=headers).status_code == 429
        assert len(discord.mock_calls) == sent


@pytest.mark.parametrize("channel", ["1", "elsewhere"])
def test_the_report_command_shares_the_limit(limits, db_session, mock_discord_lookups, channel):
    """In a game's channel or anywhere else: the same reports."""
    GameFactory(db_session, status="open", gm_id=TEST_GM_USER_ID, channel="1")
    db_session.commit()
    for _ in range(ALERT_LIMIT.count):
        limits.hit(ALERT_LIMIT, TEST_GM_USER_ID)
    discord = MagicMock()
    service = DiscordCommandService(discord_service=discord)
    payload = {
        "channel_id": channel,
        "data": {"name": "signaler", "options": [{"name": "message", "value": "x"}]},
        "member": {"user": {"id": TEST_GM_USER_ID, "username": "gm"}},
    }
    assert service._execute(payload) == MSG_RATE_LIMITED
    assert discord.method_calls == []

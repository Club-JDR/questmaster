"""The `events` container's app (asgi_events.py): streams, fan-out, and its weight."""

import asyncio
import json
import subprocess
import sys
from pathlib import Path

import pytest

import asgi_events
from asgi_events import LIST_TOPIC, Hub

ROOT = Path(__file__).resolve().parent.parent


def test_stays_light():
    """Flask, SQLAlchemy and the app package stay out: the container has 64 MB."""
    code = (
        "import sys, asgi_events; "
        "print([m for m in ('flask', 'sqlalchemy', 'qm', 'core') if m in sys.modules])"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == "[]"


class TestHub:
    def test_a_signal_reaches_its_game_and_the_list(self):
        async def scenario():
            hub = Hub()
            game, other, everything = hub.open("game:3"), hub.open("game:4"), hub.open(LIST_TOPIC)
            hub.dispatch(b'{"game": 3, "rev": 17, "extra": "dropped"}')
            return game, other, everything

        game, other, everything = asyncio.run(scenario())
        expected = json.dumps({"game": 3, "rev": 17})
        assert game.get_nowait() == expected
        assert everything.get_nowait() == expected
        assert other.empty()

    @pytest.mark.parametrize("raw", [b"nope", b"{}", b'{"game": "x", "rev": 1}', b"[]"])
    def test_anything_else_is_ignored(self, raw):
        async def scenario():
            hub = Hub()
            queue = hub.open(LIST_TOPIC)
            hub.dispatch(raw)
            return queue

        assert asyncio.run(scenario()).empty()

    def test_a_stream_behind_misses_signals_only(self):
        async def scenario():
            hub = Hub()
            queue = hub.open("game:3")
            for rev in range(asgi_events.QUEUE_SIZE + 5):
                hub.dispatch(json.dumps({"game": 3, "rev": rev}))
            return queue

        assert asyncio.run(scenario()).qsize() == asgi_events.QUEUE_SIZE

    def test_closing_forgets_the_stream(self):
        async def scenario():
            hub = Hub()
            queue = hub.open("game:3")
            hub.close("game:3", queue)
            return hub

        hub = asyncio.run(scenario())
        assert hub.count == 0
        assert hub.streams == {}


async def _request(query: str, *, until_body: int = 1) -> tuple[int, dict, list[str]]:
    """GET the stream; the status, the headers and the first body chunks."""
    sent: list[dict] = []
    disconnect = asyncio.Event()

    async def receive():
        await disconnect.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)
        bodies = [m for m in sent if m["type"] == "http.response.body"]
        if len(bodies) >= until_body or not message.get("more_body", True):
            disconnect.set()
            raise OSError("client gone")

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/api/v1/events/",
        "raw_path": b"/api/v1/events/",
        "query_string": query.encode(),
        "headers": [],
        "server": ("test", 80),
        "client": ("127.0.0.1", 1),
        "root_path": "",
    }
    try:
        await asgi_events.app(scope, receive, send)
    except Exception:  # noqa: BLE001 - the client hanging up ends the response
        pass
    start = next(m for m in sent if m["type"] == "http.response.start")
    headers = {k.decode(): v.decode() for k, v in start["headers"]}
    chunks = [m["body"].decode() for m in sent if m["type"] == "http.response.body"]
    return start["status"], headers, chunks


@pytest.fixture
def hub(monkeypatch):
    """A fresh hub, Redis followed."""
    fresh = Hub()
    fresh.connected = True
    monkeypatch.setattr(asgi_events, "hub", fresh)
    return fresh


class TestStream:
    def test_streams_a_game(self, hub):
        async def scenario():
            task = asyncio.create_task(_request("game=3", until_body=2))
            while not hub.count:
                await asyncio.sleep(0)
            hub.dispatch('{"game": 3, "rev": 5}')
            result = await task
            for _ in range(3):  # the abandoned body is closed by the loop
                await asyncio.sleep(0)
            return result, hub.count

        (status, headers, chunks), left = asyncio.run(scenario())
        assert status == 200
        assert headers["content-type"].startswith("text/event-stream")
        assert headers["x-accel-buffering"] == "no"
        retry = int(chunks[0].removeprefix("retry: ").strip())
        assert asgi_events.LIVE_EVENTS_RETRY_MS[0] <= retry <= asgi_events.LIVE_EVENTS_RETRY_MS[1]
        assert chunks[1] == 'data: {"game": 3, "rev": 5}\n\n'
        assert left == 0  # forgotten once the client left, loop still running

    def test_redis_lost_ends_the_stream(self, hub):
        async def scenario():
            task = asyncio.create_task(_request("list=games", until_body=3))
            while not hub.count:
                await asyncio.sleep(0)
            hub.close_all()
            return await task

        status, _, chunks = asyncio.run(scenario())
        assert status == 200
        assert chunks[-1] == ""  # the end of the body

    @pytest.mark.parametrize("query", ["", "game=x", "game=0", "list=other", "game=3&list=games"])
    def test_refuses_another_query(self, hub, query):
        status, _, _ = asyncio.run(_request(query))
        assert status == 400

    def test_without_redis_the_pages_poll(self, hub):
        hub.connected = False

        status, headers, _ = asyncio.run(_request("game=3"))

        assert status == 503
        assert headers["retry-after"] == "30"

    def test_too_many_streams(self, hub, monkeypatch):
        monkeypatch.setattr(asgi_events, "LIVE_EVENTS_MAX_STREAMS", 1)
        hub.open("game:9")

        status, _, _ = asyncio.run(_request("game=3"))

        assert status == 503

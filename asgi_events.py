"""Live game updates: server-sent events, the `events` container (one uvicorn worker).

``GET /api/v1/events/?game=<id>`` streams the changes of one game,
``?list=games`` those of every game. Each event is a signal only,
``{"game": <id>, "rev": <ms>}``, published on Redis by
``core/services/live_updates.py`` once a change is committed: the page then reloads
what it shows through the API, with its own token. No personal data goes through
here, hence no authentication.

One Redis subscription per process, fanned out to the open streams. While Redis is
out of reach the streams are closed and new ones refused (503): the pages poll
instead, then come back.

Kept apart from the API, which runs synchronous workers that one open stream would
pin, and light: no Flask, SQLAlchemy nor ``qm`` here (``tests/test_asgi_events.py``
checks). Run locally with ``uv run uvicorn asgi_events:app --port 5001``.
"""

import asyncio
import contextlib
import json
import logging
import os
import random
from collections import defaultdict
from collections.abc import AsyncIterator

import redis.asyncio as redis
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, Response, StreamingResponse
from starlette.routing import Route

from config.constants import (
    LIVE_EVENTS_CHANNEL,
    LIVE_EVENTS_HEARTBEAT_SECONDS,
    LIVE_EVENTS_MAX_STREAMS,
    LIVE_EVENTS_PATH,
    LIVE_EVENTS_RETRY_MS,
)

logger = logging.getLogger("asgi_events")

#: The topic every game's signals also go to.
LIST_TOPIC = "list:games"
# Signals a stream may lag behind before it misses some: its page reloads anyway.
QUEUE_SIZE = 16
# Waits between two attempts to reach Redis, growing up to the last one.
RECONNECT_DELAYS_SECONDS = (1, 2, 5, 10)
_CLOSE = None  # put in a stream's queue: the stream ends


class Hub:
    """The open streams, by topic, and what Redis tells them."""

    def __init__(self) -> None:
        """Start with no stream and Redis not reached yet."""
        self.streams: defaultdict[str, set[asyncio.Queue]] = defaultdict(set)
        self.connected = False

    @property
    def count(self) -> int:
        """Number of open streams."""
        return sum(len(queues) for queues in self.streams.values())

    def open(self, topic: str) -> asyncio.Queue:
        """Register a stream.

        Args:
            topic: ``game:<id>`` or ``list:games``.

        Returns:
            The queue its signals arrive in.
        """
        queue: asyncio.Queue = asyncio.Queue(QUEUE_SIZE)
        self.streams[topic].add(queue)
        return queue

    def close(self, topic: str, queue: asyncio.Queue) -> None:
        """Forget a stream.

        Args:
            topic: The stream's topic.
            queue: Its queue.
        """
        queues = self.streams.get(topic)
        if queues is not None:
            queues.discard(queue)
            if not queues:
                del self.streams[topic]

    def dispatch(self, raw: bytes | str) -> None:
        """Pass a signal from Redis on to the streams of its game and of the list.

        Args:
            raw: The message, ``{"game": <id>, "rev": <ms>}``; anything else is ignored.
        """
        try:
            message = json.loads(raw)
            game_id, rev = int(message["game"]), int(message["rev"])
        except ValueError, TypeError, KeyError:
            logger.warning("Live update ignored: not a game signal.")
            return
        data = json.dumps({"game": game_id, "rev": rev})
        for topic in (f"game:{game_id}", LIST_TOPIC):
            for queue in self.streams.get(topic, ()):
                with contextlib.suppress(asyncio.QueueFull):  # behind: its next reload catches up
                    queue.put_nowait(data)

    def close_all(self) -> None:
        """End every stream (Redis lost, or shutting down)."""
        for queues in self.streams.values():
            for queue in queues:
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait(_CLOSE)

    async def listen(self, client: redis.Redis) -> None:
        """Follow the Redis channel until cancelled, reconnecting when it drops.

        Args:
            client: The Redis client.
        """
        failures = 0
        while True:
            try:
                async with client.pubsub(ignore_subscribe_messages=True) as pubsub:
                    await pubsub.subscribe(LIVE_EVENTS_CHANNEL)
                    self.connected, failures = True, 0
                    logger.info("Live updates: subscribed to Redis.")
                    while True:
                        message = await pubsub.get_message(timeout=LIVE_EVENTS_HEARTBEAT_SECONDS)
                        if message is not None and message["type"] == "message":
                            self.dispatch(message["data"])
            except (redis.RedisError, OSError) as exc:
                if self.connected or not failures:
                    logger.warning(f"Live updates: Redis lost, pages poll meanwhile ({exc}).")
            finally:
                if self.connected:
                    self.connected = False
                    self.close_all()
            await asyncio.sleep(RECONNECT_DELAYS_SECONDS[min(failures, 3)])
            failures += 1


hub = Hub()


def _topic(request: Request) -> str | None:
    """The topic a stream asks for, or None if it asks for nothing valid."""
    params = request.query_params
    game = params.get("game", "")
    if game.isascii() and game.isdigit() and 0 < int(game) < 2**31 and "list" not in params:
        return f"game:{int(game)}"
    if params.get("list") == "games" and "game" not in params:
        return LIST_TOPIC
    return None


async def _events(topic: str, queue: asyncio.Queue) -> AsyncIterator[str]:
    """A stream's body: its reconnection delay, then signals and heartbeats."""
    try:
        yield f"retry: {random.randint(*LIVE_EVENTS_RETRY_MS)}\n\n"
        while True:
            try:
                data = await asyncio.wait_for(queue.get(), LIVE_EVENTS_HEARTBEAT_SECONDS)
            except TimeoutError:
                yield ": ping\n\n"  # also how a closed tab's stream is noticed
                continue
            if data is _CLOSE:
                return
            yield f"data: {data}\n\n"
    finally:
        hub.close(topic, queue)


async def stream(request: Request) -> Response:
    """Stream the signals of a game or of the list.

    Args:
        request: ``?game=<id>`` or ``?list=games``.

    Returns:
        The event stream; 400 on another query, 503 without Redis or with too
        many streams open (the page polls instead).
    """
    topic = _topic(request)
    if topic is None:
        return PlainTextResponse("Expected ?game=<id> or ?list=games.", status_code=400)
    if not hub.connected or hub.count >= LIVE_EVENTS_MAX_STREAMS:
        return PlainTextResponse(
            "Live updates unavailable.", status_code=503, headers={"Retry-After": "30"}
        )
    queue = hub.open(topic)
    return StreamingResponse(
        _events(topic, queue),
        media_type="text/event-stream",
        # No buffering on the way (front's nginx), no caching.
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


async def health(_request: Request) -> Response:
    """Liveness of the process, and whether Redis is followed.

    Args:
        _request: Unused.

    Returns:
        Always 200: without Redis the pages poll, the process itself is fine.
    """
    return JSONResponse({"status": "ok", "redis": hub.connected, "streams": hub.count})


@contextlib.asynccontextmanager
async def lifespan(_app: Starlette) -> AsyncIterator[None]:
    """Follow Redis while the app runs; close the streams on the way out.

    Args:
        _app: The app.

    Yields:
        Once listening started.
    """
    client = redis.Redis(
        host=os.environ.get("REDIS_HOST") or "localhost",
        port=int(os.environ.get("REDIS_PORT") or 6379),
        socket_connect_timeout=2,
        health_check_interval=LIVE_EVENTS_HEARTBEAT_SECONDS,
    )
    listener = asyncio.create_task(hub.listen(client))
    try:
        yield
    finally:
        listener.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await listener
        hub.connected = False
        hub.close_all()
        await client.aclose()


logging.basicConfig(
    level=os.environ.get("QM_LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

app = Starlette(
    routes=[
        Route(LIVE_EVENTS_PATH, stream),
        Route(f"{LIVE_EVENTS_PATH}health/", health),
    ],
    lifespan=lifespan,
)

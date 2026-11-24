"""Test data factories for QuestMaster models.

Provides factories that reduce boilerplate across test files.
Each factory generates valid model instances with sensible defaults;
tests only need to override the fields relevant to the scenario under test.

Usage::

    # In a test or fixture:
    game = GameFactory(db_session, name="My Game", status="open")
    user = UserFactory(db_session)
    trophy = TrophyFactory(db_session, name="First Blood", unique=True)
"""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from core.models import (
    AppLog,
    Channel,
    DiscordMessage,
    Game,
    GameEvent,
    GameSession,
    Infraction,
    Media,
    Page,
    Post,
    Redirect,
    SpecialEvent,
    System,
    Trophy,
    User,
    UserTrophy,
    Vtt,
)
from core.utils.timezone import APP_TIMEZONE
from tests.constants import TEST_ADMIN_USER_ID


def _unique_id():
    return uuid4().hex[:8]


def _unique_discord_id():
    """Generate a unique 18-digit Discord-style ID."""
    return str(uuid4().int)[:18]


def _localize(value):
    """Coerce a naive datetime to aware Europe/Paris, pass aware values through.

    Game.date / GameSession.start / end are aware ``DateTime(timezone=True)``
    columns; a naive value would otherwise reach the DB and be silently
    reinterpreted per the session's timezone (typically UTC), which is
    exactly the naive/aware mixing the app tries to avoid. Localizing (not
    just tagging as UTC) matches "how production builds dates from form
    input" — the displayed wall-clock hour of a factory default stays what
    it looks like.

    Args:
        value: A datetime (naive or aware), or None.

    Returns:
        The aware equivalent, or None unchanged.
    """
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=APP_TIMEZONE)
    return value


def GameFactory(session, **overrides):
    """Create and persist a Game instance with sensible defaults.

    Args:
        session: The SQLAlchemy session (typically the ``db_session`` fixture).
        **overrides: Any Game column values to override.

    Returns:
        A flushed Game instance with a generated ID.
    """
    uid = _unique_id()
    defaults = {
        "name": f"Test Game {uid}",
        "slug": f"test-game-{uid}",
        "type": "oneshot",
        "length": "3h",
        "gm_id": TEST_ADMIN_USER_ID,
        "system_id": 1,
        "description": "A test game",
        "restriction": "all",
        "party_size": 4,
        "xp": "all",
        "date": datetime(2025, 6, 15, 20, 0),
        "session_length": Decimal("3.0"),
        "characters": "self",
        "classification": {
            "action": 2,
            "investigation": 2,
            "interaction": 1,
            "horror": 1,
        },
        "ambience": ["serious"],
        "status": "draft",
    }
    defaults.update(overrides)
    defaults["date"] = _localize(defaults.get("date"))
    game = Game(**defaults)
    session.add(game)
    session.flush()
    return game


def UserFactory(session, **overrides):
    """Create and persist a User instance.

    Args:
        session: The SQLAlchemy session.
        **overrides: Any User column values to override.
            Supports ``not_player_as_of`` and ``last_seen_at``, set after construction.

    Returns:
        A flushed User instance.
    """
    not_player_as_of = overrides.pop("not_player_as_of", None)
    last_seen_at = overrides.pop("last_seen_at", None)
    uid = _unique_id()
    defaults = {
        "id": _unique_discord_id(),
        "name": f"TestUser-{uid}",
        "username": f"testuser-{uid}",
    }
    defaults.update(overrides)
    user = User(**defaults)
    if not_player_as_of is not None:
        user.not_player_as_of = not_player_as_of
    user.last_seen_at = last_seen_at
    session.add(user)
    session.flush()
    return user


def TrophyFactory(session, **overrides):
    """Create and persist a Trophy instance.

    Args:
        session: The SQLAlchemy session.
        **overrides: Any Trophy column values to override.

    Returns:
        A flushed Trophy instance.
    """
    uid = _unique_id()
    defaults = {
        "name": f"Test Trophy {uid}",
        "unique": False,
        "icon": None,
    }
    defaults.update(overrides)
    trophy = Trophy(**defaults)
    session.add(trophy)
    session.flush()
    return trophy


def UserTrophyFactory(session, **overrides):
    """Create and persist a UserTrophy instance.

    Args:
        session: The SQLAlchemy session.
        **overrides: Must include ``user_id`` and ``trophy_id``.

    Returns:
        A flushed UserTrophy instance.
    """
    defaults = {
        "quantity": 1,
    }
    defaults.update(overrides)
    user_trophy = UserTrophy(**defaults)
    session.add(user_trophy)
    session.flush()
    return user_trophy


def GameSessionFactory(session, **overrides):
    """Create and persist a GameSession instance.

    Args:
        session: The SQLAlchemy session.
        **overrides: Must include ``game_id``.

    Returns:
        A flushed GameSession instance.
    """
    defaults = {
        "start": datetime(2025, 9, 1, 20, 0),
        "end": datetime(2025, 9, 1, 23, 0),
    }
    defaults.update(overrides)
    defaults["start"] = _localize(defaults.get("start"))
    defaults["end"] = _localize(defaults.get("end"))
    game_session = GameSession(**defaults)
    session.add(game_session)
    session.flush()
    return game_session


def GameEventFactory(session, **overrides):
    """Create and persist a GameEvent instance.

    Args:
        session: The SQLAlchemy session.
        **overrides: Must include ``game_id`` and ``action``.

    Returns:
        A flushed GameEvent instance.
    """
    defaults = {
        "action": "create",
        "description": "Test event",
    }
    defaults.update(overrides)
    event = GameEvent(**defaults)
    session.add(event)
    session.flush()
    return event


def InfractionFactory(session, **overrides):
    """Create and persist an Infraction instance.

    Args:
        session: The SQLAlchemy session.
        **overrides: Any Infraction column values to override.
            When ``user_id`` is absent, a new user is created for it.

    Returns:
        A flushed Infraction instance.
    """
    if "user_id" not in overrides:
        overrides["user_id"] = UserFactory(session).id
    defaults = {
        "reason": f"Test infraction {_unique_id()}",
        "severity": 1,
    }
    defaults.update(overrides)
    infraction = Infraction(**defaults)
    session.add(infraction)
    session.flush()
    return infraction


def AppLogFactory(session, **overrides):
    """Create and persist an AppLog instance.

    Args:
        session: The SQLAlchemy session.
        **overrides: Any AppLog column values to override.

    Returns:
        A flushed AppLog instance.
    """
    defaults = {
        "timestamp": datetime.now(timezone.utc),
        "level": "INFO",
        "level_no": 20,
        "logger": "qm.test",
        "message": f"Test log {_unique_id()}",
    }
    defaults.update(overrides)
    log = AppLog(**defaults)
    session.add(log)
    session.flush()
    return log


def SystemFactory(session, **overrides):
    """Create and persist a System instance.

    Args:
        session: The SQLAlchemy session.
        **overrides: Any System column values to override.

    Returns:
        A flushed System instance.
    """
    uid = _unique_id()
    defaults = {
        "name": f"Test System {uid}",
        "icon": "test.png",
    }
    defaults.update(overrides)
    system = System(**defaults)
    session.add(system)
    session.flush()
    return system


def VttFactory(session, **overrides):
    """Create and persist a Vtt instance.

    Args:
        session: The SQLAlchemy session.
        **overrides: Any Vtt column values to override.

    Returns:
        A flushed Vtt instance.
    """
    uid = _unique_id()
    defaults = {
        "name": f"Test VTT {uid}",
        "icon": "test.png",
    }
    defaults.update(overrides)
    vtt = Vtt(**defaults)
    session.add(vtt)
    session.flush()
    return vtt


def ChannelFactory(session, **overrides):
    """Create and persist a Channel instance.

    Args:
        session: The SQLAlchemy session.
        **overrides: Any Channel column values to override.

    Returns:
        A flushed Channel instance.
    """
    defaults = {
        "id": _unique_discord_id(),
        "type": "oneshot",
        "size": 20,
    }
    defaults.update(overrides)
    channel = Channel(**defaults)
    session.add(channel)
    session.flush()
    return channel


def DiscordMessageFactory(session, **overrides):
    """Create and persist a DiscordMessage instance.

    Args:
        session: The SQLAlchemy session.
        **overrides: Any DiscordMessage column values to override.

    Returns:
        A flushed DiscordMessage instance (an embed by default).
    """
    defaults = {
        "discord_msg_id": _unique_discord_id(),
        "channel_id": "555000111222333444",
        "channel_label": "Annonces",
        "embeds": [{"title": "Test title", "description": "Test description"}],
    }
    defaults.update(overrides)
    message = DiscordMessage(**defaults)
    session.add(message)
    session.flush()
    return message


def SpecialEventFactory(session, **overrides):
    """Create and persist a SpecialEvent instance.

    Args:
        session: The SQLAlchemy session.
        **overrides: Any SpecialEvent column values to override.

    Returns:
        A flushed SpecialEvent instance.
    """
    uid = _unique_id()
    defaults = {
        "name": f"Test Event {uid}",
        "emoji": "\U0001f3b2",
        "color": 0xFF5733,
        "active": False,
    }
    defaults.update(overrides)
    event = SpecialEvent(**defaults)
    session.add(event)
    session.flush()
    return event


def MediaFactory(session, **overrides):
    """Create and persist a Media instance.

    Args:
        session: The SQLAlchemy session.
        **overrides: Any Media column values to override.

    Returns:
        A flushed Media instance.
    """
    uid = _unique_id()
    defaults = {
        "original_name": f"image-{uid}.png",
        "path": f"2026/11/{uuid4()}.webp",
        "mime": "image/webp",
        "kind": "image",
        "size": 1024,
        "width": 640,
        "height": 360,
        "alt_text": f"Test image {uid}",
    }
    defaults.update(overrides)
    media = Media(**defaults)
    session.add(media)
    session.flush()
    return media


def PageFactory(session, **overrides):
    """Create and persist a Page instance.

    Args:
        session: The SQLAlchemy session.
        **overrides: Any Page column values to override.

    Returns:
        A flushed Page instance.
    """
    uid = _unique_id()
    defaults = {
        "slug": f"page-{uid}",
        "title": f"Test page {uid}",
        "body_md": "Contenu de la page.",
    }
    defaults.update(overrides)
    page = Page(**defaults)
    session.add(page)
    session.flush()
    return page


def PostFactory(session, **overrides):
    """Create and persist a Post instance.

    Args:
        session: The SQLAlchemy session.
        **overrides: Any Post column values to override.

    Returns:
        A flushed Post instance.
    """
    uid = _unique_id()
    defaults = {
        "slug": f"post-{uid}",
        "title": f"Test post {uid}",
        "excerpt": "Résumé de l'article.",
        "body_md": "Contenu de l'article.",
    }
    defaults.update(overrides)
    post = Post(**defaults)
    session.add(post)
    session.flush()
    return post


def RedirectFactory(session, **overrides):
    """Create and persist a Redirect instance.

    Args:
        session: The SQLAlchemy session.
        **overrides: Any Redirect column values to override.

    Returns:
        A flushed Redirect instance.
    """
    defaults = {
        "source_path": f"/old/{_unique_id()}/",
        "target_url": "/actualites/",
    }
    defaults.update(overrides)
    redirect = Redirect(**defaults)
    session.add(redirect)
    session.flush()
    return redirect

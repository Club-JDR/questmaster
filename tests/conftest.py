"""Root test configuration.

Provides the Flask test app, transactional database sessions with
automatic rollback, and seeded reference data fixtures.
"""

from dotenv import load_dotenv

# Load env BEFORE importing app
config = load_dotenv()

import os

# A Redis database of their own, read when config.settings is imported: the tests
# must never clear the dev instance's cache nor queue its scheduler fake users.
TEST_REDIS_DB = "15"
os.environ["QM_REDIS_DB"] = TEST_REDIS_DB

from collections.abc import Iterable
from contextlib import contextmanager
from unittest.mock import patch

import pytest
from sqlalchemy import event, text

from core.client.discord import Discord
from core.client.profile_refresh_queue import take_turn
from core.extensions import _setup_test_database, db
from core.logging_config import stop_queue_listener
from core.models import Channel, System, User, Vtt
from qm import create_app
from tests.constants import (
    TEST_ADMIN_USER_ID,
    TEST_ADMIN_USER_NAME,
    TEST_CAMPAIGN_CHANNEL_ID,
    TEST_GM_USER_ID,
    TEST_GM_USER_NAME,
    TEST_ONESHOT_CHANNEL_ID,
    TEST_REGULAR_USER_ID,
    TEST_REGULAR_USER_NAME,
    TEST_SYSTEM_NAME,
    TEST_VTT_NAME,
)
from tests.discord_live import sweep_leftovers, sweep_run


def pytest_addoption(parser):
    """Register the ``--drop-db`` flag used to wipe the test DB on teardown."""
    parser.addoption(
        "--drop-db",
        action="store_true",
        default=False,
        help=(
            "Drop all database tables after the test module finishes. "
            "Use in CI for a guaranteed clean slate; off by default so a "
            "developer's local test database is left intact."
        ),
    )


class InMemoryProfileRefreshQueue:
    """``ProfileRefreshQueue`` kept in memory: requests in tests queue fixture users only."""

    def __init__(self) -> None:
        self.user_ids: set[str] = set()
        self.last: str | None = None

    def push(self, user_ids: Iterable[str]) -> None:
        """Queue users for a refresh."""
        self.user_ids.update(user_ids)

    def pop(self, count: int) -> list[str]:
        """Take up to ``count`` queued users off the queue."""
        return [self.user_ids.pop() for _ in range(min(count, len(self.user_ids)))]

    def next_in_turn(self, user_ids: Iterable[str], count: int) -> list[str]:
        """Take users in turn."""
        turn = take_turn(user_ids, self.last, count)
        self.last = turn[-1] if turn else self.last
        return turn

    def size(self) -> int:
        """Return how many users are waiting for a refresh."""
        return len(self.user_ids)


@pytest.fixture(scope="module")
def test_app(request):
    """Create and configure the Flask test application."""
    app = create_app()
    app.config["RATE_LIMITS_ENABLED"] = False  # on where it is tested
    app.config["LIVE_UPDATES_ENABLED"] = False  # likewise
    # Never HelloAsso from the tests, whatever the .env holds: a test passes its mock.
    app.config["HELLOASSO_CLIENT_ID"] = None
    # The Redis queue is tested on its own (tests/utils/test_profile_refresh_queue.py).
    app.extensions["profile_refresh_queue"] = InMemoryProfileRefreshQueue()
    with app.app_context():
        _setup_test_database()
        yield app
        db.session.remove()
        # Only drop tables when explicitly requested (``--drop-db``) or when the
        # CI env var is set. Locally we leave the database intact so a
        # developer's test DB is not wiped; idempotent seeding
        # (_seed_test_data) makes re-runs safe.
        if request.config.getoption("--drop-db") or os.environ.get("CI"):
            # Flush the queued log records first: written after the drop, each
            # one fails on the missing app_log table and prints a stack trace.
            stop_queue_listener()
            db.drop_all()


@pytest.fixture
def db_session(test_app):
    """Provide a transactional database session that rolls back after each test.

    Uses nested transactions (savepoints) so that even service-layer code
    calling ``db.session.commit()`` writes to a savepoint rather than the
    real transaction.  The outer transaction is rolled back in teardown,
    leaving the database unchanged between tests.

    Flask-SQLAlchemy's ``Session.get_bind()`` ignores a ``bind=`` passed to the
    sessionmaker and always routes to the real engine, so binding via kwargs
    alone silently opens a *separate* connection whose commits escape this
    transaction (the reason tests used to leak rows unless ``--drop-db`` was
    passed). We therefore override ``get_bind()`` for the duration of the test
    to pin every session to our connection. Reconfiguring the *existing*
    ``db.session`` scoped_session in-place (rather than replacing it) means
    module-level service singletons whose repositories captured ``db.session``
    at import time transparently use the same transactional connection.
    """
    from flask_sqlalchemy.session import Session as FlaskSQLAlchemySession

    with test_app.app_context():
        connection = db.engine.connect()
        transaction = connection.begin()

        # Pin every session to our connection and intercept commits as
        # savepoints, so nothing written during the test survives teardown.
        original_get_bind = FlaskSQLAlchemySession.get_bind
        original_kw = dict(db.session.session_factory.kw)
        db.session.remove()
        FlaskSQLAlchemySession.get_bind = lambda self, *args, **kwargs: connection
        db.session.session_factory.kw.update({"join_transaction_mode": "create_savepoint"})
        # No rules in force, whatever the dev database holds: they would ask every test member
        # to accept them before registering (``published_rules`` publishes some).
        connection.execute(text("DELETE FROM rule_version"))

        yield db.session

        db.session.remove()
        FlaskSQLAlchemySession.get_bind = original_get_bind
        db.session.session_factory.kw = original_kw
        transaction.rollback()
        connection.close()


@pytest.fixture
def count_queries(test_app):
    """Count the SQL statements run inside a block, savepoints aside (N+1 tests).

    Usage: ``with count_queries() as statements: client.get(...)``, then
    ``len(statements)``.

    Returns:
        A context manager yielding the list of executed SQL statements.
    """

    @contextmanager
    def _count():
        statements: list[str] = []

        def _record(conn, cursor, statement, *args):
            # The savepoints are the test transaction's (db_session), not the app's.
            if "SAVEPOINT" not in statement[:30]:
                statements.append(statement)

        event.listen(db.engine, "before_cursor_execute", _record)
        try:
            yield statements
        finally:
            event.remove(db.engine, "before_cursor_execute", _record)

    return _count


@pytest.fixture(scope="module")
def discord_session():
    """Provide a Discord API client (requires live credentials)."""
    return Discord(os.getenv("DISCORD_GUILD_ID"), os.getenv("DISCORD_BOT_TOKEN"))


@pytest.fixture(scope="session", autouse=True)
def clean_live_discord(request):
    """Leave the live Discord test server without this run's channels and roles.

    Only when ``integration`` tests are selected; sweeps an interrupted run's first.
    """
    if not any(item.get_closest_marker("integration") for item in request.session.items):
        yield
        return
    discord = Discord(os.getenv("DISCORD_GUILD_ID"), os.getenv("DISCORD_BOT_TOKEN"))
    sweep_leftovers(discord)
    yield
    sweep_run(discord)


@pytest.fixture
def client(test_app):
    """Provide a Flask test client."""
    return test_app.test_client()


@pytest.fixture
def regular_user(test_app):
    """Return the pre-seeded regular user."""
    return db.session.get(User, TEST_REGULAR_USER_ID)


@pytest.fixture
def admin_user(test_app):
    """Return the pre-seeded admin user."""
    return db.session.get(User, TEST_ADMIN_USER_ID)


@pytest.fixture
def gm_user(test_app):
    """Return the pre-seeded GM user (GM + player, not admin)."""
    return db.session.get(User, TEST_GM_USER_ID)


@pytest.fixture
def default_system(test_app):
    """Return the pre-seeded RPG system."""
    return System.query.filter_by(name=TEST_SYSTEM_NAME).one()


@pytest.fixture
def default_vtt(test_app):
    """Return the pre-seeded VTT."""
    return Vtt.query.filter_by(name=TEST_VTT_NAME).one()


@pytest.fixture
def oneshot_channel(test_app):
    """Return the pre-seeded one-shot channel."""
    return db.session.get(Channel, TEST_ONESHOT_CHANNEL_ID)


@pytest.fixture
def campaign_channel(test_app):
    """Return the pre-seeded campaign channel."""
    return db.session.get(Channel, TEST_CAMPAIGN_CHANNEL_ID)


@pytest.fixture
def bot_user_id(test_app):
    """Return the Discord bot client ID from the environment."""
    return os.environ.get("DISCORD_CLIENT_ID")


@pytest.fixture(scope="module")
def test_channel_id(test_app):
    """Return the Discord test channel ID from the environment."""
    return os.environ.get("UNITTEST_CHANNEL_ID")


@pytest.fixture
def mock_discord_lookups(test_app):
    """Patch Discord API lookups so views work without live credentials.

    Yields a mutable ``role_map`` dict keyed by user ID.  Tests can add
    entries to grant custom role sets to dynamically-created users.

    Default mappings:
        * Admin user (Notsag)  -> GM + admin + player roles
        * GM user (Jadow)     -> GM + player roles (not admin)
        * All others           -> player role only
    """
    gm_role = test_app.config["DISCORD_GM_ROLE_ID"]
    admin_role = test_app.config["DISCORD_ADMIN_ROLE_ID"]
    player_role = test_app.config["DISCORD_PLAYER_ROLE_ID"]

    role_map = {
        TEST_ADMIN_USER_ID: [gm_role, admin_role, player_role],
        TEST_GM_USER_ID: [gm_role, player_role],
    }

    def fake_get_user_roles(user_id):
        return role_map.get(user_id, [player_role])

    def fake_get_user_profile(user_id, force_refresh=False):
        names = {
            TEST_ADMIN_USER_ID: TEST_ADMIN_USER_NAME,
            TEST_GM_USER_ID: TEST_GM_USER_NAME,
            TEST_REGULAR_USER_ID: TEST_REGULAR_USER_NAME,
        }
        return {
            "name": names.get(user_id, "TestUser"),
            "avatar": "/static/img/default_avatar.png",
        }

    with (
        patch("core.models.user.get_user_roles", side_effect=fake_get_user_roles),
        patch("core.models.user.get_user_profile", side_effect=fake_get_user_profile),
    ):
        yield role_map


@pytest.fixture
def published_rules(db_session):
    """The general rules in force: « Respect » then « Ponctualité », version 1 (GM rules unpublished).

    Returns:
        The ``RulesService`` that published them, its outbox's Discord mocked.
    """
    from unittest.mock import Mock

    from core.models import RuleArticle, RuleVersion
    from core.services.discord_outbox import DiscordOutboxService
    from core.services.rules import RulesService

    for model in (RuleVersion, RuleArticle):
        db_session.query(model).delete()
    rules = RulesService(outbox=DiscordOutboxService(discord_service=Mock()))
    for title in ("Respect", "Ponctualité"):
        rules.create("general", {"emoji": "🤝", "title": title, "body_md": f"{title}."})
    rules.publish("general", None)
    return rules

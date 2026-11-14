"""Root test configuration.

Provides the Flask test app, transactional database sessions with
automatic rollback, and seeded reference data fixtures.
"""

from dotenv import load_dotenv

# Load env BEFORE importing app
config = load_dotenv()

import os
from contextlib import contextmanager
from unittest.mock import patch

import pytest
from sqlalchemy import event

from core.client.discord import Discord
from core.extensions import _setup_test_database, db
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


@pytest.fixture(scope="module")
def test_app(request):
    """Create and configure the Flask test application."""
    app = create_app()
    with app.app_context():
        _setup_test_database()
        yield app
        db.session.remove()
        # Only drop tables when explicitly requested (``--drop-db``) or when the
        # CI env var is set. Locally we leave the database intact so a
        # developer's test DB is not wiped; idempotent seeding
        # (_seed_test_data) makes re-runs safe.
        if request.config.getoption("--drop-db") or os.environ.get("CI"):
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
def logged_in_admin(test_app, admin_user):
    """Provide a Flask test client logged in as the admin user."""
    client = test_app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = admin_user.id
    return client


@pytest.fixture
def logged_in_gm(test_app, gm_user):
    """Provide a Flask test client logged in as a GM (non-admin) user."""
    client = test_app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = gm_user.id
    return client


@pytest.fixture
def logged_in_user(test_app, regular_user):
    """Provide a Flask test client logged in as a regular user."""
    client = test_app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = regular_user.id
    return client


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

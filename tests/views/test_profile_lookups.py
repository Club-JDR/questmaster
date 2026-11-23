"""How a request looks up the Discord profiles of the users it loads (``ProfileLookup``)."""

from unittest.mock import patch

import pytest

from tests.factories import UserFactory


@pytest.mark.parametrize(("path", "lookups"), [("/admin/", "off"), ("/api/v1/health/", "cached")])
def test_request_profile_lookups(test_app, path, lookups):
    """Admin pages never look profiles up, API requests only in Redis; live again afterwards."""
    from core.models import user as user_module

    with test_app.test_request_context(path):
        test_app.preprocess_request()
        assert user_module._profile_lookup.get() == lookups
        test_app.do_teardown_request()
        assert user_module._profile_lookup.get() == "live"


def test_users_loaded_in_a_request_never_call_discord(test_app, db_session):
    """A profile missing from Redis keeps the stored name: no Discord call in a request."""
    from core.extensions import cache
    from core.models import User

    user_id = UserFactory(db_session, name="Stored").id
    cache.delete(f"user_profile_{user_id}")
    db_session.expunge_all()

    with (
        patch("core.models.user.get_bot") as mock_get_bot,
        test_app.test_request_context("/api/v1/stats/"),
    ):
        test_app.preprocess_request()
        loaded = db_session.get(User, user_id)
        test_app.do_teardown_request()

    mock_get_bot.return_value.get_user.assert_not_called()
    assert loaded.name == "Stored"

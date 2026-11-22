import random
from datetime import datetime
from unittest.mock import patch

import pytest

from core.exceptions import NotFoundError, ValidationError
from core.models import User
from core.services.user import UserService
from tests.constants import TEST_ADMIN_USER_ID, TEST_REGULAR_USER_ID
from tests.factories import UserFactory


class TestUserService:
    def test_get_by_id(self, db_session):
        service = UserService()
        user = service.get_by_id(TEST_ADMIN_USER_ID)
        assert user is not None
        assert user.id == TEST_ADMIN_USER_ID

    def test_get_by_id_not_found(self, db_session):
        service = UserService()
        with pytest.raises(NotFoundError):
            service.get_by_id("000000000000000000")

    def test_get_all(self, db_session):
        service = UserService()
        users = service.get_all()
        assert len(users) >= 2

    def test_get_or_create_existing(self, db_session):
        service = UserService()
        user, created = service.get_or_create(TEST_ADMIN_USER_ID)
        assert user is not None
        assert created is False

    @patch("core.services.user._get_user_profile", return_value={"error": True})
    def test_get_or_create_new(self, _mock_profile, db_session):
        user_id = str(random.randint(10**17, 10**18 - 1))
        service = UserService()
        user, created = service.get_or_create(user_id, name="NewTestUser")
        assert user is not None
        assert user.id == user_id
        assert created is True
        # Verify it persists
        found = db_session.get(User, user_id)
        assert found is not None

    @patch("core.services.user._get_user_profile")
    def test_get_or_create_new_loads_the_discord_profile(self, mock_profile, db_session):
        user_id = str(random.randint(10**17, 10**18 - 1))
        mock_profile.return_value = {"name": "Fresh", "avatar": "/f.png", "username": "fresh"}

        user, _ = UserService().get_or_create(user_id, name="NewTestUser")

        mock_profile.assert_called_once_with(user_id)
        assert (user.name, user.avatar) == ("Fresh", "/f.png")

    @patch("core.services.user._get_user_profile")
    def test_sync_profile_stores_the_profile(self, mock_profile, db_session):
        user = UserFactory(db_session, name="Old")
        mock_profile.return_value = {"name": "New", "avatar": "/n.png", "username": "new"}

        UserService().sync_profile(user)

        stored = db_session.query(User.name).filter(User.id == user.id).scalar()
        assert (stored, user.name, user.avatar) == ("New", "New", "/n.png")

    @patch("core.services.user._get_user_profile")
    def test_sync_profile_keeps_the_user_on_a_failed_lookup(self, mock_profile, db_session):
        user = UserFactory(db_session, name="Kept")
        mock_profile.return_value = {"name": "Inconnu", "avatar": "/d.png", "error": True}

        UserService().sync_profile(user)

        assert db_session.query(User.name).filter(User.id == user.id).scalar() == "Kept"

    def test_get_active_users_excludes_inactive(self, db_session):
        inactive_user = UserFactory(db_session, not_player_as_of=datetime(2025, 1, 1))
        service = UserService()
        active_users = service.get_active_users()
        active_ids = [u.id for u in active_users]
        assert inactive_user.id not in active_ids

    def test_get_inactive_users(self, db_session):
        inactive_user = UserFactory(db_session, not_player_as_of=datetime(2025, 1, 1))
        service = UserService()
        inactive_users = service.get_inactive_users()
        inactive_ids = [u.id for u in inactive_users]
        assert inactive_user.id in inactive_ids

    def test_validate_impersonation_target(self, db_session):
        service = UserService()
        target = service.validate_impersonation_target(TEST_ADMIN_USER_ID, TEST_REGULAR_USER_ID)
        assert target.id == TEST_REGULAR_USER_ID

    def test_validate_impersonation_target_self_rejected(self, db_session):
        service = UserService()
        with pytest.raises(ValidationError):
            service.validate_impersonation_target(TEST_ADMIN_USER_ID, TEST_ADMIN_USER_ID)

    def test_validate_impersonation_target_not_found(self, db_session):
        service = UserService()
        with pytest.raises(NotFoundError):
            service.validate_impersonation_target(TEST_ADMIN_USER_ID, "000000000000000000")

    def test_get_active_user_ids(self, db_session):
        active_user = UserFactory(db_session)
        inactive_user = UserFactory(db_session, not_player_as_of=datetime(2025, 1, 1))
        service = UserService()
        ids = service.get_active_user_ids()
        assert active_user.id in ids
        assert inactive_user.id not in ids

    def test_get_inactive_user_ids(self, db_session):
        active_user = UserFactory(db_session)
        inactive_user = UserFactory(db_session, not_player_as_of=datetime(2025, 1, 1))
        service = UserService()
        ids = service.get_inactive_user_ids()
        assert inactive_user.id in ids
        assert active_user.id not in ids

    def test_get_by_ids(self, db_session):
        user1 = UserFactory(db_session)
        user2 = UserFactory(db_session)
        service = UserService()
        results = service.get_by_ids([user1.id, user2.id])
        result_ids = [u.id for u in results]
        assert user1.id in result_ids
        assert user2.id in result_ids

    def test_mark_inactive(self, db_session):
        user = UserFactory(db_session)
        service = UserService()
        result = service.mark_inactive(user.id)
        assert result.not_player_as_of is not None

    def test_clear_inactive(self, db_session):
        user = UserFactory(db_session, not_player_as_of=datetime(2025, 1, 1))
        service = UserService()
        result = service.clear_inactive(user.id)
        assert result.not_player_as_of is None

    def test_persist_profile_writes_name_to_db(self, db_session):
        """persist_profile must actually update the stored name (not a no-op).

        Reads the raw column to bypass User.init_on_load, which resolves the
        display name at load time and previously masked the missing write.
        """
        user = UserFactory(db_session, name="Inconnu")
        service = UserService()

        service.persist_profile(
            user.id, {"name": "RealName", "avatar": "/a.png", "username": "realname"}
        )

        stored = (
            db_session.query(User.name, User.username, User.avatar_url)
            .filter(User.id == user.id)
            .one()
        )
        assert stored.name == "RealName"
        assert stored.username == "realname"
        assert stored.avatar_url == "/a.png"

    def test_search_matches_username(self, db_session):
        user = UserFactory(db_session, name="Display", username="zsearch-handle")
        service = UserService()
        results = service.search("zsearch-handle")
        assert user.id in [u.id for u in results]

    def test_search_matches_name(self, db_session):
        user = UserFactory(db_session, name="ZsearchDisplayName", username="other")
        service = UserService()
        results = service.search("ZsearchDisplayName")
        assert user.id in [u.id for u in results]

    def test_search_matches_id(self, db_session):
        user = UserFactory(db_session)
        service = UserService()
        results = service.search(user.id)
        assert user.id in [u.id for u in results]

    def test_search_blank_returns_empty(self, db_session):
        service = UserService()
        assert service.search("") == []
        assert service.search("   ") == []

    def test_search_respects_limit(self, db_session):
        for _ in range(5):
            UserFactory(db_session, name="ZlimitUser", username=f"zlimit-{random.random()}")
        service = UserService()
        results = service.search("ZlimitUser", limit=3)
        assert len(results) <= 3

    def test_resolve_input_numeric_id(self, db_session):
        user_id = str(random.randint(10**17, 10**18 - 1))
        service = UserService()
        resolved = service.resolve_input(user_id)
        assert resolved is not None
        assert resolved.id == user_id

    def test_resolve_input_unique_username(self, db_session):
        user = UserFactory(db_session, name="Whoever", username="zresolve-unique")
        service = UserService()
        resolved = service.resolve_input("zresolve-unique")
        assert resolved is not None
        assert resolved.id == user.id

    def test_resolve_input_ambiguous_returns_none(self, db_session):
        UserFactory(db_session, name="ZambiguousName", username="zamb-1")
        UserFactory(db_session, name="ZambiguousName", username="zamb-2")
        service = UserService()
        assert service.resolve_input("ZambiguousName") is None

    def test_resolve_input_strips_at_and_whitespace(self, db_session):
        user = UserFactory(db_session, name="Atuser", username="zatuser-handle")
        service = UserService()
        resolved = service.resolve_input("  @zatuser-handle  ")
        assert resolved is not None
        assert resolved.id == user.id

    def test_resolve_input_empty_returns_none(self, db_session):
        service = UserService()
        assert service.resolve_input("") is None
        assert service.resolve_input("   @ ") is None

    def test_persist_profile_reactivate_clears_flag(self, db_session):
        """persist_profile(reactivate=True) clears the inactive flag and sets name."""
        user = UserFactory(db_session, name="Inconnu", not_player_as_of=datetime(2025, 1, 1))
        service = UserService()

        service.persist_profile(user.id, {"name": "Back", "avatar": "/a.png"}, reactivate=True)

        stored = (
            db_session.query(User.name, User.not_player_as_of).filter(User.id == user.id).one()
        )
        assert stored.name == "Back"
        assert stored.not_player_as_of is None

    def test_update_game_defaults_persists_whitelisted_fields(self, db_session):
        user = UserFactory(db_session)
        service = UserService()

        updated = service.update_game_defaults(
            user.id, {"description": "My canvas", "restriction": "18+", "xp": "beginners"}
        )

        assert updated.game_defaults == {"description": "My canvas", "xp": "beginners"}
        stored = db_session.get(User, user.id)
        assert stored.game_defaults == {"description": "My canvas", "xp": "beginners"}

    def test_update_game_defaults_replaces_previous_value(self, db_session):
        user = UserFactory(db_session)
        user.game_defaults = {"description": "Old", "complement": "Old complement"}
        db_session.flush()
        service = UserService()

        service.update_game_defaults(user.id, {"description": "New"})

        assert db_session.get(User, user.id).game_defaults == {"description": "New"}

    def test_update_game_defaults_not_found(self, db_session):
        service = UserService()
        with pytest.raises(NotFoundError):
            service.update_game_defaults("000000000000000000", {"description": "x"})

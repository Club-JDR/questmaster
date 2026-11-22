"""Guided-tour hints: each one is recorded once per user."""

import pytest

from core.exceptions import ValidationError
from core.services.user import UserService
from tests.constants import TEST_REGULAR_USER_ID


class TestMarkHintSeen:
    """UserService.mark_hint_seen / get_seen_hints."""

    def test_a_new_user_has_seen_nothing(self, db_session, regular_user):
        """Nothing is recorded until a hint is marked."""
        assert UserService().get_seen_hints(TEST_REGULAR_USER_ID) == []

    def test_marking_a_hint_records_it_once(self, db_session, regular_user):
        """Marking a hint twice keeps a single record."""
        service = UserService()
        assert service.mark_hint_seen(TEST_REGULAR_USER_ID, "first_game") == ["first_game"]
        assert service.mark_hint_seen(TEST_REGULAR_USER_ID, "first_game") == ["first_game"]
        assert service.get_seen_hints(TEST_REGULAR_USER_ID) == ["first_game"]

    def test_hints_are_kept_apart(self, db_session, regular_user):
        """Each hint is recorded on its own, in a sorted list."""
        service = UserService()
        service.mark_hint_seen(TEST_REGULAR_USER_ID, "first_visit")
        seen = service.mark_hint_seen(TEST_REGULAR_USER_ID, "first_game")
        assert seen == ["first_game", "first_visit"]

    def test_an_unknown_hint_is_refused(self, db_session, regular_user):
        """A hint outside ONBOARDING_HINTS is a validation error, nothing is stored."""
        with pytest.raises(ValidationError):
            UserService().mark_hint_seen(TEST_REGULAR_USER_ID, "not_a_hint")
        assert UserService().get_seen_hints(TEST_REGULAR_USER_ID) == []

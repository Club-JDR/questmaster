from core.repositories.special_event import SpecialEventRepository
from tests.factories import SpecialEventFactory


class TestSpecialEventRepository:
    def test_get_all_ordered(self, db_session):
        """Test that get_all returns events ordered by name."""
        repo = SpecialEventRepository()
        SpecialEventFactory(db_session, name="Zebra Event", emoji="🦓", active=True)
        SpecialEventFactory(db_session, name="Alpha Event", emoji="🅰️", active=False)

        events = repo.get_all()
        assert len(events) >= 2
        names = [e.name for e in events]
        assert names == sorted(names)

    def test_get_all_active_only(self, db_session):
        """Test that get_all with active_only=True filters correctly."""
        repo = SpecialEventRepository()
        SpecialEventFactory(db_session, name="Active Event", emoji="✅", active=True)
        SpecialEventFactory(db_session, name="Inactive Event", emoji="❌", active=False)

        active_events = repo.get_all(active_only=True)
        assert all(e.active for e in active_events)
        assert any(e.name == "Active Event" for e in active_events)
        assert not any(e.name == "Inactive Event" for e in active_events)

    def test_get_active(self, db_session):
        """Test get_active convenience method."""
        repo = SpecialEventRepository()
        SpecialEventFactory(db_session, name="Active Event", emoji="✅", active=True)
        SpecialEventFactory(db_session, name="Inactive Event", emoji="❌", active=False)

        active_events = repo.get_active()
        assert all(e.active for e in active_events)
        assert any(e.name == "Active Event" for e in active_events)

    def test_get_by_name(self, db_session):
        """Test get_by_name returns correct event."""
        repo = SpecialEventRepository()
        SpecialEventFactory(db_session, name="Test Event", emoji="🎉", active=True)

        found = repo.get_by_name("Test Event")
        assert found is not None
        assert found.name == "Test Event"
        assert found.emoji == "🎉"

    def test_get_by_name_not_found(self, db_session):
        """Test get_by_name returns None for nonexistent event."""
        repo = SpecialEventRepository()
        assert repo.get_by_name("nonexistent") is None

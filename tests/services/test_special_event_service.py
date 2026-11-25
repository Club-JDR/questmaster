import pytest

from core.exceptions import NotFoundError, ResourceInUseError, ValidationError
from core.models import SpecialEvent
from core.services.special_event import SpecialEventService
from tests.factories import GameFactory, SpecialEventFactory


class TestSpecialEventService:
    def test_get_all(self, db_session):
        """Test get_all returns all events ordered by name."""
        service = SpecialEventService()
        SpecialEventFactory(db_session, name="Zebra Event", emoji="🦓", active=True)
        SpecialEventFactory(db_session, name="Alpha Event", emoji="🅰️", active=False)

        events = service.get_all()
        assert len(events) >= 2
        names = [e.name for e in events]
        assert names == sorted(names)

    def test_get_all_active_only(self, db_session):
        """Test get_all with active_only=True filters correctly."""
        service = SpecialEventService()
        SpecialEventFactory(db_session, name="Active Test Event", emoji="✅", active=True)
        SpecialEventFactory(db_session, name="Inactive Test Event", emoji="❌", active=False)

        active_events = service.get_all(active_only=True)
        active_names = [e.name for e in active_events]
        assert "Active Test Event" in active_names
        assert "Inactive Test Event" not in active_names

    def test_get_active(self, db_session):
        """Test get_active convenience method."""
        service = SpecialEventService()
        SpecialEventFactory(db_session, name="Active Convenience Event", emoji="✅", active=True)
        SpecialEventFactory(
            db_session, name="Inactive Convenience Event", emoji="❌", active=False
        )

        active_events = service.get_active()
        assert all(e.active for e in active_events)
        active_names = [e.name for e in active_events]
        assert "Active Convenience Event" in active_names

    def test_get_by_id(self, db_session):
        """Test get_by_id returns correct event."""
        service = SpecialEventService()
        event = SpecialEventFactory(db_session, name="Test Get Event", emoji="🔍", active=True)

        found = service.get_by_id(event.id)
        assert found.id == event.id
        assert found.name == "Test Get Event"

    def test_get_by_id_not_found(self, db_session):
        """Test get_by_id raises NotFoundError for nonexistent ID."""
        service = SpecialEventService()
        with pytest.raises(NotFoundError):
            service.get_by_id(-999)

    def test_create(self, db_session):
        """Test create method."""
        service = SpecialEventService()
        event = service.create(name="NewTestEvent", emoji="🎉", color=0x00FF00, active=True)
        assert event.id is not None
        assert event.name == "NewTestEvent"
        assert event.emoji == "🎉"
        assert event.color == 0x00FF00
        assert event.active is True

    def test_create_duplicate_name(self, db_session):
        """Test create raises ValidationError for duplicate name."""
        service = SpecialEventService()
        service.create(name="Duplicate Event", emoji="1️⃣")
        with pytest.raises(ValidationError) as exc_info:
            service.create(name="Duplicate Event", emoji="2️⃣")
        assert exc_info.value.field == "name"

    def test_update(self, db_session):
        """Test update method."""
        service = SpecialEventService()
        event = service.create(name="ToUpdate", emoji="📝", color=0xFF0000)
        updated = service.update(
            event.id,
            {"name": "Updated", "emoji": "✏️", "color": 0x0000FF, "active": True},
        )
        assert updated.name == "Updated"
        assert updated.emoji == "✏️"
        assert updated.color == 0x0000FF
        assert updated.active is True

    def test_update_duplicate_name(self, db_session):
        """Test update raises ValidationError when changing name to existing name."""
        service = SpecialEventService()
        service.create(name="Event One", emoji="1️⃣")
        event2 = service.create(name="Event Two", emoji="2️⃣")

        with pytest.raises(ValidationError) as exc_info:
            service.update(event2.id, {"name": "Event One"})
        assert exc_info.value.field == "name"

    def test_update_same_name_allowed(self, db_session):
        """Test update allows keeping the same name."""
        service = SpecialEventService()
        event = service.create(name="Same Name Event", emoji="📛")
        # Update other fields but keep the same name
        updated = service.update(event.id, {"name": "Same Name Event", "active": True})
        assert updated.name == "Same Name Event"
        assert updated.active is True

    def test_delete(self, db_session):
        """Test delete method."""
        service = SpecialEventService()
        event = service.create(name="ToDeleteService", emoji="🗑️")
        event_id = event.id

        service.delete(event_id)
        assert db_session.get(SpecialEvent, event_id) is None

    @pytest.mark.parametrize("status", ["draft", "archived"])
    def test_delete_refuses_an_event_with_games(
        self, db_session, admin_user, default_system, status
    ):
        event = SpecialEventFactory(db_session, name="Event with a game")
        game = GameFactory(
            db_session,
            gm_id=admin_user.id,
            system_id=default_system.id,
            special_event_id=event.id,
            status=status,
        )

        with pytest.raises(ResourceInUseError):
            SpecialEventService().delete(event.id)
        assert game.special_event_id == event.id

    def test_update_and_delete_drop_the_cached_leaderboard(self, db_session):
        service = SpecialEventService()
        event = service.create(name="Cached event")
        assert service.get_leaderboard_data(event.id)["event"]["name"] == "Cached event"

        service.update(event.id, {"name": "Renamed event"})
        assert service.get_leaderboard_data(event.id)["event"]["name"] == "Renamed event"

        event_id = event.id
        service.delete(event_id)
        with pytest.raises(NotFoundError):
            service.get_leaderboard_data(event_id)

    def test_delete_not_found(self, db_session):
        """Test delete raises for nonexistent event."""
        service = SpecialEventService()
        with pytest.raises(NotFoundError):
            service.delete(-999)

    def test_get_leaderboard(self, db_session, admin_user, regular_user, default_system):
        """Test get_leaderboard returns the event plus player/GM leaderboards."""
        service = SpecialEventService()
        event = SpecialEventFactory(db_session, name="Leaderboard Event")
        game = GameFactory(
            db_session,
            gm_id=admin_user.id,
            system_id=default_system.id,
            special_event_id=event.id,
            status="archived",
            trophies_awarded=True,
        )
        game.players.append(regular_user)
        db_session.flush()

        result = service.get_leaderboard(event.id)
        assert result["event"].id == event.id
        assert result["player_leaderboard"] == [(regular_user, 1)]
        assert result["gm_leaderboard"] == [(admin_user, 1)]

    def test_get_leaderboard_data_serialises_and_caches(
        self, db_session, admin_user, regular_user, default_system, mock_discord_lookups
    ):
        """The serialised leaderboard is cached until clear_leaderboard_cache()."""
        service = SpecialEventService()
        event = SpecialEventFactory(db_session, name="Cached Leaderboard Event")
        game = GameFactory(
            db_session,
            gm_id=admin_user.id,
            system_id=default_system.id,
            special_event_id=event.id,
            status="archived",
            trophies_awarded=True,
        )
        game.players.append(regular_user)
        db_session.flush()
        # Ids restart at each run (setup-test-db): drop a stale cached leaderboard.
        service.clear_leaderboard_cache()

        data = service.get_leaderboard_data(event.id)
        assert data["event"]["id"] == event.id
        assert [(e["user"]["id"], e["count"]) for e in data["players"]] == [(regular_user.id, 1)]
        assert [(e["user"]["id"], e["count"]) for e in data["gms"]] == [(admin_user.id, 1)]

        game.players.remove(regular_user)
        db_session.flush()
        assert service.get_leaderboard_data(event.id)["players"] == data["players"]  # cached

        service.clear_leaderboard_cache()
        assert service.get_leaderboard_data(event.id)["players"] == []
        service.clear_leaderboard_cache()

    def test_get_leaderboard_not_found(self, db_session):
        """Test get_leaderboard raises NotFoundError for nonexistent event."""
        service = SpecialEventService()
        with pytest.raises(NotFoundError):
            service.get_leaderboard(-999)

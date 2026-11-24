import pytest

from core.repositories.channel import ChannelRepository
from tests.factories import ChannelFactory


class TestChannelRepository:
    @pytest.mark.parametrize("game_type", ["oneshot", "campaign"])
    def test_get_smallest_by_type(self, db_session, game_type):
        other = "campaign" if game_type == "oneshot" else "oneshot"
        smallest = ChannelFactory(db_session, type=game_type, size=-2)
        ChannelFactory(db_session, type=game_type, size=-1)
        ChannelFactory(db_session, type=other, size=-3)
        assert ChannelRepository().get_smallest_by_type(game_type).id == smallest.id

    def test_increment_size(self, db_session):
        repo = ChannelRepository()
        channel = repo.get_smallest_by_type("oneshot")
        original_size = channel.size
        repo.increment_size(channel)
        assert channel.size == original_size + 1
        # Restore
        channel.size = original_size
        db_session.flush()

    def test_decrement_size(self, db_session):
        repo = ChannelRepository()
        channel = repo.get_smallest_by_type("oneshot")
        original_size = channel.size
        channel.size = 5
        db_session.flush()
        repo.decrement_size(channel)
        assert channel.size == 4
        # Restore
        channel.size = original_size
        db_session.flush()

    def test_decrement_size_floors_at_zero(self, db_session):
        repo = ChannelRepository()
        channel = repo.get_smallest_by_type("oneshot")
        original_size = channel.size
        channel.size = 0
        db_session.flush()
        repo.decrement_size(channel)
        assert channel.size == 0
        # Restore
        channel.size = original_size
        db_session.flush()

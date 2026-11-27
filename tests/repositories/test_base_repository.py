from datetime import datetime, timezone
from uuid import uuid4

import pytest

from core.exceptions import NotFoundError
from core.models import System
from core.repositories.base import BaseRepository
from core.repositories.game import GameRepository
from core.repositories.system import SystemRepository
from tests.factories import GameFactory, SpecialEventFactory, SystemFactory


class ConcreteRepository(BaseRepository[System]):
    model_class = System


class TestBaseRepository:
    def test_get_by_id(self, db_session):
        repo = ConcreteRepository()
        system = System.query.first()
        found = repo.get_by_id(system.id)
        assert found is not None
        assert found.id == system.id

    def test_get_by_id_not_found(self, db_session):
        repo = ConcreteRepository()
        assert repo.get_by_id(-999) is None

    def test_get_by_id_or_404(self, db_session):
        repo = ConcreteRepository()
        system = System.query.first()
        found = repo.get_by_id_or_404(system.id)
        assert found.id == system.id

    def test_get_by_id_or_404_raises(self, db_session):
        repo = ConcreteRepository()
        with pytest.raises(NotFoundError):
            repo.get_by_id_or_404(-999)

    def test_get_all(self, db_session):
        repo = ConcreteRepository()
        results = repo.get_all()
        assert isinstance(results, list)
        assert len(results) >= 1

    def test_add_and_count(self, db_session):
        repo = ConcreteRepository()
        initial_count = repo.count()
        new_system = System(name="TestBaseRepoSystem", icon="test.png")
        result = repo.add(new_system)
        assert result is new_system
        assert result.id is not None
        assert repo.count() == initial_count + 1

    def test_delete(self, db_session):
        repo = ConcreteRepository()
        system = SystemFactory(db_session, name="ToDelete", icon="del.png")
        initial_count = repo.count()
        repo.delete(system)
        assert repo.count() == initial_count - 1

    def test_pages_do_not_share_rows_equal_on_the_sort_key(self, db_session):
        event = SpecialEventFactory(db_session, name="Pagination")
        date = datetime(2031, 5, 1, 18, tzinfo=timezone.utc)
        games = [
            GameFactory(db_session, status="open", date=date, special_event_id=event.id)
            for _ in range(7)
        ]
        expected = sorted(game.id for game in games)
        # A later physical position, which an unstable sort would show.
        games[0].name = "Moved"
        db_session.flush()

        found = []
        for page in (1, 2, 3, 4):
            result = GameRepository().search(
                {"status": ["open"], "special_event_ids": [event.id]}, page, 2
            )
            found += [game.id for game in result.items]
        assert found == expected

    @pytest.mark.parametrize("term", ["%", "_", "a%z", "a_z", "/", "\\"])
    def test_search_takes_wildcards_literally(self, db_session, term):
        mark = uuid4().hex
        plain = SystemFactory(db_session, name=f"{mark}abcz")
        literal = SystemFactory(db_session, name=f"{mark}x{term}x")

        found = {
            system.id for system in SystemRepository().paginate(search=f"{mark}x{term}").items
        }

        assert found == {literal.id}
        assert plain.id not in found
        everything = SystemRepository().paginate(search=f"{mark}{term}").items
        assert plain.id not in {system.id for system in everything}

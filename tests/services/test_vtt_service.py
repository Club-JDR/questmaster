from unittest.mock import patch

import pytest

from core.exceptions import NotFoundError, ResourceInUseError, ValidationError
from core.models import Vtt
from core.services.vtt import VttService
from tests.factories import GameFactory


class TestVttService:
    def test_get_all(self, db_session):
        service = VttService()
        vtts = service.get_all()
        assert len(vtts) >= 1
        names = [v.name for v in vtts]
        assert names == sorted(names)

    def test_get_by_id(self, db_session):
        service = VttService()
        vtt = Vtt.query.first()
        found = service.get_by_id(vtt.id)
        assert found.id == vtt.id
        assert found.name == vtt.name

    def test_get_by_id_not_found(self, db_session):
        service = VttService()
        with pytest.raises(NotFoundError):
            service.get_by_id(-999)

    def test_create(self, db_session):
        service = VttService()
        vtt = service.create(name="NewTestVtt", icon="new.png")
        assert vtt.id is not None
        assert vtt.name == "NewTestVtt"
        assert vtt.icon == "new.png"

    def test_create_duplicate_name(self, db_session):
        service = VttService()
        with pytest.raises(ValidationError) as exc_info:
            service.create(name="Foundry")
        assert exc_info.value.field == "name"

    def test_update(self, db_session):
        service = VttService()
        vtt = service.create(name="VttToUpdate", icon="old.png")
        updated = service.update(vtt.id, {"name": "VttUpdated", "icon": "new.png"})
        assert updated.name == "VttUpdated"
        assert updated.icon == "new.png"

    def test_update_rejects_taken_name(self, db_session):
        """Renaming onto another VTT's name is a validation error, not an IntegrityError."""
        service = VttService()
        vtt = service.create(name="VttRenamedOntoFoundry")
        with pytest.raises(ValidationError) as exc_info:
            service.update(vtt.id, {"name": "Foundry"})
        assert exc_info.value.field == "name"

    def test_delete(self, db_session):
        service = VttService()
        vtt = service.create(name="VttToDeleteService", icon="del.png")
        vtt_id = vtt.id
        service.delete(vtt_id)
        assert db_session.get(Vtt, vtt_id) is None

    @pytest.mark.parametrize("status", ["draft", "archived"])
    def test_delete_refuses_a_vtt_with_games(self, db_session, status):
        service = VttService()
        vtt = service.create(name="VttWithAGame")
        game = GameFactory(db_session, vtt_id=vtt.id, status=status)

        with pytest.raises(ResourceInUseError) as refused:
            service.delete(vtt.id)

        assert refused.value.code == "RESOURCE_IN_USE"
        db_session.refresh(game)
        assert game.vtt_id == vtt.id

    def test_clear_cache_uses_class_level_reference(self, db_session):
        """Busts the cache for every VttService instance, not just the caller's."""
        with patch("core.services.vtt.cache.delete_memoized") as mock_delete:
            VttService.clear_cache()
        mock_delete.assert_called_once_with(VttService.get_all)

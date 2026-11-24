from core.repositories.vtt import VttRepository


class TestVttRepository:
    def test_get_all_ordered(self, db_session):
        repo = VttRepository()
        vtts = repo.get_all_ordered()
        assert len(vtts) >= 1
        names = [v.name for v in vtts]
        assert names == sorted(names)

    def test_get_by_name(self, db_session):
        repo = VttRepository()
        vtt = repo.get_by_name("Foundry")
        assert vtt is not None
        assert vtt.name == "Foundry"

    def test_get_by_name_not_found(self, db_session):
        repo = VttRepository()
        assert repo.get_by_name("nonexistent") is None

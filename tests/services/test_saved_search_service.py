"""Tests for SavedSearchService: a member's saved searches of the games list."""

import pytest

from config.constants import SAVED_SEARCH_NAME_MAX, SAVED_SEARCHES_MAX
from core.exceptions import NotFoundError, ValidationError
from core.services.saved_search import SavedSearchService
from tests.factories import UserFactory


@pytest.fixture
def member(db_session):
    """A member without saved searches."""
    return UserFactory(db_session)


class TestSavedSearchService:
    def test_saves_in_order_and_lists(self, member):
        service = SavedSearchService()

        first = service.create(member.id, "  Mes tables ", "?open=on&mine=player,gm")
        second = service.create(member.id, "Brouillons", "draft=on&mine=gm")

        assert first["name"] == "Mes tables"
        assert first["query"] == "open=on&mine=player,gm"
        assert first["id"] != second["id"]
        assert service.list_for_user(member.id) == [first, second]

    def test_an_empty_query_is_the_whole_list(self, member):
        saved = SavedSearchService().create(member.id, "Tout", "")
        assert saved["query"] == ""

    @pytest.mark.parametrize("name", ["", "   ", "x" * (SAVED_SEARCH_NAME_MAX + 1)])
    def test_refuses_a_bad_name(self, member, name):
        with pytest.raises(ValidationError) as error:
            SavedSearchService().create(member.id, name, "open=on")
        assert error.value.field == "name"

    def test_refuses_a_too_long_query(self, member):
        with pytest.raises(ValidationError) as error:
            SavedSearchService().create(member.id, "Long", "x=" + "a" * 600)
        assert error.value.field == "query"

    def test_refuses_more_than_the_maximum(self, member):
        service = SavedSearchService()
        for index in range(SAVED_SEARCHES_MAX):
            service.create(member.id, f"Recherche {index}", f"page={index}")

        with pytest.raises(ValidationError) as error:
            service.create(member.id, "Une de trop", "open=on")
        assert error.value.code == "SAVED_SEARCHES_FULL"

    def test_deletes_one_of_ones_own(self, member, db_session):
        service = SavedSearchService()
        kept = service.create(member.id, "Gardée", "open=on")
        dropped = service.create(member.id, "Supprimée", "closed=on")
        other = UserFactory(db_session)

        with pytest.raises(NotFoundError):
            service.delete(other.id, dropped["id"])
        service.delete(member.id, dropped["id"])

        assert service.list_for_user(member.id) == [kept]
        with pytest.raises(NotFoundError):
            service.delete(member.id, dropped["id"])


class TestSavedSearchEdits:
    def test_renames_and_changes_the_filters(self, member):
        service = SavedSearchService()
        saved = service.create(member.id, "Mardis", "day=2")

        renamed = service.update(member.id, saved["id"], name="  Mes mardis ")
        assert renamed == {**saved, "name": "Mes mardis"}
        moved = service.update(member.id, saved["id"], query="?day=2&from=19:00")
        assert moved == {**saved, "name": "Mes mardis", "query": "day=2&from=19:00"}
        assert service.list_for_user(member.id) == [moved]

    def test_update_checks_like_create(self, member, db_session):
        service = SavedSearchService()
        saved = service.create(member.id, "Mardis", "day=2")

        with pytest.raises(ValidationError) as error:
            service.update(member.id, saved["id"], name=" ")
        assert error.value.field == "name"
        with pytest.raises(NotFoundError):
            service.update(UserFactory(db_session).id, saved["id"], name="Volée")

    def test_reorders_every_one(self, member):
        service = SavedSearchService()
        first, second, third = (service.create(member.id, f"R{i}", f"page={i}") for i in range(3))

        ordered = service.reorder(member.id, [third["id"], first["id"], second["id"]])

        assert ordered == [third, first, second]
        assert service.list_for_user(member.id) == ordered

    @pytest.mark.parametrize(
        "pick", [lambda ids: ids[:1], lambda ids: [*ids, ids[0]], lambda ids: [ids[0], "x"]]
    )
    def test_reorder_needs_exactly_theirs(self, member, pick):
        service = SavedSearchService()
        ids = [service.create(member.id, f"R{i}", f"page={i}")["id"] for i in range(2)]

        with pytest.raises(ValidationError) as error:
            service.reorder(member.id, pick(ids))
        assert error.value.field == "ids"

"""Tests for sub-pages: one level of parent pages prefixing the URL (/jeux/dnd/)."""

from uuid import uuid4

import pytest

from config.constants import CONTENT_STATUS_PUBLISHED
from core.exceptions import NotFoundError, ValidationError
from core.models import Redirect
from core.services.content import ContentService
from tests.factories import PageFactory

PUBLISHED = CONTENT_STATUS_PUBLISHED


@pytest.fixture
def service(db_session):
    ContentService.clear_cache()
    yield ContentService()
    ContentService.clear_cache()


def _slug(prefix="p"):
    return f"{prefix}-{uuid4().hex[:8]}"


def test_sub_page_path_includes_parent_slug(service, db_session):
    parent = PageFactory(db_session, slug=_slug("jeux"))

    child = service.create_page({"title": "D&D", "slug": "dnd", "parent_id": str(parent.id)}, None)

    assert child.parent_id == parent.id
    assert child.path == f"/{parent.slug}/dnd/"


def test_same_slug_allowed_under_different_parents(service, db_session):
    games = PageFactory(db_session)
    club = PageFactory(db_session)

    service.create_page(
        {"title": "Présentation", "slug": "presentation", "parent_id": games.id}, None
    )
    service.create_page(
        {"title": "Présentation", "slug": "presentation", "parent_id": club.id}, None
    )

    with pytest.raises(ValidationError) as excinfo:
        service.create_page(
            {"title": "Doublon", "slug": "presentation", "parent_id": club.id}, None
        )
    assert excinfo.value.code == "SLUG_TAKEN"


def test_reserved_slugs_only_apply_to_top_level_pages(service, db_session):
    parent = PageFactory(db_session)

    child = service.create_page({"title": "Média", "slug": "media", "parent_id": parent.id}, None)

    assert child.path.endswith("/media/")


def test_sub_page_cannot_be_a_parent(service, db_session):
    parent = PageFactory(db_session)
    child = PageFactory(db_session, parent_id=parent.id)

    with pytest.raises(ValidationError) as excinfo:
        service.create_page({"title": "Trop profond", "parent_id": child.id}, None)
    assert excinfo.value.code == "PARENT_NESTED"


def test_page_with_children_stays_top_level(service, db_session):
    parent = PageFactory(db_session)
    PageFactory(db_session, parent_id=parent.id)
    other = PageFactory(db_session)

    with pytest.raises(ValidationError) as excinfo:
        service.update_page(parent.id, {"title": parent.title, "parent_id": other.id}, None)
    assert excinfo.value.code == "HAS_CHILDREN"
    assert service.list_parent_choices(parent) == []


@pytest.mark.parametrize("parent_id", ["abc", "999999999"])
def test_unknown_parent_is_rejected(service, parent_id):
    with pytest.raises(ValidationError) as excinfo:
        service.create_page({"title": "T", "parent_id": parent_id}, None)
    assert excinfo.value.field == "parent_id"


def test_page_cannot_be_its_own_parent(service, db_session):
    page = PageFactory(db_session)

    with pytest.raises(ValidationError):
        service.update_page(page.id, {"title": page.title, "parent_id": page.id}, None)


def test_parent_choices_are_other_top_level_pages(service, db_session):
    parent = PageFactory(db_session)
    child = PageFactory(db_session, parent_id=parent.id)
    page = PageFactory(db_session)

    choices = service.list_parent_choices(page)

    assert parent in choices
    assert child not in choices
    assert page not in choices


def test_deleting_a_parent_is_refused(service, db_session):
    parent = PageFactory(db_session)
    PageFactory(db_session, parent_id=parent.id)

    with pytest.raises(ValidationError) as excinfo:
        service.delete_page(parent.id)
    assert excinfo.value.code == "HAS_CHILDREN"


def test_moving_a_published_page_under_a_parent_redirects(service, db_session):
    parent = PageFactory(db_session, slug=_slug("jeux"))
    page = PageFactory(db_session, status=PUBLISHED, slug=_slug("dnd"))
    old_path = page.path

    service.update_page(
        page.id,
        {"title": page.title, "slug": page.slug, "status": PUBLISHED, "parent_id": parent.id},
        None,
    )

    redirect = db_session.query(Redirect).filter_by(source_path=old_path).one()
    assert redirect.target_url == f"/{parent.slug}/{page.slug}/"


def test_renaming_a_parent_redirects_its_published_children(service, db_session):
    parent = PageFactory(db_session, slug=_slug("jeux"))
    published = PageFactory(db_session, status=PUBLISHED, parent_id=parent.id)
    draft = PageFactory(db_session, parent_id=parent.id)
    old_child_path = published.path
    old_draft_path = draft.path
    new_slug = _slug("ludotheque")

    service.update_page(parent.id, {"title": parent.title, "slug": new_slug}, None)

    redirect = db_session.query(Redirect).filter_by(source_path=old_child_path).one()
    assert redirect.target_url == f"/{new_slug}/{published.slug}/"
    assert db_session.query(Redirect).filter_by(source_path=old_draft_path).first() is None
    db_session.refresh(published)
    assert published.path == f"/{new_slug}/{published.slug}/"


def test_get_published_page_by_path(service, db_session):
    parent = PageFactory(db_session, status=PUBLISHED, slug=_slug("jeux"))
    child = PageFactory(db_session, status=PUBLISHED, parent_id=parent.id, slug=_slug("dnd"))

    assert service.get_published_page(child.slug, parent.slug).id == child.id
    with pytest.raises(NotFoundError):
        service.get_published_page(child.slug)  # not a top-level page
    with pytest.raises(NotFoundError):
        service.get_published_page(child.slug, "autre-rubrique")


def test_menu_nests_sub_pages_and_sitemap_uses_full_paths(service, db_session):
    parent = PageFactory(db_session, status=PUBLISHED, show_in_menu=True, position=-300)
    shown = PageFactory(
        db_session, status=PUBLISHED, show_in_menu=True, parent_id=parent.id, position=2
    )
    first = PageFactory(
        db_session, status=PUBLISHED, show_in_menu=True, parent_id=parent.id, position=1
    )
    PageFactory(db_session, status=PUBLISHED, show_in_menu=False, parent_id=parent.id, position=3)
    PageFactory(db_session, show_in_menu=True, parent_id=parent.id)  # draft

    entry = next(item for item in service.get_menu() if item["path"] == parent.path)
    paths = [entry["path"] for entry in service.get_sitemap_entries()]

    assert [child["path"] for child in entry["children"]] == [first.path, shown.path]
    assert shown.path not in [item["path"] for item in service.get_menu()]
    assert shown.path in paths
    assert [p.id for p in service.list_published_subpages(parent)][:2] == [first.id, shown.id]

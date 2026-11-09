"""Tests for the public site content models (Media, Page, Post, Redirect)."""

from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from config.constants import CONTENT_STATUS_DRAFT, CONTENT_STATUS_PUBLISHED
from core.models import Media, Page, Post, Redirect
from tests.constants import TEST_ADMIN_USER_ID
from tests.factories import MediaFactory, PageFactory, PostFactory, RedirectFactory

# ── Pure model behaviour (no database) ──────────────────────────────────────


def test_page_from_dict_round_trip():
    page = Page.from_dict(
        {
            "slug": "le-club",
            "title": "Le club",
            "body_md": "# Bienvenue",
            "status": CONTENT_STATUS_PUBLISHED,
            "show_in_menu": True,
            "seo_title": "Le Club JDR",
            "meta_description": "Présentation du club.",
            "focus_keyphrase": "club jdr",
        }
    )
    data = page.to_dict()
    assert data["slug"] == "le-club"
    assert data["status"] == CONTENT_STATUS_PUBLISHED
    assert data["show_in_menu"] is True
    assert data["seo_title"] == "Le Club JDR"
    assert data["focus_keyphrase"] == "club jdr"
    assert "og_image_media_id" in data


def test_post_from_dict_defaults_to_draft():
    post = Post.from_dict({"slug": "rentree", "title": "Rentrée"})
    assert post.status == CONTENT_STATUS_DRAFT
    assert post.noindex is False
    assert post.body_md == ""


def test_redirect_and_media_repr():
    assert "301" in repr(Redirect.from_dict({"source_path": "/a/", "target_url": "/b/"}))
    media = Media.from_dict({"path": "2026/11/x.webp", "kind": "image"})
    assert "2026/11/x.webp" in repr(media)


def test_update_from_dict_ignores_protected_and_relationship_fields():
    post = Post(id=1, slug="a", title="A")
    post.update_from_dict({"id": 99, "title": "B", "author": object()})
    assert post.id == 1
    assert post.title == "B"


# ── Database behaviour ──────────────────────────────────────────────────────


def test_page_server_defaults(db_session):
    page = PageFactory(db_session)
    db_session.refresh(page)
    assert page.status == CONTENT_STATUS_DRAFT
    assert page.position == 0
    assert page.show_in_menu is False
    assert page.noindex is False
    assert page.created_at is not None
    assert page.updated_at is not None


def test_post_relationships(db_session):
    cover = MediaFactory(db_session, uploaded_by_id=TEST_ADMIN_USER_ID)
    og_image = MediaFactory(db_session)
    post = PostFactory(
        db_session,
        status=CONTENT_STATUS_PUBLISHED,
        published_at=datetime.now(timezone.utc),
        cover_media_id=cover.id,
        og_image_media_id=og_image.id,
        author_id=TEST_ADMIN_USER_ID,
    )
    db_session.refresh(post)
    assert post.cover.id == cover.id
    assert post.og_image.id == og_image.id
    assert post.author.id == TEST_ADMIN_USER_ID
    assert cover.uploaded_by.id == TEST_ADMIN_USER_ID

    nested = post.to_dict(include_relationships=True)
    assert nested["cover"]["id"] == cover.id
    assert nested["og_image"]["id"] == og_image.id


def test_page_og_image_relationship(db_session):
    image = MediaFactory(db_session)
    page = PageFactory(db_session, og_image_media_id=image.id)
    db_session.refresh(page)
    assert page.og_image.id == image.id


@pytest.mark.parametrize("factory", [PageFactory, PostFactory])
def test_slug_is_unique(db_session, factory):
    item = factory(db_session)
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            factory(db_session, slug=item.slug)


@pytest.mark.parametrize("factory", [PageFactory, PostFactory])
def test_status_check_constraint(db_session, factory):
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            factory(db_session, status="archived")


def test_media_kind_check_constraint(db_session):
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            MediaFactory(db_session, kind="video")


def test_media_gets_uuid_and_unique_path(db_session):
    media = MediaFactory(db_session)
    assert media.uuid is not None
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            MediaFactory(db_session, path=media.path)


def test_deleting_media_nulls_post_references(db_session):
    cover = MediaFactory(db_session)
    post = PostFactory(db_session, cover_media_id=cover.id, og_image_media_id=cover.id)
    # Bulk delete at SQL level: exercises the database ON DELETE SET NULL,
    # not the ORM's relationship cascade.
    db_session.execute(Media.__table__.delete().where(Media.__table__.c.id == cover.id))
    db_session.expire_all()
    post = db_session.get(Post, post.id)
    assert post.cover_media_id is None
    assert post.og_image_media_id is None


def test_redirect_defaults_and_constraints(db_session):
    redirect = RedirectFactory(db_session)
    db_session.refresh(redirect)
    assert redirect.status_code == 301
    assert redirect.hits == 0

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            RedirectFactory(db_session, source_path=redirect.source_path)
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            RedirectFactory(db_session, status_code=307)

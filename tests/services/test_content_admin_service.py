"""Tests for ContentService write side (admin): pages, posts, redirections, cache."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

import pytest
from sqlalchemy import inspect as sa_inspect

from config.constants import (
    CONTENT_STATUS_DRAFT,
    CONTENT_STATUS_PUBLISHED,
    MEDIA_KIND_DOCUMENT,
)
from core.exceptions import NotFoundError, UnauthorizedError, ValidationError
from core.extensions import cache
from core.models import Redirect
from core.services.content import (
    ContentService,
    SeoDraft,
    SeoDuplicates,
    page_path,
    post_path,
)
from tests.constants import TEST_ADMIN_USER_ID
from tests.factories import MediaFactory, PageFactory, PostFactory, RedirectFactory


@pytest.fixture
def service(db_session):
    ContentService.clear_cache()
    yield ContentService()
    ContentService.clear_cache()


def _slug(prefix="test"):
    return f"{prefix}-{uuid4().hex[:10]}"


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------


def test_create_page_builds_slug_from_title(service):
    page = service.create_page(
        {"title": f"Règlement intérieur {uuid4().hex[:6]}", "body_md": "Texte"},
        TEST_ADMIN_USER_ID,
    )

    assert page.slug.startswith("reglement-interieur-")
    assert page.status == CONTENT_STATUS_DRAFT
    assert page.updated_by_id == TEST_ADMIN_USER_ID


def test_create_page_cleans_seo_fields(service, db_session):
    image = MediaFactory(db_session)

    page = service.create_page(
        {
            "title": "FAQ",
            "slug": _slug("faq"),
            "seo_title": "  ",
            "meta_description": " Questions fréquentes ",
            "noindex": True,
            "seo_score": "142",
            "og_image_media_id": str(image.id),
            "position": "3",
            "show_in_menu": True,
        },
        None,
    )

    assert page.seo_title is None
    assert page.meta_description == "Questions fréquentes"
    assert page.noindex is True
    assert page.seo_score == 100
    assert page.og_image_media_id == image.id
    assert page.position == 3
    assert page.show_in_menu is True


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({"title": ""}, "title"),
        ({"title": "Ok", "status": "archived"}, "status"),
        ({"title": "Ok", "position": "abc"}, "position"),
        ({"title": "Ok", "seo_score": "high"}, "seo_score"),
        ({"title": "Ok", "og_image_media_id": "999999999"}, "og_image_media_id"),
        ({"title": "!!!"}, "slug"),
    ],
)
def test_create_page_rejects_invalid_fields(service, data, field):
    with pytest.raises(ValidationError) as excinfo:
        service.create_page(data, None)
    assert excinfo.value.field == field


def test_create_page_rejects_document_as_sharing_image(service, db_session):
    document = MediaFactory(db_session, kind=MEDIA_KIND_DOCUMENT, mime="application/pdf")

    with pytest.raises(ValidationError) as excinfo:
        service.create_page({"title": "Ok", "og_image_media_id": document.id}, None)
    assert excinfo.value.field == "og_image_media_id"


def test_create_page_rejects_reserved_and_taken_slugs(service, db_session):
    existing = PageFactory(db_session)

    with pytest.raises(ValidationError) as reserved:
        service.create_page({"title": "Actus", "slug": "actualites"}, None)
    with pytest.raises(ValidationError) as taken:
        service.create_page({"title": "Doublon", "slug": existing.slug}, None)

    assert reserved.value.code == "SLUG_RESERVED"
    assert taken.value.code == "SLUG_TAKEN"


def test_update_published_page_slug_creates_redirect(service, db_session):
    page = PageFactory(db_session, status=CONTENT_STATUS_PUBLISHED)
    old_path = page_path(page.slug)
    new_slug = _slug("nouveau")

    service.update_page(
        page.id, {"title": page.title, "slug": new_slug, "status": "published"}, None
    )

    redirect = db_session.query(Redirect).filter_by(source_path=old_path).one()
    assert redirect.target_url == page_path(new_slug)
    assert redirect.status_code == 301


def test_update_draft_page_slug_creates_no_redirect(service, db_session):
    page = PageFactory(db_session)
    old_path = page_path(page.slug)

    service.update_page(page.id, {"title": page.title, "slug": _slug()}, None)

    assert db_session.query(Redirect).filter_by(source_path=old_path).first() is None


def test_renaming_twice_repoints_previous_redirects(service, db_session):
    page = PageFactory(db_session, status=CONTENT_STATUS_PUBLISHED)
    first_path = page_path(page.slug)
    second = _slug("deux")
    third = _slug("trois")

    service.update_page(page.id, {"title": "T", "slug": second, "status": "published"}, None)
    service.update_page(page.id, {"title": "T", "slug": third, "status": "published"}, None)

    first = db_session.query(Redirect).filter_by(source_path=first_path).one()
    assert first.target_url == page_path(third)


def test_renaming_back_drops_shadowing_redirect(service, db_session):
    page = PageFactory(db_session, status=CONTENT_STATUS_PUBLISHED)
    original = page.slug
    other = _slug("autre")

    service.update_page(page.id, {"title": "T", "slug": other, "status": "published"}, None)
    service.update_page(page.id, {"title": "T", "slug": original, "status": "published"}, None)

    assert db_session.query(Redirect).filter_by(source_path=page_path(original)).first() is None
    back = db_session.query(Redirect).filter_by(source_path=page_path(other)).one()
    assert back.target_url == page_path(original)


def test_get_published_page_hides_drafts(service, db_session):
    draft = PageFactory(db_session)
    published = PageFactory(db_session, status=CONTENT_STATUS_PUBLISHED)

    assert service.get_published_page(published.slug).id == published.id
    with pytest.raises(NotFoundError):
        service.get_published_page(draft.slug)


def test_delete_page(service, db_session):
    page = PageFactory(db_session)

    service.delete_page(page.id)

    with pytest.raises(NotFoundError):
        service.get_page(page.id)


# ---------------------------------------------------------------------------
# Posts
# ---------------------------------------------------------------------------


def test_create_published_post_without_date_is_dated_now(service):
    before = datetime.now(timezone.utc)

    post = service.create_post(
        {"title": "Assemblée générale", "slug": _slug("ag"), "status": "published"},
        TEST_ADMIN_USER_ID,
    )

    assert post.published_at >= before
    assert post.author_id == TEST_ADMIN_USER_ID


def test_create_draft_post_keeps_no_date(service):
    post = service.create_post({"title": "Brouillon", "slug": _slug()}, None)

    assert post.published_at is None


def test_create_post_rejects_bad_date_and_taken_slug(service, db_session):
    existing = PostFactory(db_session)

    with pytest.raises(ValidationError) as bad_date:
        service.create_post({"title": "T", "published_at": "demain"}, None)
    with pytest.raises(ValidationError) as taken:
        service.create_post({"title": "T", "slug": existing.slug}, None)

    assert bad_date.value.field == "published_at"
    assert taken.value.code == "SLUG_TAKEN"


def test_update_published_post_slug_creates_redirect(service, db_session):
    post = PostFactory(
        db_session,
        status=CONTENT_STATUS_PUBLISHED,
        published_at=datetime.now(timezone.utc) - timedelta(days=1),
    )
    old_path = post_path(post.slug)
    new_slug = _slug("article")

    service.update_post(
        post.id,
        {
            "title": post.title,
            "slug": new_slug,
            "status": "published",
            "published_at": post.published_at,
        },
        None,
    )

    redirect = db_session.query(Redirect).filter_by(source_path=old_path).one()
    assert redirect.target_url == post_path(new_slug)


# ---------------------------------------------------------------------------
# Public read helpers (cached)
# ---------------------------------------------------------------------------


def test_menu_lists_published_pages_in_position_order(service, db_session):
    second = PageFactory(
        db_session, status=CONTENT_STATUS_PUBLISHED, show_in_menu=True, position=-50
    )
    first = PageFactory(
        db_session,
        status=CONTENT_STATUS_PUBLISHED,
        show_in_menu=True,
        position=-100,
        menu_label="FAQ",
    )
    hidden = PageFactory(db_session, status=CONTENT_STATUS_PUBLISHED, show_in_menu=False)
    draft = PageFactory(db_session, show_in_menu=True, position=-200)

    menu = service.get_menu()
    paths = [item["path"] for item in menu]

    assert paths.index(first.path) < paths.index(second.path)
    assert {"path": first.path, "label": "FAQ", "children": []} in menu
    assert hidden.path not in paths
    assert draft.path not in paths


def test_menu_is_cached_until_a_write(service, db_session):
    page = PageFactory(db_session, status=CONTENT_STATUS_PUBLISHED, show_in_menu=True)
    assert page.path in [item["path"] for item in service.get_menu()]

    page.show_in_menu = False
    db_session.flush()
    assert page.path in [item["path"] for item in service.get_menu()]  # stale cache

    service.update_page(
        page.id, {"title": page.title, "slug": page.slug, "status": "published"}, None
    )
    assert page.path not in [item["path"] for item in service.get_menu()]
    assert cache.get("content:menu") is not None


def test_sitemap_skips_noindex_drafts_and_scheduled(service, db_session):
    page = PageFactory(db_session, status=CONTENT_STATUS_PUBLISHED)
    hidden = PageFactory(db_session, status=CONTENT_STATUS_PUBLISHED, noindex=True)
    post = PostFactory(
        db_session,
        status=CONTENT_STATUS_PUBLISHED,
        published_at=datetime.now(timezone.utc) - timedelta(hours=1),
    )
    scheduled = PostFactory(
        db_session,
        status=CONTENT_STATUS_PUBLISHED,
        published_at=datetime.now(timezone.utc) + timedelta(days=1),
    )

    paths = [entry["path"] for entry in service.get_sitemap_entries()]

    assert page_path(page.slug) in paths
    assert post_path(post.slug) in paths
    assert page_path(hidden.slug) not in paths
    assert post_path(scheduled.slug) not in paths


def test_find_redirect_matches_with_or_without_trailing_slash(service, db_session):
    source = f"/2023/05/{_slug('ancien')}/"
    RedirectFactory(db_session, source_path=source, target_url="/actualites/", status_code=302)

    assert service.find_redirect(source) == ("/actualites/", 302)
    assert service.find_redirect(source.rstrip("/")) == ("/actualites/", 302)
    assert service.find_redirect("/nothing-here/") is None


def test_get_preview_returns_drafts(service, db_session):
    page = PageFactory(db_session)
    post = PostFactory(db_session)

    assert service.get_preview("page", page.id).id == page.id
    assert service.get_preview("post", post.id).id == post.id
    with pytest.raises(NotFoundError):
        service.get_preview("media", page.id)


# ---------------------------------------------------------------------------
# Redirections
# ---------------------------------------------------------------------------


def test_create_redirect_strips_old_site_domain(service):
    slug = _slug("vieux")

    redirect = service.create_redirect(f"https://club-jdr.fr/{slug}/", "/actualites/")

    assert redirect.source_path == f"/{slug}/"
    assert redirect.status_code == 301


@pytest.mark.parametrize(
    ("source", "target", "code", "field"),
    [
        ("old", "/new/", 301, "source_path"),
        ("//evil.example/", "/new/", 301, "source_path"),
        ("/old/", "javascript:alert(1)", 301, "target_url"),
        ("/old/", "//evil.example/", 301, "target_url"),
        ("/same/", "/same/", 301, "target_url"),
        ("/old/", "/new/", 307, "status_code"),
    ],
)
def test_create_redirect_rejects_invalid_input(service, source, target, code, field):
    with pytest.raises(ValidationError) as excinfo:
        service.create_redirect(source, target, code)
    assert excinfo.value.field == field


@pytest.mark.parametrize(
    "target",
    [
        "/{s}",
        "/{s}/",
        "/{s}/?page=2",
        "/{s}#haut",
        "https://club-jdr.fr/{s}/",
        "https://CLUB-JDR.fr/{s}",
    ],
)
@pytest.mark.parametrize("source", ["/{s}", "/{s}/"])
def test_create_redirect_rejects_a_direct_loop(service, source, target):
    slug = _slug("boucle")
    with (
        patch("core.services.content.Settings.SITE_BASE_URL", "https://club-jdr.fr"),
        pytest.raises(ValidationError) as excinfo,
    ):
        service.create_redirect(source.format(s=slug), target.format(s=slug))
    assert excinfo.value.code == "REDIRECT_LOOP"


def test_create_redirect_rejects_a_loop_through_others(service, db_session):
    a, b, c = (f"/{_slug(name)}" for name in "abc")
    RedirectFactory(db_session, source_path=a, target_url=f"{b}/")
    RedirectFactory(db_session, source_path=b, target_url=f"{c}/")

    with pytest.raises(ValidationError) as excinfo:
        service.create_redirect(f"{c}/", f"{a}/")
    assert excinfo.value.code == "REDIRECT_LOOP"


def test_create_redirect_allows_a_chain_and_ignores_loops_of_others(service, db_session):
    a, b, c = (f"/{_slug(name)}/" for name in "abc")
    RedirectFactory(db_session, source_path=a, target_url=b)
    RedirectFactory(db_session, source_path=b, target_url=a)  # stored before the check

    assert service.create_redirect(c, a).target_url == a


def test_create_redirect_survives_a_malformed_stored_target(service, db_session):
    RedirectFactory(db_session, target_url="http://[x")
    path = f"/{_slug('ok')}/"
    assert service.create_redirect(path, "/actualites/").source_path == path


def test_create_redirect_allows_the_same_path_elsewhere(service):
    path = f"/{_slug('dehors')}/"
    assert service.create_redirect(path, f"https://example.org{path}").source_path == path


def test_create_redirect_rejects_duplicate_source(service, db_session):
    existing = RedirectFactory(db_session)

    with pytest.raises(ValidationError) as excinfo:
        service.create_redirect(existing.source_path, "/ailleurs/")
    assert excinfo.value.code == "TAKEN"


def test_delete_redirect(service, db_session):
    redirect = RedirectFactory(db_session)

    service.delete_redirect(redirect.id)

    with pytest.raises(NotFoundError):
        service.delete_redirect(redirect.id)


# ---------------------------------------------------------------------------
# Publish right (site.edit without site.publish)
# ---------------------------------------------------------------------------


def test_editor_without_publish_right_creates_drafts_only(service):
    page = service.create_page(
        {"title": "Brouillon", "slug": _slug(), "status": CONTENT_STATUS_PUBLISHED},
        TEST_ADMIN_USER_ID,
        can_publish=False,
    )
    post = service.create_post(
        {"title": "Brouillon", "slug": _slug(), "status": CONTENT_STATUS_PUBLISHED},
        TEST_ADMIN_USER_ID,
        can_publish=False,
    )

    assert page.status == CONTENT_STATUS_DRAFT
    assert post.status == CONTENT_STATUS_DRAFT


def test_editor_without_publish_right_keeps_a_draft_a_draft(service, db_session):
    page = PageFactory(db_session)
    post = PostFactory(db_session)

    page = service.update_page(
        page.id,
        {"title": "Nouveau titre", "slug": page.slug, "status": CONTENT_STATUS_PUBLISHED},
        TEST_ADMIN_USER_ID,
        can_publish=False,
    )
    post = service.update_post(
        post.id,
        {"title": "Nouveau titre", "slug": post.slug, "status": CONTENT_STATUS_PUBLISHED},
        TEST_ADMIN_USER_ID,
        can_publish=False,
    )

    assert (page.title, page.status) == ("Nouveau titre", CONTENT_STATUS_DRAFT)
    assert (post.title, post.status) == ("Nouveau titre", CONTENT_STATUS_DRAFT)


def test_editor_without_publish_right_cannot_change_content_online(service, db_session):
    page = PageFactory(db_session, status=CONTENT_STATUS_PUBLISHED)
    post = PostFactory(db_session, status=CONTENT_STATUS_PUBLISHED)

    for update, content in ((service.update_page, page), (service.update_post, post)):
        with pytest.raises(UnauthorizedError) as exc:
            update(
                content.id,
                {"title": "Nouveau titre", "slug": content.slug, "status": CONTENT_STATUS_DRAFT},
                TEST_ADMIN_USER_ID,
                can_publish=False,
            )
        assert exc.value.code == "PUBLISH_REQUIRED"
        assert content.status == CONTENT_STATUS_PUBLISHED


# ---------------------------------------------------------------------------
# SEO checks
# ---------------------------------------------------------------------------


def test_seo_duplicates_compare_without_case_accents_or_punctuation(service, db_session):
    marker = uuid4().hex[:8]
    post = PostFactory(db_session, focus_keyphrase=f"Jeu de rôle {marker}")
    page = PageFactory(db_session, title=f"Le Club ! {marker}", seo_title=None)

    found = service.find_seo_duplicates(
        SeoDraft(
            kind="post",
            title="Autre",
            seo_title=f"le club {marker}",
            focus_keyphrase=f"jeu-de-role {marker.upper()}",
        )
    )

    assert found.focus_keyphrase == [post]
    assert found.seo_title == [page]
    assert found.slug == []


def test_seo_duplicates_find_the_address_as_saving_would_build_it(service, db_session):
    parent = PageFactory(db_session)
    sibling = PageFactory(db_session, parent_id=parent.id, slug=_slug("regles"))
    PageFactory(db_session, slug=sibling.slug)  # top level: another address

    found = service.find_seo_duplicates(
        SeoDraft(kind="page", title=sibling.slug.replace("-", " "), parent_id=parent.id)
    )

    assert found.slug == [sibling]


def test_seo_duplicates_leave_out_the_edited_content(service, db_session):
    post = PostFactory(db_session, focus_keyphrase=f"unique {uuid4().hex[:8]}")

    found = service.find_seo_duplicates(
        SeoDraft(
            kind="post",
            content_id=post.id,
            title=post.title,
            slug=post.slug,
            focus_keyphrase=post.focus_keyphrase,
        )
    )

    assert found == SeoDuplicates()


def test_seo_duplicates_leave_the_bodies_unloaded(service, db_session):
    """Asked while typing: the Markdown bodies are never read for the comparison."""
    marker = uuid4().hex[:8]
    parent = PageFactory(db_session)
    page = PageFactory(db_session, parent_id=parent.id, seo_title=f"Corps {marker}")
    post = PostFactory(db_session, seo_title=f"Corps {marker}")
    db_session.commit()
    db_session.expire_all()

    found = service.find_seo_duplicates(SeoDraft(kind="post", title=f"Corps {marker}"))

    assert found.seo_title == [page, post]
    assert {"body_md"} <= sa_inspect(page).unloaded
    assert {"body_md"} <= sa_inspect(post).unloaded
    assert page.path == f"/{parent.slug}/{page.slug}/"


def test_seo_duplicates_need_a_known_kind(service):
    with pytest.raises(ValidationError):
        service.find_seo_duplicates(SeoDraft(kind="menu", title="x"))


def test_saving_a_score_dates_it(service):
    page = service.create_page({"title": f"Daté {uuid4().hex[:6]}", "seo_score": 70}, None)
    unscored = service.create_page({"title": f"Sans score {uuid4().hex[:6]}"}, None)

    assert page.seo_checked_at is not None
    assert unscored.seo_checked_at is None

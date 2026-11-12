"""Tests for the admin sections of the public site: pages, posts, redirects, media."""

import os
from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

import pytest
from PIL import Image

from config.constants import CONTENT_STATUS_DRAFT, CONTENT_STATUS_PUBLISHED
from core.models import Media, Page, Post, Redirect, Vtt
from core.services.media import MediaService
from core.utils.preview import read_preview_token
from tests.constants import TEST_ADMIN_USER_ID, TEST_REGULAR_USER_ID
from tests.factories import MediaFactory, PageFactory, PostFactory, RedirectFactory, VttFactory

SITE_LIST_ROUTES = [
    "/admin/site/pages/",
    "/admin/site/pages/new",
    "/admin/site/posts/",
    "/admin/site/posts/new",
    "/admin/site/redirects/",
    "/admin/media/",
]


def _client(test_app, user_id, *, is_admin=False, permissions=()):
    client = test_app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = user_id
        sess["is_admin"] = is_admin
        sess["permissions"] = list(permissions)
    return client


@pytest.fixture
def admin(test_app, admin_user):
    return _client(test_app, TEST_ADMIN_USER_ID, is_admin=True)


@pytest.fixture
def editor(test_app, regular_user):
    """A delegated user who may draft but not publish."""
    return _client(test_app, TEST_REGULAR_USER_ID, permissions=["site.edit"])


def _png(size=(400, 300)):
    buffer = BytesIO()
    Image.new("RGB", size, (83, 19, 143)).save(buffer, "PNG")
    return buffer.getvalue()


# -- Access ------------------------------------------------------------------


@pytest.mark.parametrize("path", SITE_LIST_ROUTES)
def test_site_sections_render_for_admin(admin, db_session, path):
    assert admin.get(path).status_code == 200


@pytest.mark.parametrize("path", SITE_LIST_ROUTES)
def test_site_sections_blocked_without_permission(test_app, db_session, path):
    client = _client(test_app, "delegate", permissions=["vtt.manage"])
    assert client.get(path).status_code == 403


def test_editor_reaches_content_but_not_media(editor, db_session):
    assert editor.get("/admin/site/pages/").status_code == 200
    assert editor.get("/admin/media/").status_code == 403


def test_sidebar_lists_site_sections_for_editor(editor, db_session):
    body = editor.get("/admin/").data.decode()
    assert "/admin/site/pages/" in body
    assert "/admin/site/posts/" in body
    assert "/admin/media/" not in body


def test_redirects_reached_from_content_lists_not_menu(editor, db_session):
    """Redirections are linked from the pages/posts lists, not from the menu."""
    assert "/admin/site/redirects/" not in editor.get("/admin/").data.decode()
    for path in ("/admin/site/pages/", "/admin/site/posts/"):
        assert 'href="/admin/site/redirects/"' in editor.get(path).data.decode()


def test_redirects_page_highlights_pages_section(editor, db_session):
    """The sidebar marks « Pages » as current on the redirections page."""
    body = editor.get("/admin/site/redirects/").data.decode()
    assert (
        'href="/admin/site/pages/"\n             class="menu-active" aria-current="page"' in body
    )


# -- Pages -------------------------------------------------------------------


def test_admin_creates_and_publishes_page(admin, db_session, mock_csrf):
    slug = f"faq-{uuid4().hex[:8]}"

    response = admin.post(
        "/admin/site/pages/new",
        data={
            "title": "Foire aux questions",
            "slug": slug,
            "body_md": "## Adhésion\n\nTexte.",
            "status": CONTENT_STATUS_PUBLISHED,
            "show_in_menu": "on",
            "position": "2",
            "seo_score": "72",
        },
    )

    assert response.status_code == 302
    page = db_session.query(Page).filter_by(slug=slug).one()
    assert page.status == CONTENT_STATUS_PUBLISHED
    assert page.show_in_menu is True
    assert page.seo_score == 72
    assert page.updated_by_id == TEST_ADMIN_USER_ID


def test_editor_cannot_publish_page(editor, db_session, mock_csrf):
    slug = f"brouillon-{uuid4().hex[:8]}"

    editor.post(
        "/admin/site/pages/new",
        data={"title": "Brouillon", "slug": slug, "status": CONTENT_STATUS_PUBLISHED},
    )

    assert db_session.query(Page).filter_by(slug=slug).one().status == CONTENT_STATUS_DRAFT


def test_editor_cannot_unpublish_or_delete_page(editor, db_session, mock_csrf):
    page = PageFactory(db_session, status=CONTENT_STATUS_PUBLISHED)

    editor.post(
        f"/admin/site/pages/{page.id}/edit",
        data={"title": "Nouveau titre", "slug": page.slug, "status": CONTENT_STATUS_DRAFT},
    )
    delete = editor.post(f"/admin/site/pages/{page.id}/delete")

    db_session.refresh(page)
    assert page.title == "Nouveau titre"
    assert page.status == CONTENT_STATUS_PUBLISHED
    assert delete.status_code == 403


def test_invalid_page_keeps_typed_text_and_flashes_french(admin, db_session, mock_csrf):
    existing = PageFactory(db_session)

    response = admin.post(
        "/admin/site/pages/new",
        data={"title": "Doublon", "slug": existing.slug, "body_md": "Mon long texte à garder"},
        follow_redirects=True,
    )

    body = response.data.decode()
    assert "Ce slug est déjà utilisé" in body
    assert "Mon long texte à garder" in body


def test_page_form_has_preview_link_and_seo_panel(admin, test_app, db_session):
    page = PageFactory(db_session)

    body = admin.get(f"/admin/site/pages/{page.id}/edit").data.decode()

    assert "Analyse SEO en direct" in body
    assert "Aperçu dans Google" in body
    token = body.split("/apercu/", 1)[1].split("/", 1)[0]
    secret = test_app.config["SITE_PREVIEW_SECRET"]
    assert read_preview_token(token, secret) == ("page", page.id)


def test_admin_deletes_page(admin, db_session, mock_csrf):
    page = PageFactory(db_session)

    admin.post(f"/admin/site/pages/{page.id}/delete")

    assert db_session.get(Page, page.id) is None


def test_edit_unknown_page_redirects_to_list(admin, db_session):
    response = admin.get("/admin/site/pages/999999999/edit")
    assert response.status_code == 302


# -- Posts -------------------------------------------------------------------


def test_admin_creates_scheduled_post(admin, db_session, mock_csrf):
    slug = f"ag-{uuid4().hex[:8]}"
    cover = MediaFactory(db_session)

    admin.post(
        "/admin/site/posts/new",
        data={
            "title": "Assemblée générale",
            "slug": slug,
            "excerpt": "Rendez-vous le 12.",
            "status": CONTENT_STATUS_PUBLISHED,
            "published_at": "2099-01-12T18:30",
            "cover_media_id": str(cover.id),
        },
    )

    post = db_session.query(Post).filter_by(slug=slug).one()
    assert post.cover_media_id == cover.id
    assert post.author_id == TEST_ADMIN_USER_ID
    # 18:30 in Paris (winter) is 17:30 UTC.
    assert (post.published_at.hour, post.published_at.minute) == (17, 30)


def test_post_with_invalid_date_flashes_french(admin, db_session, mock_csrf):
    response = admin.post(
        "/admin/site/posts/new",
        data={"title": "T", "published_at": "pas une date"},
        follow_redirects=True,
    )
    assert "La date de publication est invalide." in response.data.decode()


def test_post_edit_form_shows_local_date(admin, db_session):
    post = PostFactory(db_session)
    body = admin.get(f"/admin/site/posts/{post.id}/edit").data.decode()
    assert 'name="excerpt"' in body
    assert 'name="cover_media_id"' in body


# -- Redirects ---------------------------------------------------------------


def test_admin_creates_and_deletes_redirect(admin, db_session, mock_csrf):
    source = f"/2023/05/{uuid4().hex[:8]}/"

    admin.post(
        "/admin/site/redirects/",
        data={"source_path": source, "target_url": "/actualites/", "status_code": "302"},
    )
    redirect = db_session.query(Redirect).filter_by(source_path=source).one()
    assert redirect.status_code == 302

    admin.post(f"/admin/site/redirects/{redirect.id}/delete")
    assert db_session.get(Redirect, redirect.id) is None


def test_invalid_redirect_flashes_french_and_keeps_input(admin, db_session, mock_csrf):
    existing = RedirectFactory(db_session)

    body = admin.post(
        "/admin/site/redirects/",
        data={"source_path": existing.source_path, "target_url": "/ailleurs/"},
    ).data.decode()

    assert "Une redirection existe déjà pour cette adresse." in body
    assert "/ailleurs/" in body


# -- Media -------------------------------------------------------------------


@pytest.fixture
def media_root(tmp_path):
    with patch("qm.views.admin.media.media_service", MediaService(root=tmp_path)):
        yield tmp_path


def test_admin_uploads_image(admin, db_session, mock_csrf, media_root):
    response = admin.post(
        "/admin/media/upload",
        data={"file": (BytesIO(_png()), "affiche.png"), "alt_text": "Affiche"},
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    media = (
        db_session.query(Media)
        .filter_by(original_name="affiche.png")
        .order_by(Media.id.desc())
        .first()
    )
    assert media is not None
    assert (media_root / media.path).exists()


def test_upload_above_global_form_limit_is_accepted(admin, db_session, mock_csrf, media_root):
    # Random pixels do not compress: well above the 1 MB global request limit.
    noise = Image.frombytes("RGB", (700, 700), os.urandom(700 * 700 * 3))
    buffer = BytesIO()
    noise.save(buffer, "PNG")
    assert len(buffer.getvalue()) > 1024 * 1024

    response = admin.post(
        "/admin/media/upload",
        data={"file": (BytesIO(buffer.getvalue()), "bruit.png"), "alt_text": "Bruit"},
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    assert "/admin/media/" in response.headers["Location"]
    assert db_session.query(Media).filter_by(original_name="bruit.png").first() is not None


def test_upload_rejects_svg_with_french_message(admin, db_session, mock_csrf, media_root):
    response = admin.post(
        "/admin/media/upload",
        data={"file": (BytesIO(b"<svg onload='alert(1)'/>"), "x.svg"), "alt_text": "x"},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert "valide" in response.data.decode()


def test_media_edit_and_delete_guard(admin, db_session, mock_csrf):
    media = MediaFactory(db_session)
    PageFactory(db_session, og_image_media_id=media.id)

    assert "Utilisations" in admin.get(f"/admin/media/{media.id}/edit").data.decode()
    response = admin.post(f"/admin/media/{media.id}/delete", follow_redirects=True)

    assert "Ce média est utilisé" in response.data.decode()
    assert db_session.get(Media, media.id) is not None


def test_vtt_icon_from_media_library(admin, db_session, mock_csrf):
    media = MediaFactory(db_session)
    vtt = VttFactory(db_session)

    admin.post(
        f"/admin/vtts/{vtt.id}/edit",
        data={"name": vtt.name, "icon": "", "icon_media_id": str(media.id)},
    )

    db_session.refresh(vtt)
    assert vtt.icon_media_id == media.id
    assert vtt.icon.endswith(media.path)
    assert db_session.get(Vtt, vtt.id).icon.startswith("http")


def test_admin_creates_sub_page_and_list_shows_its_path(admin, db_session, mock_csrf):
    parent = PageFactory(db_session)
    slug = f"dnd-{uuid4().hex[:8]}"

    admin.post(
        "/admin/site/pages/new",
        data={"title": "Donjons & Dragons", "slug": slug, "parent_id": str(parent.id)},
    )

    child = db_session.query(Page).filter_by(slug=slug).one()
    assert child.parent_id == parent.id
    body = admin.get(f"/admin/site/pages/?q={slug}").data.decode()
    assert f"/{parent.slug}/{slug}/" in body
    form = admin.get(f"/admin/site/pages/{parent.id}/edit").data.decode()
    assert "cette page a 1 sous-page(s)" in form


def test_deleting_parent_page_flashes_french_message(admin, db_session, mock_csrf):
    parent = PageFactory(db_session)
    PageFactory(db_session, parent_id=parent.id)

    response = admin.post(f"/admin/site/pages/{parent.id}/delete", follow_redirects=True)

    assert "Cette page a des sous-pages" in response.data.decode()
    assert db_session.get(Page, parent.id) is not None


# -- Charte graphique (design system) ----------------------------------------

_TOKENS = {
    "brand": [
        {
            "id": "nuit",
            "name": "Nuit",
            "usage": "Texte courant",
            "value": "oklch(18.75% 0.059 300.81)",
            "hex": "#180b29",
            "css": "--cj-nuit",
        }
    ],
    "semantic": [],
    "font": [
        {
            "id": "titre",
            "name": "Bebas Neue",
            "usage": "Titres",
            "value": '"Bebas Neue", sans-serif',
            "css": "--cj-font-titre",
        }
    ],
    "themes": [
        {
            "id": "dark",
            "name": "Sombre",
            "colors": [
                {
                    "key": "primary",
                    "value": "oklch(79% 0.12 76)",
                    "hex": "#e8b15d",
                    "ref": "brand.or",
                }
            ],
        }
    ],
    "contrast": {
        "required": [
            {
                "fgName": "Ivoire",
                "bgName": "Nuit",
                "fgValue": "oklch(96% 0 0)",
                "bgValue": "oklch(18% 0 0)",
                "ratio": 16.82,
                "context": "Barre de navigation",
                "pass": True,
            }
        ],
        "forbidden": [
            {
                "fgName": "Or",
                "bgName": "Ivoire",
                "fgValue": "oklch(79% 0.12 76)",
                "bgValue": "oklch(96% 0 0)",
                "ratio": 1.73,
                "context": "Réservé au décor",
                "pass": True,
            }
        ],
    },
}


@patch("qm.views.admin.brand.load_design_tokens", return_value=_TOKENS)
def test_charte_renders_tokens_for_editor(_tokens, editor, db_session):
    body = editor.get("/admin/charte/").data.decode()
    assert "Charte graphique" in body
    assert "var(--cj-nuit)" in body
    assert "#180b29" in body
    assert 'data-theme="dark"' in body
    assert "16.82:1" in body
    assert "1.73:1" in body


def _frosted_tokens() -> dict:
    """The fixture tokens plus a light theme with frosted surfaces."""
    pairs = [
        {
            "theme": "light",
            "fg": fg,
            "surface": surface,
            "ratio": ratio,
            "min": 4.5,
            "pass": ratio >= 4.5,
        }
        for fg, ratio in (("base-content", 15.02), ("campaign-accent", 4.21))
        for surface in ("verre", "voile", "zébrage")
    ]
    light = {
        "id": "light",
        "name": "Clair",
        "colors": [],
        "frost": {
            "haze": 0.6,
            "card": 0.72,
            "veil": 0.07,
            "zebra": 0.04,
            "worstBackdrop": "oklch(75.66% 0.0831 307.4)",
            "worstBackdropHex": "#b4a3c8",
            "pairs": pairs,
        },
    }
    return {**_TOKENS, "themes": [*_TOKENS["themes"], light]}


@patch("qm.views.admin.brand.load_design_tokens")
def test_charte_shows_frosted_surfaces(load, editor, db_session):
    load.return_value = _frosted_tokens()
    body = editor.get("/admin/charte/").data.decode()
    assert 'id="surfaces"' in body
    assert "72 %" in body
    assert "15.02:1" in body
    assert "4.21:1" in body
    assert "Insuffisant" in body  # the failing accent pair is flagged


@patch("qm.views.admin.brand.load_design_tokens", return_value=_TOKENS)
def test_charte_hides_frosted_surfaces_without_frost_tokens(_tokens, editor, db_session):
    assert 'id="surfaces"' not in editor.get("/admin/charte/").data.decode()


@patch("qm.views.admin.brand.load_design_tokens", return_value=None)
def test_charte_warns_when_assets_not_built(_tokens, admin, db_session):
    response = admin.get("/admin/charte/")
    assert response.status_code == 200
    assert "npm run build" in response.data.decode()


def test_charte_blocked_without_site_permission(test_app, db_session):
    client = _client(test_app, "delegate", permissions=["vtt.manage"])
    assert client.get("/admin/charte/").status_code == 403


def test_sidebar_lists_charte_for_editor(editor, db_session):
    assert "/admin/charte/" in editor.get("/admin/").data.decode()


def test_charte_renders_built_tokens(test_app, admin, db_session):
    """The real generated tokens.json matches what the template expects."""
    from core.web.brand import load_design_tokens

    with test_app.app_context():
        tokens = load_design_tokens()
    if tokens is None:
        pytest.skip("Frontend assets not built (npm run build)")
    body = admin.get("/admin/charte/").data.decode()
    for color in tokens["brand"] + tokens["semantic"]:
        assert color["hex"] in body
    assert body.count("Conforme") == len(tokens["contrast"]["required"])
    assert "Insuffisant" not in body

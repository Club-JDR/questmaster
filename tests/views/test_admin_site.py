"""Tests for the admin sections of the public site still on Jinja: media, charte."""

import os
from io import BytesIO
from unittest.mock import patch

import pytest
from PIL import Image

from core.models import Media
from core.services.media import MediaService
from tests.constants import TEST_ADMIN_USER_ID, TEST_REGULAR_USER_ID
from tests.factories import MediaFactory, PageFactory

SITE_LIST_ROUTES = ["/admin/media/"]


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


def test_editor_does_not_reach_media(editor, db_session):
    assert editor.get("/admin/media/").status_code == 403


def test_sidebar_lists_site_sections_for_editor(editor, db_session):
    body = editor.get("/admin/charte/").data.decode()
    assert "/admin/site/pages/" in body
    assert "/admin/site/posts/" in body
    assert "/admin/media/" not in body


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

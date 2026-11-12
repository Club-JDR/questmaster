"""Tests for the public site's CMS routes: pages, preview, SEO files, redirects, media."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from core.exceptions import NotFoundError
from core.utils.media import media_url
from core.utils.preview import make_preview_token
from vitrine import create_app


@pytest.fixture(scope="module")
def site_app():
    app = create_app()
    app.config.update(TESTING=True)
    return app


@pytest.fixture
def site_client(site_app):
    return site_app.test_client()


@pytest.fixture(autouse=True)
def discord_url():
    """No Discord widget call from page tests."""
    with patch(
        "vitrine.views.showcase_service.get_discord_url",
        return_value="https://discord.com/invite/club-jdr",
    ):
        yield


@pytest.fixture
def content():
    with patch("vitrine.views.content_service") as service:
        service.get_menu.return_value = [
            {"path": "/faq/", "label": "FAQ", "children": []},
            {
                "path": "/jeux/",
                "label": "Jeux",
                "children": [{"path": "/jeux/dnd/", "label": "D&D 5e"}],
            },
        ]
        service.list_published_subpages.return_value = []
        service.find_redirect.return_value = None
        yield service


def _media(**overrides):
    data = {
        "path": "2026/11/abc.webp",
        "kind": "image",
        "width": 1500,
        "height": 800,
        "alt_text": "Une table de jeu",
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def _page(**overrides):
    data = {
        "id": 7,
        "slug": "faq",
        "title": "Foire aux questions",
        "body_md": "## Adhérer\n\n![Une table](https://club-jdr.fr/media/x.webp)\n\n| a | b |\n|---|---|\n| 1 | 2 |",
        "seo_title": None,
        "meta_description": "Toutes les réponses.",
        "noindex": False,
        "og_image": None,
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def _post(**overrides):
    data = {
        "id": 3,
        "slug": "ag",
        "title": "Assemblée générale",
        "excerpt": "Rendez-vous le 12.",
        "body_md": "Texte.",
        "published_at": None,
        "updated_at": datetime(2026, 11, 1, tzinfo=timezone.utc),
        "author": SimpleNamespace(name="Maxime"),
        "cover": _media(),
        "og_image": None,
        "seo_title": None,
        "meta_description": None,
        "noindex": False,
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def test_page_renders_content_markdown_and_menu(content, site_client):
    content.get_published_page.return_value = _page()

    response = site_client.get("/faq/")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "<title>Foire aux questions · Club JDR</title>" in html
    assert 'content="Toutes les réponses."' in html
    assert '<img src="https://club-jdr.fr/media/x.webp" alt="Une table" loading="lazy">' in html
    assert "<table>" in html
    assert 'href="/faq/" aria-current="page">FAQ</a>' in html
    assert '"@type": "Organization"' in html


def test_sub_page_has_parent_in_url_breadcrumb_and_menu(content, site_client):
    parent = SimpleNamespace(title="Jeux", path="/jeux/")
    content.get_published_page.return_value = _page(
        slug="dnd", title="Donjons & Dragons", parent=parent, path="/jeux/dnd/"
    )

    response = site_client.get("/jeux/dnd/")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    content.get_published_page.assert_called_once_with("dnd", "jeux")
    assert '<li><a class="link" href="/jeux/">Jeux</a></li>' in html
    assert '<summary class="club-current">Jeux</summary>' in html
    assert 'href="/jeux/dnd/" aria-current="page">D&amp;D 5e</a>' in html
    assert "présentation" not in html  # the sub-menu lists the sub-pages only


def test_parent_page_lists_its_sub_pages(content, site_client):
    content.get_published_page.return_value = _page(slug="jeux", title="Jeux", path="/jeux/")
    content.list_published_subpages.return_value = [
        SimpleNamespace(
            title="Donjons & Dragons", path="/jeux/dnd/", meta_description="Le classique."
        )
    ]

    html = site_client.get("/jeux/").get_data(as_text=True)

    content.get_published_page.assert_called_once_with("jeux", None)
    assert "Dans cette rubrique" in html
    assert 'href="/jeux/dnd/"' in html
    assert "Le classique." in html


def _subpage(**overrides):
    data = {
        "title": "Donjons & Dragons",
        "path": "/jeux/dnd/",
        "meta_description": None,
        "body_md": "",
        "og_image": None,
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def test_empty_parent_page_shows_sub_page_cards_instead_of_body(content, site_client):
    content.get_published_page.return_value = _page(
        slug="jeux", title="Jeux", path="/jeux/", body_md="  \n"
    )
    content.list_published_subpages.return_value = [_subpage(meta_description="Le classique.")]

    html = site_client.get("/jeux/").get_data(as_text=True)

    assert 'class="article prose"' not in html
    assert "Dans cette rubrique" not in html
    assert 'aria-label="Pages de la rubrique Jeux"' in html
    assert '<a class="card rubrique" href="/jeux/dnd/">' in html
    assert "Le classique." in html


def test_sub_page_card_falls_back_to_text_excerpt_and_shows_image(content, site_client):
    image = _media()
    content.get_published_page.return_value = _page(
        slug="jeux", title="Jeux", path="/jeux/", body_md=""
    )
    content.list_published_subpages.return_value = [
        _subpage(body_md="## Intro\n\nLe **jeu** de rôle " + "très " * 60, og_image=image)
    ]

    html = site_client.get("/jeux/").get_data(as_text=True)

    assert f'src="{media_url(image, 640)}"' in html
    assert "<span>Intro Le jeu de rôle très" in html
    assert "<strong>" not in html.split('class="card-body rubrique-corps"')[1]
    assert "..." in html


def test_empty_parent_page_without_sub_pages_says_so(content, site_client):
    content.get_published_page.return_value = _page(
        slug="jeux", title="Jeux", path="/jeux/", body_md=""
    )

    html = site_client.get("/jeux/").get_data(as_text=True)

    assert "Cette rubrique sera bientôt complétée." in html


def test_page_sharing_image_uses_media(content, site_client):
    image = _media()
    content.get_published_page.return_value = _page(og_image=image)

    html = site_client.get("/faq/").get_data(as_text=True)

    assert f'<meta property="og:image" content="{media_url(image, 1280)}">' in html


def test_unknown_page_follows_redirect(content, site_client):
    content.get_published_page.side_effect = NotFoundError("nope")
    content.find_redirect.return_value = ("/actualites/ag/", 301)

    response = site_client.get("/2023/05/ancien-article/")

    assert response.status_code == 301
    assert response.headers["Location"].endswith("/actualites/ag/")
    content.find_redirect.assert_called_with("/2023/05/ancien-article/")


def test_preview_renders_draft_post_with_banner(content, site_app, site_client):
    content.get_preview.return_value = _post()
    content.list_related_posts.return_value = []
    token = make_preview_token("post", 3, site_app.config["SITE_PREVIEW_SECRET"])

    response = site_client.get(f"/apercu/{token}/")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert response.headers["X-Robots-Tag"] == "noindex, nofollow"
    assert response.headers["Cache-Control"] == "no-store"
    assert "Aperçu : ce contenu" in html
    assert '<meta name="robots" content="noindex">' in html
    assert "Non publiée" in html
    assert 'srcset="' in html
    content.get_preview.assert_called_once_with("post", 3)


def test_preview_rejects_forged_token(content, site_client):
    response = site_client.get("/apercu/forged-token/")

    assert response.status_code == 404
    content.get_preview.assert_not_called()


def test_post_has_article_json_ld(content, site_client):
    content.get_published_post.return_value = _post(
        published_at=datetime(2026, 10, 2, 8, tzinfo=timezone.utc)
    )
    content.list_related_posts.return_value = []

    html = site_client.get("/actualites/ag/").get_data(as_text=True)

    assert '"@type": "Article"' in html
    assert '"datePublished": "2026-10-02T08:00:00+00:00"' in html


def test_sitemap_lists_entries(content, site_app, site_client):
    content.get_sitemap_entries.return_value = [{"path": "/faq/", "lastmod": "2026-11-09"}]

    response = site_client.get("/sitemap.xml")
    xml = response.get_data(as_text=True)
    site_url = site_app.config["SITE_BASE_URL"]

    assert response.mimetype == "application/xml"
    assert f"<loc>{site_url}/faq/</loc><lastmod>2026-11-09</lastmod>" in xml
    assert f"<loc>{site_url}/actualites/</loc>" in xml


def test_robots_points_to_sitemap(content, site_app, site_client):
    body = site_client.get("/robots.txt").get_data(as_text=True)

    assert "Disallow: /apercu/" in body
    assert f"Sitemap: {site_app.config['SITE_BASE_URL']}/sitemap.xml" in body


def test_menu_failure_does_not_break_pages(site_client):
    from sqlalchemy.exc import OperationalError

    with patch("vitrine.views.content_service") as service:
        service.get_menu.side_effect = OperationalError("SELECT", {}, Exception("down"))
        service.list_published_posts.return_value = []
        response = site_client.get("/actualites/")

    assert response.status_code == 200


# -- Media files -------------------------------------------------------------


@pytest.fixture
def media_dir(site_app, tmp_path):
    original = site_app.config["MEDIA_ROOT"]
    site_app.config["MEDIA_ROOT"] = str(tmp_path)
    (tmp_path / "2026" / "11").mkdir(parents=True)
    (tmp_path / "2026" / "11" / "a.webp").write_bytes(b"RIFF....WEBP")
    (tmp_path / "2026" / "11" / "b.pdf").write_bytes(b"%PDF-1.7")
    (tmp_path / "2026" / "11" / "c.html").write_bytes(b"<script>")
    yield tmp_path
    site_app.config["MEDIA_ROOT"] = original


def test_media_image_is_served_with_long_cache(content, site_client, media_dir):
    response = site_client.get("/media/2026/11/a.webp")

    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "immutable" in response.headers["Cache-Control"]


def test_media_pdf_is_downloaded(content, site_client, media_dir):
    response = site_client.get("/media/2026/11/b.pdf")

    assert response.status_code == 200
    assert response.headers["Content-Disposition"].startswith("attachment")


@pytest.mark.parametrize("path", ["2026/11/c.html", "../secret.webp", "2026/11/missing.webp"])
def test_media_refuses_other_files(content, site_client, media_dir, path):
    assert site_client.get(f"/media/{path}").status_code == 404

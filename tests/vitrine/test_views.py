"""Tests for the public site (vitrine) pages, with services mocked."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from core.exceptions import NotFoundError
from vitrine import create_app

DISCORD_URL = "https://discord.com/invite/club-jdr"
FIGURES = {"players": 120, "gms": 15, "open_games": 4, "games_total": 57, "systems": 18}


@pytest.fixture(scope="module")
def site_app():
    """Public site app (no database access: services are mocked per test)."""
    app = create_app()
    app.config.update(TESTING=True)
    return app


@pytest.fixture
def site_client(site_app):
    return site_app.test_client()


@pytest.fixture(autouse=True)
def default_content():
    """Content service without database: empty menu, no page, no redirect.

    Tests needing specific content patch ``vitrine.views.content_service``
    again (decorator patches apply on top of this one).
    """
    with (
        patch("vitrine.views.content_service") as content,
        patch("vitrine.views.showcase_service.get_discord_url", return_value=DISCORD_URL),
    ):
        content.get_menu.return_value = []
        content.find_redirect.return_value = None
        content.get_published_page.side_effect = NotFoundError("nope")
        yield content


def _game(**overrides):
    data = {
        "name": "Les Ombres de Port-Sable",
        "slug": "les-ombres-de-port-sable",
        "type": "oneshot",
        "date": datetime(2026, 11, 14, 19, 30, tzinfo=timezone.utc),
        "system": SimpleNamespace(name="D&D 5e"),
        "gm": SimpleNamespace(name="Azarel"),
        "players": [object(), object()],
        "party_size": 5,
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def _post(**overrides):
    data = {
        "id": 1,
        "slug": "rentree-2026",
        "title": "Rentrée 2026 : les adhésions sont ouvertes",
        "excerpt": "Tarifs et nouveautés de la saison.",
        "body_md": "## Ce que comprend l'adhésion\n\nUne voix à l'AG.",
        "published_at": datetime(2026, 9, 2, 8, 0, tzinfo=timezone.utc),
        "author": SimpleNamespace(name="Maxime"),
        "seo_title": None,
        "meta_description": None,
        "noindex": False,
    }
    data.update(overrides)
    return SimpleNamespace(**data)


@patch("vitrine.views.content_service")
@patch("vitrine.views.showcase_service")
def test_home_renders_games_posts_and_figures(showcase, content, site_app, site_client):
    showcase.get_discord_url.return_value = DISCORD_URL
    showcase.get_key_figures.return_value = FIGURES
    showcase.list_upcoming_games.return_value = [
        _game(),
        _game(
            name="La Couronne de Cendres",
            slug="couronne",
            type="campaign",
            players=[1] * 4,
            party_size=4,
        ),
    ]
    content.list_recent_posts.return_value = [_post()]

    response = site_client.get("/")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Des histoires à vivre" in html
    assert "<dt>joueur·euses</dt><dd>120</dd>" in html
    assert "<dt>meneur·euses de jeu</dt><dd>15</dd>" in html
    assert "<dt>parties organisées</dt><dd>57</dd>" in html
    assert "Les Ombres de Port-Sable" in html
    assert "3 places sur 5" in html
    assert "Sam. 20 h 30" in html  # 19:30 UTC shown in Europe/Paris
    assert "Complet" in html
    assert "Campagne" in html
    assert f"{site_app.config['QUESTMASTER_BASE_URL']}/annonces/couronne/" in html
    assert "/actualites/rentree-2026/" in html
    assert "2 septembre 2026" in html
    # Footer: legal pages and contact address on every page.
    assert '<nav aria-label="Informations légales">' in html
    for path in ("/mentions-legales/", "/confidentialite/", "/accessibilite/"):
        assert f'href="{path}"' in html
    assert 'href="mailto:contact@club-jdr.fr"' in html


@patch("vitrine.views.content_service")
@patch("vitrine.views.showcase_service")
def test_home_empty_states(showcase, content, site_client):
    showcase.get_discord_url.return_value = DISCORD_URL
    showcase.get_key_figures.return_value = FIGURES
    showcase.list_upcoming_games.return_value = []
    content.list_recent_posts.return_value = []

    html = site_client.get("/").get_data(as_text=True)

    assert "Aucune partie ouverte" in html
    assert "Les premières actualités" in html
    assert 'href="https://www.mascaride.com/">Melchior Ascaride</a>' in html


@patch("vitrine.views.content_service")
@patch("vitrine.views.showcase_service")
def test_home_hides_role_figures_when_discord_unavailable(showcase, content, site_client):
    showcase.get_discord_url.return_value = DISCORD_URL
    showcase.get_key_figures.return_value = {**FIGURES, "players": None, "gms": None}
    showcase.list_upcoming_games.return_value = []
    content.list_recent_posts.return_value = []

    html = site_client.get("/").get_data(as_text=True)

    assert "<dt>joueur·euses</dt>" not in html
    assert "<dt>meneur·euses de jeu</dt>" not in html
    assert "<dt>parties organisées</dt><dd>57</dd>" in html


@patch("vitrine.views.content_service")
def test_post_page_renders_markdown_and_seo(content, site_client):
    content.get_published_post.return_value = _post(
        seo_title="Adhésions 2026", meta_description="Comment adhérer au club."
    )
    content.list_related_posts.return_value = [_post(id=2, slug="halloween", title="Halloween")]

    html = site_client.get("/actualites/rentree-2026/").get_data(as_text=True)

    assert "<title>Adhésions 2026 · Club JDR</title>" in html
    assert 'content="Comment adhérer au club."' in html
    assert "<h2>Ce que comprend l" in html  # markdown rendered to HTML
    assert "Par Maxime" in html
    assert "/actualites/halloween/" in html
    assert 'name="robots"' not in html


@patch("vitrine.views.content_service")
def test_noindex_post_sets_robots_meta(content, site_client):
    content.get_published_post.return_value = _post(noindex=True)
    content.list_related_posts.return_value = []

    html = site_client.get("/actualites/rentree-2026/").get_data(as_text=True)

    assert '<meta name="robots" content="noindex">' in html


@patch("vitrine.views.content_service")
def test_unknown_post_returns_french_404(content, site_client):
    content.get_published_post.side_effect = NotFoundError("nope")
    content.find_redirect.return_value = None

    response = site_client.get("/actualites/inconnu/")

    assert response.status_code == 404
    assert "Page introuvable" in response.get_data(as_text=True)


def test_unknown_url_returns_404(site_client):
    response = site_client.get("/does-not-exist")

    assert response.status_code == 404
    assert "Page introuvable" in response.get_data(as_text=True)


@patch("vitrine.views.content_service")
def test_posts_list(content, site_client):
    content.list_published_posts.return_value = [_post()]

    html = site_client.get("/actualites/").get_data(as_text=True)

    assert "Rentrée 2026" in html
    assert 'aria-current="page"' in html


def test_healthz(site_client):
    response = site_client.get("/healthz")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_pages_use_shared_club_header_on_nuit_theme(site_client):
    """The site renders the shared club header over its hero, on the Nuit theme."""
    html = site_client.get("/page-absente/").get_data(as_text=True)

    assert '<html lang="fr" data-theme="nuit">' in html
    assert 'class="club-header navbar club-header-overlay club-header-nav-end"' in html
    assert '<a class="club-brand" href="/">' in html
    assert "<span>Club JDR</span>" in html
    # Desktop menu and hamburger menu both list the links.
    assert html.count('<li><a href="/#club">Le club</a></li>') == 2
    assert 'class="menu-discord"' in html


def test_discord_links_hidden_without_server_link(site_client):
    """No Discord server configured: no dead Discord link anywhere."""
    with patch("vitrine.views.showcase_service.get_discord_url", return_value=None):
        html = site_client.get("/page-absente/").get_data(as_text=True)

    assert "Rejoindre le Discord" not in html
    assert ">Discord</a>" not in html
    assert '"sameAs": ["' in html


def test_discord_links_use_the_server_link(site_client):
    html = site_client.get("/page-absente/").get_data(as_text=True)

    assert f'<li class="menu-discord"><a href="{DISCORD_URL}">' in html


def test_site_requests_never_fetch_discord_profiles(site_app):
    """Users shown on the site (game masters) keep their stored name."""
    from core.models import user as user_module

    with site_app.test_request_context("/"):
        site_app.preprocess_request()
        assert user_module._profile_lookups_enabled.get() is False
        site_app.do_teardown_request()
    assert user_module._profile_lookups_enabled.get() is True

"""Tests for the shared layout rendered by base.j2 (navbar, footer, script loading)."""

import re


def test_footer_links_back_to_public_site(client, test_app):
    """The footer links to the club's public site, announced as another site."""
    response = client.get("/aide/commandes-discord/")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert f'href="{test_app.config["SITE_BASE_URL"]}/"' in body
    assert "(site du club, autre site)" in body


def test_navbar_brand_shows_club_logo_and_name(client):
    """The brand block shows the club logo plus the QuestMaster name as its text."""
    body = client.get("/aide/commandes-discord/").get_data(as_text=True)

    assert 'src="/static/dist/brand/logo-256.webp" alt=""' in body
    # Small-caps wordmark: Q and M full size, the rest in smaller capitals.
    assert (
        '<span>Q<span class="wordmark-petit">uest</span>M<span class="wordmark-petit">aster</span></span>'
        in body
    )


def test_navbar_marks_current_page(client):
    """Only the link to the current page carries aria-current."""
    body = client.get("/aide/commandes-discord/").get_data(as_text=True)

    # Desktop and mobile menus both link to the page.
    assert body.count('href="/aide/commandes-discord/" aria-current="page"') == 2
    assert 'href="/calendrier/" aria-current="page"' not in body


def test_vite_bundles_load_as_modules(client):
    """Every Vite bundle is loaded with type="module".

    Vite emits ES modules with minified top-level names; loaded as classic
    scripts they share the global scope and overwrite each other (this broke
    the theme toggle: intro-manager replaced main.js's theme-change helpers).
    """
    body = client.get("/aide/commandes-discord/").get_data(as_text=True)

    bundles = re.findall(r"<script[^>]*src=\"/static/dist/[^\"]+\"[^>]*>", body)
    assert bundles, "expected Vite bundles on the page"
    assert all('type="module"' in tag for tag in bundles), bundles


def test_navbar_is_the_shared_club_header(client):
    """QuestMaster uses the shared club header: sticky, Nuit theme, dense brand."""
    body = client.get("/aide/commandes-discord/").get_data(as_text=True)

    assert 'data-theme="nuit"' in body
    assert "club-header-solid" in body
    assert "club-header-dense" in body
    # Guided tours target the brand link by id.
    assert '<a id="brand" class="club-brand" href="/">' in body
    assert 'aria-label="Menu de navigation"' in body

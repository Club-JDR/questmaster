"""Tests for the shared layout rendered by base.j2 (navbar, footer, script loading).

Checked on the 404 page: a public page still rendered by Jinja (the other public
pages are on the Vue front, whose layout is tested in front/).
"""

import re

JINJA_PAGE = "/page-qui-n-existe-pas/"


def test_footer_links_back_to_public_site(client, test_app):
    """The footer links to the club's public site, announced as another site."""
    response = client.get(JINJA_PAGE)
    body = response.get_data(as_text=True)

    assert response.status_code == 404
    assert f'href="{test_app.config["SITE_BASE_URL"]}/"' in body
    assert "(site du club, autre site)" in body


def test_navbar_brand_shows_club_logo_and_name(client):
    """The brand block shows the club logo plus the QuestMaster name as its text."""
    body = client.get(JINJA_PAGE).get_data(as_text=True)

    assert 'src="/static/dist/brand/logo-256.webp" alt=""' in body
    # Small-caps wordmark: Q and M full size, the rest in smaller capitals.
    assert (
        '<span>Q<span class="wordmark-petit">uest</span>M<span class="wordmark-petit">aster</span></span>'
        in body
    )


def test_vite_bundles_load_as_modules(client):
    """Every Vite bundle is loaded with type="module".

    Vite emits ES modules with minified top-level names; loaded as classic
    scripts they share the global scope and overwrite each other (this broke
    the theme toggle: one bundle replaced main.js's theme-change helpers).
    """
    body = client.get(JINJA_PAGE).get_data(as_text=True)

    bundles = re.findall(r"<script[^>]*src=\"/static/dist/[^\"]+\"[^>]*>", body)
    assert bundles, "expected Vite bundles on the page"
    assert all('type="module"' in tag for tag in bundles), bundles


def test_navbar_is_the_shared_club_header(client):
    """QuestMaster uses the shared club header: sticky, Nuit theme, dense brand."""
    body = client.get(JINJA_PAGE).get_data(as_text=True)

    assert 'data-theme="nuit"' in body
    assert "club-header-solid" in body
    assert "club-header-dense" in body
    # The brand link keeps the id of the Vue header's (front/shared/components/ClubHeader.vue).
    assert '<a id="brand" class="club-brand" href="/">' in body
    assert 'aria-label="Menu de navigation"' in body

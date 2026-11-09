"""Tests for the shared layout rendered by base.j2 (navbar, footer, script loading)."""

import re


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

"""Smoke test: every demo page renders.

The demo pages render real templates from fake data, so a template that starts
expecting a new variable breaks them silently. ``test_misc_views.py`` checks their
content but is ``integration``-marked (skipped by the default run); this one is
not, so the default run catches a demo page that stops rendering.
"""

import pytest

DEMO_PAGES = [
    "/demo/",
    "/demo/tableau-de-bord/",
    "/demo/inscription/",
    "/demo/gerer/",
    "/demo/poster/",
]


@pytest.mark.parametrize("path", DEMO_PAGES)
def test_demo_page_renders(client, db_session, path):
    assert client.get(path).status_code == 200

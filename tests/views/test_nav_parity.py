"""The Jinja menus (``base.j2``) against ``front/qm/navigation.parity.json``.

The Vue front checks its menus against the same file
(``front/qm/navigation.parity.test.ts``): while both shells coexist, a menu
changed in only one of them fails one of the two tests.
"""

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from bs4 import BeautifulSoup, Tag
from flask import render_template_string, session

ROOT = Path(__file__).resolve().parents[2]
PARITY = json.loads((ROOT / "front" / "qm" / "navigation.parity.json").read_text("utf-8"))


def _entry(item: Tag) -> list:
    """One ``<li>`` of a menu, in the fixture's format."""
    if "menu-title" in (item.get("class") or []):
        return ["title", item.get_text(strip=True)]
    link = item.find("a")
    if link is None:
        # An empty <li></li> or an <hr>: both are separators.
        return ["separator"]
    label = " ".join(link.get_text().split())
    return ["link", label, link["href"], link.get("aria-disabled") != "true"]


def _menus(html: str) -> list[dict]:
    """The desktop menus of a rendered page (the ``<summary id=...>`` dropdowns)."""
    soup = BeautifulSoup(html, "html.parser")
    menus = []
    for menu in PARITY["profiles"]["anonymous"]["menus"]:
        summary = soup.find("summary", id=menu["id"])
        items = summary.find_next_sibling("ul").find_all("li", recursive=False)
        menus.append(
            {
                "id": menu["id"],
                "label": summary.get_text(strip=True),
                "entries": [_entry(item) for item in items],
            }
        )
    return menus


@pytest.mark.parametrize("name", PARITY["profiles"])
def test_jinja_menus_match_the_parity_file(test_app, name):
    profile = PARITY["profiles"][name]
    with (
        test_app.test_request_context("/somewhere/"),
        patch(
            "core.services.SpecialEventService.get_active",
            return_value=profile.get("active_events", []),
        ),
    ):
        if profile["user"]:
            session.update(
                user_id="1",
                username="Alice",
                avatar="/static/img/avatar.webp",
                is_admin=False,
                is_player=True,
                permissions=[],
                **profile["user"],
            )
        html = render_template_string('{% extends "base.j2" %}')

    assert _menus(html) == profile["menus"]

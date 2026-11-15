"""The Jinja admin's sections and the Vue admin shell's are the same list.

``ADMIN_GROUPS`` (``qm/views/admin``) renders the Jinja admin's sidebar and the
navbar's admin menu; ``front/qm/admin/sections.json`` the front's admin shell and
dashboard. While both UIs coexist, a section added, renamed or re-gated in one
must be in the other.
"""

import json
from pathlib import Path

from core.permissions import PERMISSION_KEYS
from qm.views.admin import ADMIN_GROUPS
from qm.views.front import FRONT_PATHS

SECTIONS_JSON = Path(__file__).resolve().parents[2] / "front" / "qm" / "admin" / "sections.json"


def _front_groups() -> list[dict]:
    return json.loads(SECTIONS_JSON.read_text(encoding="utf-8"))["groups"]


def _as_front(groups: list[dict]) -> list[dict]:
    """``ADMIN_GROUPS`` in the JSON's shape (``active_on`` → ``activeOn``)."""
    shaped = []
    for group in groups:
        sections = []
        for section in group["sections"]:
            entry = {key: section[key] for key in ("label", "icon", "href", "permission")}
            if "active_on" in section:
                entry["activeOn"] = list(section["active_on"])
            sections.append(entry)
        shaped.append({"label": group["label"], "icon": group["icon"], "sections": sections})
    return shaped


def test_front_and_jinja_list_the_same_sections():
    assert _front_groups() == _as_front(ADMIN_GROUPS)


def test_every_section_is_gated_by_a_known_capability():
    permissions = {s["permission"] for g in ADMIN_GROUPS for s in g["sections"]}
    assert permissions - {None} <= PERMISSION_KEYS


def test_section_paths_resolve(test_app):
    """Every section's path is a front page or a Jinja admin route, never a 404."""
    adapter = test_app.url_map.bind("localhost")
    for group in ADMIN_GROUPS:
        for section in group["sections"]:
            endpoint, _ = adapter.match(section["href"])
            if section["href"] in FRONT_PATHS:
                assert endpoint.startswith("front.")
            else:
                assert endpoint.startswith("admin.")

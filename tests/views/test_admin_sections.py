"""The admin's sections (``front/qm/admin/sections.json``, the Vue admin shell's list).

Every section is gated by a capability of the catalog (or admins only) and is
a page the front serves.
"""

import json
from pathlib import Path

from core.permissions import PERMISSION_KEYS
from qm.views.front import FRONT_PATHS

SECTIONS_JSON = Path(__file__).resolve().parents[2] / "front" / "qm" / "admin" / "sections.json"


def _sections() -> list[dict]:
    groups = json.loads(SECTIONS_JSON.read_text(encoding="utf-8"))["groups"]
    return [section for group in groups for section in group["sections"]]


def test_every_section_is_gated_by_a_known_capability():
    permissions = {section["permission"] for section in _sections()}
    assert permissions - {None} <= PERMISSION_KEYS


def test_every_capability_opens_a_section():
    """A grantable capability no section uses would grant nothing."""
    used = {section["permission"] for section in _sections()}
    # site.publish widens site.edit's pages (publishing, deleting): no section of its own.
    assert PERMISSION_KEYS - used == {"site.publish"}


def test_every_section_is_a_front_page():
    assert {section["href"] for section in _sections()} <= set(FRONT_PATHS)

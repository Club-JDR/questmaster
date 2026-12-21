"""The admin's sections (``front/qm/admin/sections.json``, the Vue admin shell's list).

Every section is gated by a capability of the catalog (or admins only) and is
a page the front serves.
"""

import json
import re
from dataclasses import fields
from pathlib import Path

from core.permissions import PERMISSION_KEYS
from core.services.admin_waiting import AdminWaiting

FRONT = Path(__file__).resolve().parents[1] / "front" / "qm"
SECTIONS_JSON = FRONT / "admin" / "sections.json"


def _groups() -> list[dict]:
    return json.loads(SECTIONS_JSON.read_text(encoding="utf-8"))["groups"]


def _sections() -> list[dict]:
    return [section for group in _groups() for section in group["sections"]]


def test_every_section_is_gated_by_a_known_capability():
    permissions = {section["permission"] for section in _sections()}
    assert permissions - {None} <= PERMISSION_KEYS


def test_every_capability_opens_a_section():
    """A grantable capability no section uses would grant nothing."""
    used = {section["permission"] for section in _sections()}
    # site.publish widens site.edit's pages (publishing, deleting), users.manage users.view's
    # (editing a member), membership.manage membership.view's (the season's tiers), member.welcome
    # and gm_role.grant open `/accueillir` and `/role-mj` on Discord: no section of their own.
    assert PERMISSION_KEYS - used == {
        "site.publish",
        "users.manage",
        "membership.manage",
        "member.welcome",
        "gm_role.grant",
    }


def test_every_section_is_a_front_page():
    routes = (FRONT / "routes.ts").read_text(encoding="utf-8")
    paths = set(re.findall(r'path:\s*"([^"]+)"', routes))
    assert {section["href"] for section in _sections()} <= paths


def test_the_headers_admin_menu_keeps_to_a_few_daily_sections():
    """The main bar's admin menu must fit without scrolling; the rest is on /admin/."""
    header = [group for group in _groups() if group.get("header")]
    assert header[0]["label"] == "Tâches courantes"
    assert sum(len(group["sections"]) for group in header) <= 7


def test_every_badge_adds_up_known_counts():
    known = {field.name for field in fields(AdminWaiting)}
    for section in _sections():
        assert set(section.get("waiting", [])) <= known, section["label"]

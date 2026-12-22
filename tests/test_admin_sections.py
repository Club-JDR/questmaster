"""The admin's sections (``front/qm/admin/sections.json``, the Vue admin shell's list).

Every section is gated by a capability of the catalog (or admins only) and is
a page the front serves.
"""

import json
import re
from dataclasses import fields
from pathlib import Path

from config.constants import HELP_AUDIENCE_ADMIN
from core.permissions import PERMISSION_KEYS
from core.services.admin_waiting import AdminWaiting
from core.services.help_guide import read_guide
from qm.cli import HELP_GUIDE_DIR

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


def test_every_page_has_an_article_of_the_admins_guide():
    """The « Aide » button of an admin page leads to an article only admins and delegates read."""
    guide = {file.slug: file for file in read_guide(HELP_GUIDE_DIR)}
    asked = [section["help"] for section in _sections()]
    asked.append(json.loads(SECTIONS_JSON.read_text(encoding="utf-8"))["dashboardHelp"])
    for slug in asked:
        assert slug in guide, slug
        assert guide[slug].header.get("audience") == HELP_AUDIENCE_ADMIN, slug

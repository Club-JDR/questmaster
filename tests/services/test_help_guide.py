"""Tests for the user guide's files: their reading, their check, their copy, and the real ones."""

import importlib.util
import re
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from core.exceptions import ValidationError
from core.models import HelpArticle
from core.services.help import HelpService
from core.services.help_guide import HelpGuideService, guide_errors, read_guide
from core.utils.help_text import parse_guide_file, search_text
from qm.cli import HELP_GUIDE_DIR

FAQ_DRAFT_MIGRATION = "f6c4d2b8e1a9_import_the_faq_draft.py"
ROUTES = Path(__file__).parents[2] / "front" / "qm" / "routes.ts"

GOOD = """---
title: Comment s'inscrire ?
summary: Avec le bouton **S'inscrire**.
category: Jouer
audience: player
link: /annonces/
order: 3
wordings:
  - rejoindre une partie
  - m'inscrire
related:
---
Le détail.

Sur deux paragraphes.
"""


def _file(slug="s-inscrire", text=GOOD):
    return parse_guide_file(slug, text)


@pytest.fixture
def service(db_session):
    db_session.query(HelpArticle).delete()
    return HelpGuideService()


def test_parse():
    guide = _file()
    assert guide.header["title"] == "Comment s'inscrire ?"
    assert guide.header["wordings"] == ["rejoindre une partie", "m'inscrire"]
    assert guide.header["related"] == []
    assert guide.body == "Le détail.\n\nSur deux paragraphes."


@pytest.mark.parametrize("text", ["title: x\n", "---\ntitle: x\n", "---\nTitle x\n---\n"])
def test_parse_refuses(text):
    with pytest.raises(ValueError):
        parse_guide_file("x", text)


def test_errors():
    bad = _file(
        "Mauvais_Nom",
        GOOD.replace("audience: player", "audience: tous")
        .replace("order: 3", "order: trois\ncolour: red")
        .replace("link: /annonces/", "link: https://ailleurs.fr/")
        .replace("related:", "related:\n  - inconnu")
        .replace("title: Comment s'inscrire ?\n", ""),
    )
    errors = guide_errors([bad], set())
    assert any("must be a slug" in e for e in errors)
    assert any("unknown key colour" in e for e in errors)
    assert any("title is required" in e for e in errors)
    assert any("audience" in e for e in errors)
    assert any("order is a whole number" in e for e in errors)
    assert any("related inconnu" in e for e in errors)
    assert any(e.startswith("Mauvais_Nom: link") for e in errors)
    assert guide_errors([_file()], {"s-inscrire"}) == [
        "s-inscrire: another article (FAQ, rules) has this slug"
    ]
    assert guide_errors([_file("reglement-mj-4")], set()) == [
        "reglement-mj-4: its name is kept for the rules' articles"
    ]
    assert guide_errors([_file("commandes-discord")], set()) == [
        "commandes-discord: its name is a page of the help centre"
    ]


def test_sync_creates_updates_and_removes_keeping_the_admins_settings(service, db_session):
    result = service.sync([_file(), _file("autre", GOOD.replace("order: 3", "order: 1"))])
    assert sorted(result.created) == ["autre", "s-inscrire"]
    article = db_session.query(HelpArticle).filter_by(slug="s-inscrire").one()
    assert (article.source, article.published, article.position) == ("guide", True, 3)
    assert article.link_path == "/annonces/" and "rejoindre une partie" in article.search_main
    article.extra_wordings, article.featured = ["lapin"], True

    result = service.sync([_file(text=GOOD.replace("Le détail.", "Nouveau détail."))])
    assert (result.created, result.updated, result.removed) == ([], ["s-inscrire"], ["autre"])
    assert article.body_md.startswith("Nouveau détail.")
    assert (article.extra_wordings, article.featured) == (["lapin"], True)
    assert "lapin" in article.search_main
    assert service.sync([_file(text=GOOD.replace("Le détail.", "Nouveau détail."))]).updated == []


def test_sync_changes_nothing_when_a_file_is_wrong(service, db_session):
    with pytest.raises(ValidationError) as caught:
        service.sync([_file(), _file("faux", "---\ntitle: x\n---\n")])
    assert caught.value.code == "HELP_GUIDE_INVALID"
    assert db_session.query(HelpArticle).count() == 0


def _route_patterns() -> list[re.Pattern]:
    """The front's routes, each as a pattern of the paths it answers."""
    paths = re.findall(
        r'path: (?:String\.raw)?[`"]([^`"]+)[`"]', ROUTES.read_text(encoding="utf-8")
    )
    patterns = []
    for path in paths:
        if path.startswith("/:pathMatch"):
            continue
        regex = re.sub(r":\w+(\([^)]*\))?", lambda m: m[1] or "[^/]+", path)
        patterns.append(re.compile(f"{regex}"))
    return patterns


def test_the_guide_files_are_right():
    files = read_guide(HELP_GUIDE_DIR)
    assert files, "the guide has no file"
    assert guide_errors(files, set()) == []
    patterns = _route_patterns()
    for guide in files:
        link = guide.header.get("link")
        if link:
            path = link.split("?")[0].split("#")[0]
            assert any(p.fullmatch(path) for p in patterns), f"{guide.slug}: no page at {link}"
        for target in re.findall(r"\]\((/[^)\s]*)\)", guide.body):
            path = target.split("?")[0].split("#")[0]
            assert any(p.fullmatch(path) for p in patterns), f"{guide.slug}: no page at {target}"


def _faq_draft():
    path = Path(__file__).parents[2] / "migrations" / "versions"
    spec = importlib.util.spec_from_file_location("faq_draft", path / FAQ_DRAFT_MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_faq_draft_passes_the_admins_checks():
    """The FAQ taken in once by a migration: each article as an admin could save it."""
    draft = _faq_draft()
    slugs = {entry[0] for entry in draft.FAQ} | {f.slug for f in read_guide(HELP_GUIDE_DIR)}
    repo = MagicMock()
    repo.get_by_slug.return_value = None
    repo.get_by_slugs.side_effect = lambda wanted: [
        HelpArticle(slug=slug) for slug in wanted if slug in slugs
    ]
    service = HelpService(repository=repo)
    for slug, category, audience, title, summary, body, wordings, related, link, _ in draft.FAQ:
        data = {
            "slug": slug,
            "title": title,
            "summary": summary,
            "body_md": body,
            "category": category,
            "audience": audience,
            "link_path": link,
            "related": related,
            "wordings": wordings,
        }
        values = service._faq_values(data, None)
        assert {key: values[key] for key in data} == data, slug
        assert draft._plain(title, *wordings) == search_text(title, *wordings)
        assert draft._plain(summary, body, category) == search_text(summary, body, category)
        assert "!alerte" not in body + summary, slug
    assert len(draft.FAQ) == len(slugs - {f.slug for f in read_guide(HELP_GUIDE_DIR)})


def test_a_guide_file_can_be_the_admins():
    assert (
        guide_errors([_file(text=GOOD.replace("audience: player", "audience: admin"))], set())
        == []
    )

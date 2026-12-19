"""Tests for TodoTemplateService and what it reads in a request."""

from unittest.mock import patch

import pytest

from core.exceptions import NotFoundError, ValidationError
from core.models import TodoTemplate
from core.services.todo_template import TodoTemplateService, button_of
from core.utils.todo_detection import count_keywords, first_url, guess_system

BLANK = {"name": "x", "origins": ["report_other"], "keywords": [], "steps": []}


@pytest.fixture
def service(db_session):
    db_session.query(TodoTemplate).delete()
    return TodoTemplateService()


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Ajout de deux SYSTEMES", 1),
        ("un nouveau   système : ajouter\nle jeu Alien", 2),
        ("un écosystème", 0),
        ("", 0),
    ],
)
def test_keywords(text, found):
    assert count_keywords(text, ["système", "ajouter le jeu"]) == found


@pytest.mark.parametrize(
    ("text", "found"), [("Sur QM, à ajouter", 1), ("Un bug sur QM", 0), ("ajouter", 0)]
)
def test_a_keyword_of_several_parts_needs_them_all(text, found):
    assert count_keywords(text, ["ajouter + sur qm", " + "]) == found


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("Pouvez-vous ajouter le système Mausritter svp ?", "Mausritter"),
        ("ajouter le jeu « l'appel de cthulhu » merci", "l'appel de cthulhu"),
        ("Le système L'Appel de Cthulhu v7, possible ?", "L'Appel de Cthulhu"),
        ("nouveau système de jeu : Blades in the Dark.", "Blades in the Dark"),
        ("système 7e Mer https://a.fr/Autre", "7e Mer"),
        ("Pouvez-vous ajouter le systeMê pouet pouet ?", "pouet pouet"),
        ("ajouter le jeu blades in the dark svp", "blades in the dark"),
        ("SYSTÈME MAUSRITTER merci", "MAUSRITTER"),
        ("ajouter au jeu le système pouet", "pouet"),
        ("un nouveau système pour les one-shots", None),
        ("il manque un système", None),
        ("Bonjour à tous", None),
    ],
)
def test_the_system_asked_for(text, name):
    assert guess_system(text) == name


@pytest.mark.parametrize(
    ("text", "name"),
    [
        (
            "Bonjour, pouvez-vous ajouter Ironsworn et Ironsworn : Starforged sur QM ? (Les règles "
            "sont différentes)",
            "Ironsworn et Ironsworn : Starforged",
        ),
        (
            "Allo!!\n\nJ'aimerais ajouter Royal Blood à la liste des systèmes s'il vous plait ❤️",
            "Royal Blood",
        ),
        (
            "Bonjour, pouvez-vous ajouter Rangers of a Broken World à la liste des systèmes ? Merci "
            ":blobsmilehappy:",
            "Rangers of a Broken World",
        ),
        (
            "Bonjour ! Pourriez vous ajouter le système suivant s'il vous plaît ? \n"
            '"TLOU TTRPG V4.0"',
            "TLOU TTRPG V4.0",
        ),
        (
            "Salut !\n\nJ'aimerais ajouter Hollows dans la liste des systèmes s'il vous plait ❤️",
            "Hollows",
        ),
        (
            "Bonsoir !\nPouvez-vous ajouter le système Horreur Liminale à la liste des systèmes QM "
            "s'il-vous-plaît ? :3_: \nJ'ai deux images, à voir ce qui marche le mieux pour QM :mav:",
            "Horreur Liminale",
        ),
        (
            "Bonjour, pouvez-vous ajouter le système DOGS à Questmaster svp ? :blobsmilehappy: \n"
            "Pas vraiment de logo mais il y a ça sur la devanture :",
            "DOGS",
        ),
    ],
)
def test_the_clubs_past_requests(text, name):
    assert count_keywords(text, ["système", "ajouter + QM"]) >= 1
    assert guess_system(text) == name


def test_the_first_address():
    assert first_url("voir (https://a.fr/b), ou https://c.fr") == "https://a.fr/b"
    assert first_url("rien") is None


def test_the_most_keywords_win_and_none_comes_last(service):
    def add(name, *keywords, **fields):
        return service.create({**BLANK, "name": name, "keywords": list(keywords), **fields})

    anything = add("a")
    one = add("b", "salon")
    two = add("c", "salon", "archiver")
    add("d", "salon", "archiver", "vite", enabled=False)

    assert service.match("report_other", "Archiver un salon, vite") is two
    assert service.match("report_other", "Un salon") is one
    assert service.match("report_other", "Bonjour") is anything
    assert service.match("message", "Archiver un salon") is None


def test_kept_then_changed_then_deleted(service):
    created = service.create({**BLANK, "name": " A ", "keywords": ["été", " Ete ", " "]})
    assert (created.name, created.keywords, created.enabled) == ("A", ["Ete"], True)

    changed = service.update(created.id, {"steps": ["Voir"], "enabled": False})
    assert (changed.name, changed.steps, changed.enabled) == ("A", ["Voir"], False)

    service.delete(created.id)
    assert service.get_all() == []
    with pytest.raises(NotFoundError):
        service.get(created.id)


@pytest.mark.parametrize(
    ("fields", "field"),
    [
        ({"name": " "}, "name"),
        ({"name": "x" * 81}, "name"),
        ({"origins": []}, "origins"),
        ({"origins": ["message", "autre"], "keywords": ["a"]}, "origins"),
        ({"origins": ["message"]}, "keywords"),
        ({"keywords": ["x" * 61]}, "keywords"),
        ({"steps": [str(n) for n in range(20)]}, "steps"),
        ({"button_label": "x"}, "button_url"),
        ({"button_url": "/admin/"}, "button_label"),
        ({"button_label": "x" * 41, "button_url": "/admin/"}, "button_label"),
        ({"button_label": "x", "button_url": "//autre.site"}, "button_url"),
        ({"button_label": "x", "button_url": "javascript:alert(1)"}, "button_url"),
        ({"button_label": "x", "button_url": "http://exemple.org"}, "button_url"),
        ({"button_label": "x", "button_url": "https://"}, "button_url"),
        ({"button_label": "x", "button_url": "/admin/{autre}"}, "button_url"),
        ({"button_label": "x", "button_url": "/" + "a" * 300}, "button_url"),
    ],
)
def test_refused(service, fields, field):
    with pytest.raises(ValidationError) as error:
        service.create({**BLANK, **fields})
    assert error.value.field == field


@pytest.mark.parametrize(
    "url", ["/admin/vtts/new", "/a?tache={tache}&qui={personne}", "https://exemple.org/a?b=c#d"]
)
def test_a_button_leads_anywhere_safe(service, url):
    created = service.create({**BLANK, "button_label": " Voir ", "button_url": f" {url} "})
    assert button_of(created) == {"label": "Voir", "url": url}


def test_a_name_is_used_once(service, db_session):
    service.create(BLANK)
    savepoint = db_session.begin_nested()
    with (
        patch.object(db_session, "rollback", savepoint.rollback),
        pytest.raises(ValidationError) as error,
    ):
        service.create(BLANK)
    assert error.value.field == "name"

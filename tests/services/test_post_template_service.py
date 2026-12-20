"""Tests for PostTemplateService: the articles' templates and the monthly news' draft."""

from datetime import date, datetime, timedelta

import pytest

from core.exceptions import NotFoundError, ValidationError
from core.models import AppSetting, GameSession, Post, PostTemplate, Todo
from core.services.media import MediaService
from core.services.post_template import LAST_MONTHLY_NEWS_KEY, PostTemplateService, previous_month
from core.utils.timezone import to_utc
from tests.factories import (
    GameFactory,
    MediaFactory,
    SpecialEventFactory,
    SystemFactory,
    UserFactory,
)

JULY = date(2031, 7, 1)
AUGUST_FIRST = to_utc(datetime(2031, 8, 1, 9))
BLOCKS = "{parties_du_mois}\n--\n{evenements}\n--\n{chiffres_du_mois}"


@pytest.fixture
def service(db_session):
    db_session.query(PostTemplate).delete()
    db_session.query(AppSetting).filter_by(key=LAST_MONTHLY_NEWS_KEY).delete()
    return PostTemplateService()


def _data(**changes):
    return {"name": "News", "title": "Jouer en {mois} {annee}", "body_md": "Texte", **changes}


def _session(db_session, game, day):
    start = to_utc(datetime(2031, 7, day, 20))
    db_session.add(GameSession(game_id=game.id, start=start, end=start + timedelta(hours=3)))
    db_session.flush()


@pytest.fixture
def july(db_session, monkeypatch):
    """Two published games in July 2031, one of them in an event, and a draft."""
    monkeypatch.setattr("core.services.post_template.now_utc", lambda: AUGUST_FIRST)
    gm, players = UserFactory(db_session), [UserFactory(db_session) for _ in range(3)]
    system = SystemFactory(db_session, name="Cthulhu 2031")
    event = SpecialEventFactory(db_session, name="Canicule 2031", emoji="☀️")
    common = {"gm_id": gm.id, "system_id": system.id}
    oneshot = GameFactory(
        db_session, name="Le [phare] *noir*", type="oneshot", status="archived", **common
    )
    oneshot.special_event_id = event.id
    campaign = GameFactory(db_session, name="Ombres", type="campaign", status="closed", **common)
    draft = GameFactory(db_session, name="Brouillon secret", status="draft", **common)
    oneshot.players, campaign.players = players[:2], players[1:]
    for game, day in ((oneshot, 3), (campaign, 5), (campaign, 12), (draft, 6)):
        _session(db_session, game, day)
    return oneshot, campaign


class TestTemplates:
    def test_saved_listed_by_name_and_deleted(self, service):
        second = service.create(_data(name=" Sortie ", excerpt=" ", announce=True))
        first = service.create(_data(name="Annonce"))
        assert [t.id for t in service.get_all()] == [first.id, second.id]
        assert (second.name, second.excerpt, second.announce) == ("Sortie", None, True)
        gone = first.id
        service.delete(gone)
        with pytest.raises(NotFoundError):
            service.get(gone)

    @pytest.mark.parametrize(
        ("changes", "field", "placeholder"),
        [
            ({"name": " "}, "name", None),
            ({"name": "x" * 81}, "name", None),
            ({"title": " "}, "title", None),
            ({"cover_media_id": 999999}, "cover_media_id", None),
            ({"body_md": "En {moi}"}, "body_md", "{moi}"),
            # A list of games fits in no title.
            ({"title": "{evenements}"}, "title", "{evenements}"),
        ],
    )
    def test_refused(self, service, changes, field, placeholder):
        with pytest.raises(ValidationError) as error:
            service.create(_data(**changes))
        assert error.value.field == field
        assert (error.value.code == "UNKNOWN_PLACEHOLDER") is (placeholder is not None)
        assert error.value.details.get("placeholder") == placeholder
        assert service.get_all() == []

    def test_a_name_is_taken_once(self, service):
        service.create(_data())
        with pytest.raises(ValidationError) as error:
            service.create(_data())
        assert error.value.field == "name"

    def test_one_monthly_at_most(self, service):
        first = service.create(_data(name="a", monthly=True))
        second = service.create(_data(name="b", monthly=True))
        assert (first.monthly, second.monthly) == (False, True)
        service.update(second.id, _data(name="b", monthly=True))
        assert second.monthly is True

    def test_its_images_are_kept_in_the_library(self, service, db_session):
        media = MediaFactory(db_session)
        service.create(_data(cover_media_id=media.id))
        assert MediaService().count_references(media.id) == 1


class TestFill:
    def test_the_month_in_every_text(self, service):
        template = service.create(
            _data(seo_title="{mois}", focus_keyphrase="jdr {mois} {annee}", body_md="{annee}")
        )
        filled = service.fill(template.id, date(2026, 8, 31))
        assert filled["title"] == "Jouer en août 2026"
        assert (filled["seo_title"], filled["body_md"]) == ("août", "2026")
        assert (filled["focus_keyphrase"], filled["excerpt"]) == ("jdr août 2026", None)
        assert template.title == "Jouer en {mois} {annee}"  # a copy

    def test_what_was_played_names_no_one_and_no_draft(self, service, july):
        oneshot, campaign = july
        template = service.create(_data(body_md=BLOCKS))
        body = service.fill(template.id, JULY)["body_md"]
        games, events, figures = body.split("\n--\n")

        # The names' own Markdown signs are shown, not read.
        assert r"- [Le \[phare\] \*noir\*](" in games
        assert f"/annonces/{oneshot.slug}/) (Cthulhu 2031) : 1 session\n" in games
        assert f"/annonces/{campaign.slug}/) (Cthulhu 2031) : 2 sessions" in games
        assert games.index("### One-shots") < games.index("### Campagnes")
        assert "Brouillon" not in games
        assert events == "- ☀️ Canicule 2031 : 1 partie"
        assert figures.splitlines() == [
            "- 2 parties et 3 sessions",
            "- 9 heures de jeu",
            "- 3 joueur·euses et 1 MJ",
            "- 1 système de jeu",
        ]
        people = [oneshot.gm, *oneshot.players, *campaign.players]
        assert not [person.name for person in people if person.name in body]

    def test_an_empty_month_says_so(self, service):
        template = service.create(_data(body_md=BLOCKS))
        body = service.fill(template.id, date(2015, 2, 1))["body_md"]
        assert "Aucune partie" in body and "Aucun événement" in body
        assert "0 partie et 0 session" in body


class TestMonthlyNews:
    def test_previous_month(self):
        assert previous_month(date(2031, 1, 31)) == date(2030, 12, 1)

    def test_a_draft_and_its_task_once(self, service, db_session, july):
        service.create(_data(monthly=True, announce=True, body_md=BLOCKS))
        post = service.draft_monthly_news(AUGUST_FIRST)

        assert (post.title, post.slug) == ("Jouer en juillet 2031", "jouer-en-juillet-2031")
        assert (post.status, post.published_at, post.author_id) == ("draft", None, None)
        # Its score is computed on its own text, in the form.
        assert (post.announce, post.seo_score, post.noindex) == (True, None, False)
        assert "Ombres" in post.body_md
        todo = db_session.query(Todo).order_by(Todo.id.desc()).first()
        assert (todo.title, todo.source) == ("Relire : Jouer en juillet 2031", "news")
        assert todo.button["url"] == f"/admin/site/posts/{post.id}/edit"

        db_session.delete(post)  # given up: it does not come back
        db_session.commit()
        assert service.draft_monthly_news(AUGUST_FIRST.replace(day=2)) is None
        assert db_session.query(Post).filter_by(slug="jouer-en-juillet-2031").count() == 0

    def test_a_taken_address_gets_a_number(self, service):
        service.create(_data(title="Le mois 2031", monthly=True))
        july = service.draft_monthly_news(AUGUST_FIRST)
        august = service.draft_monthly_news(AUGUST_FIRST.replace(month=9))
        assert (july.slug, august.slug) == ("le-mois-2031", "le-mois-2031-2")

    def test_only_in_the_first_days_and_from_a_monthly_template(self, service):
        template = service.create(_data())
        assert service.draft_monthly_news(AUGUST_FIRST) is None
        service.update(template.id, _data(monthly=True))
        assert service.draft_monthly_news(AUGUST_FIRST.replace(day=8)) is None
        assert service.draft_monthly_news(AUGUST_FIRST.replace(day=7)) is not None

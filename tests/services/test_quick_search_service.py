"""Tests for QuickSearchService: the header's search over names."""

from datetime import UTC, datetime
from uuid import uuid4

from core.models import HelpArticle
from core.services.help import article_search_texts
from core.services.quick_search import QuickSearchService
from tests.factories import (
    GameFactory,
    SpecialEventFactory,
    SystemFactory,
    TrophyFactory,
    UserFactory,
)


def _term() -> str:
    return f"Zork{uuid4().hex[:6]}"


class TestQuickSearchService:
    def test_a_short_term_matches_nothing(self, db_session):
        result = QuickSearchService().search(" a ", None)
        assert (result.games, result.gms, result.systems, result.events, result.trophies) == (
            [],
            [],
            [],
            [],
            [],
        )

    def test_matches_every_kind_by_name(self, db_session, admin_user, gm_user):
        term = _term()
        system = SystemFactory(db_session, name=f"{term} RPG")
        event = SpecialEventFactory(db_session, name=f"Nuits {term}")
        trophy = TrophyFactory(db_session, name=f"Badge {term}")
        gm = UserFactory(db_session, name=f"MJ {term}")
        game = GameFactory(
            db_session, name=f"La {term}", gm_id=gm.id, system_id=system.id, status="open"
        )
        admin_user.is_admin = True

        result = QuickSearchService().search(term.lower(), admin_user)

        assert [g.id for g in result.games] == [game.id]
        assert [u.id for u in result.gms] == [gm.id]
        assert [s.id for s in result.systems] == [system.id]
        assert [e.id for e in result.events] == [event.id]
        assert [t.id for t in result.trophies] == [trophy.id]

    def test_drafts_are_the_viewers_own_and_badges_are_for_everyone(
        self, db_session, gm_user, regular_user
    ):
        term = _term()
        own = GameFactory(db_session, name=f"{term} a", gm_id=gm_user.id, status="draft")
        GameFactory(db_session, name=f"{term} b", gm_id=regular_user.id, status="draft")
        trophy = TrophyFactory(db_session, name=f"Badge {term}")
        gm_user.is_admin = False
        gm_user.permissions = set()

        result = QuickSearchService().search(term, gm_user)

        assert [g.id for g in result.games] == [own.id]
        assert [t.id for t in result.trophies] == [trophy.id]
        anonymous = QuickSearchService().search(term, None)
        assert anonymous.games == []
        assert [t.id for t in anonymous.trophies] == [trophy.id]

    def test_members_need_a_login_and_to_still_be_in_the_club(self, db_session, regular_user):
        term = _term()
        member = UserFactory(db_session, name=f"Membre {term}")
        UserFactory(db_session, name=f"Parti {term}", not_player_as_of=datetime.now(UTC))

        assert [u.id for u in QuickSearchService().search(term, regular_user).members] == [
            member.id
        ]
        assert QuickSearchService().search(term, None).members == []

    def test_gms_need_a_published_game(self, db_session):
        term = _term()
        drafter = UserFactory(db_session, name=f"Brouillon {term}")
        GameFactory(db_session, gm_id=drafter.id, status="draft")
        nobody = UserFactory(db_session, name=f"Personne {term}")

        result = QuickSearchService().search(term, None)

        assert drafter not in result.gms
        assert nobody not in result.gms

    def test_help_articles_come_from_the_help_search(self, db_session):
        term = _term()
        published = HelpArticle(
            slug=f"aide-{term.lower()}",
            source="faq",
            title=f"Que faire de {term} ?",
            summary="S",
            category="C",
            published=True,
        )
        draft = HelpArticle(
            slug=f"brouillon-{term.lower()}",
            source="faq",
            title=f"Brouillon {term}",
            summary="S",
            category="C",
            published=False,
        )
        for article in (published, draft):
            article_search_texts(article)
            db_session.add(article)
        db_session.flush()

        assert [a.id for a in QuickSearchService().search(term, None).help] == [published.id]

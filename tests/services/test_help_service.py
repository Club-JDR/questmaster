"""Tests for HelpService: the FAQ's articles, the search, its settings and what it misses."""

from datetime import timedelta
from unittest.mock import Mock

import pytest

from core.exceptions import NotFoundError, RateLimitedError, ValidationError
from core.models import DiscordTask, HelpArticle, HelpUnansweredSearch, PermissionGrant
from core.services.discord_outbox import DiscordOutboxService
from core.services.help import (
    HELP_SYNONYMS_KEY,
    RULES_SLUG,
    HelpService,
    reads_admin_guide,
    tsquery,
)
from core.services.help_discord import SYNC_HELP_FAQ_TASK
from core.services.help_rules import rules_slug
from core.services.permission import PermissionService
from core.utils.help_text import parse_synonyms
from core.utils.timezone import now_utc
from tests.constants import TEST_ADMIN_USER_ID


def _faq(**changes) -> dict:
    return {
        "title": "Comment m'inscrire à une partie ?",
        "summary": "Cliquez sur **S'inscrire** sur la fiche de la partie.",
        "body_md": "Lisez bien l'annonce avant.",
        "category": "Jouer sur le Club",
        "published": True,
        **changes,
    }


@pytest.fixture
def service(db_session):
    db_session.query(HelpArticle).delete()
    db_session.query(HelpUnansweredSearch).delete()
    db_session.query(DiscordTask).delete()
    return HelpService(outbox=DiscordOutboxService(discord_service=Mock()))


def _tasks(db_session) -> int:
    return db_session.query(DiscordTask).filter_by(task_type=SYNC_HELP_FAQ_TASK).count()


def test_create_fills_the_slug_and_the_end_position(service):
    first = service.create(_faq())
    second = service.create(_faq(title="Faut-il installer quelque chose ?"))
    assert (first.slug, first.position) == ("comment-m-inscrire-a-une-partie", 0)
    assert (second.slug, second.position) == ("faut-il-installer-quelque-chose", 1)
    assert first.source == "faq" and first.search_main.startswith("comment m'inscrire")


@pytest.mark.parametrize(
    "changes, field",
    [
        ({"title": ""}, "title"),
        ({"summary": "x" * 501}, "summary"),
        ({"category": " "}, "category"),
        ({"audience": "everyone"}, "audience"),
        ({"link_path": "https://ailleurs.fr/"}, "link_path"),
        ({"link_path": "//ailleurs.fr/"}, "link_path"),
        ({"related": ["inconnu"]}, "related"),
        ({"slug": "commandes-discord"}, "slug"),
        ({"slug": "reglement-12"}, "slug"),
        ({"slug": "reglement-mj-3"}, "slug"),
        ({"title": "Règlement 2", "slug": ""}, "slug"),
        ({"wordings": ["x" * 101]}, "wordings"),
    ],
)
def test_create_refuses(service, changes, field):
    with pytest.raises(ValidationError) as caught:
        service.create(_faq(**changes))
    assert caught.value.field == field


def test_a_taken_slug_is_refused(service):
    service.create(_faq())
    with pytest.raises(ValidationError) as caught:
        service.create(_faq(summary="Autre"))
    assert caught.value.code == "SLUG_TAKEN"


def test_the_channel_follows_only_what_it_shows(service, db_session):
    article = service.create(_faq(discord=False))
    assert _tasks(db_session) == 0
    service.update(article.id, {"discord": True})
    assert _tasks(db_session) == 1
    service.update(article.id, {"published": False})  # it leaves the channel
    assert _tasks(db_session) == 2
    service.update(article.id, {"summary": "Encore un brouillon."})
    assert _tasks(db_session) == 2


def test_update_merges_and_checks_whole(service):
    article = service.create(_faq())
    changed = service.update(
        article.id, {"wordings": ["  rejoindre une table ", "Rejoindre une TABLE"]}
    )
    assert changed.title == "Comment m'inscrire à une partie ?"
    assert changed.wordings == ["rejoindre une table"]
    assert "rejoindre une table" in changed.search_main


def test_a_guide_article_takes_only_search_settings(service, db_session):
    guide = HelpArticle(
        slug="guide", source="guide", title="T", summary="S", category="C", published=True
    )
    db_session.add(guide)
    db_session.flush()
    with pytest.raises(ValidationError) as caught:
        service.update(guide.id, {"title": "Autre"})
    assert caught.value.code == "HELP_GUIDE_READ_ONLY"
    changed = service.update(guide.id, {"extra_wordings": ["lapin"], "featured": True})
    assert (changed.extra_wordings, changed.featured) == (["lapin"], True)
    assert "lapin" in changed.search_main
    with pytest.raises(ValidationError):
        service.delete(guide.id)


def test_delete_drops_it_from_the_related(service, db_session):
    gone = service.create(_faq(discord=True))
    kept = service.create(_faq(title="Autre question", related=[gone.slug]))
    service.delete(gone.id)
    assert kept.related == []
    assert _tasks(db_session) == 2  # created in the channel, then removed from it
    with pytest.raises(NotFoundError):
        service.get(gone.id)


def test_reorder(service):
    first, second = service.create(_faq()), service.create(_faq(title="Deuxième"))
    assert [a.id for a in service.reorder([second.id, first.id])] == [second.id, first.id]
    with pytest.raises(ValidationError):
        service.reorder([first.id])


def test_drafts_are_not_read(service):
    draft = service.create(_faq(published=False))
    with pytest.raises(NotFoundError):
        service.get_published(draft.slug)
    assert service.list_published() == []


def test_related_keeps_its_order_and_skips_drafts(service):
    one = service.create(_faq(title="Un"))
    draft = service.create(_faq(title="Deux", published=False))
    three = service.create(_faq(title="Trois"))
    article = service.create(_faq(title="Quatre", related=[three.slug, draft.slug, one.slug]))
    assert [a.slug for a in service.related(article)] == [three.slug, one.slug]


def test_tsquery():
    synonyms = parse_synonyms("MJ, meneur, meneuse\nOS, one-shot\nseul")
    assert synonyms == [["mj", "meneur", "meneuse"], ["os", "one shot"]]
    assert tsquery("Être MJ ?", synonyms) == "etre:* | mj | meneur:* | meneuse:*"
    assert tsquery("un one-shot", synonyms) == "un | one | shot:* | os | (one <-> shot)"
    assert tsquery("?!", synonyms) is None


def test_search_ranks_the_title_first_and_understands_accents(service):
    in_title = service.create(_faq(title="Que faire d'un joueur absent ?", summary="Écrivez-lui."))
    in_text = service.create(
        _faq(title="Autre chose", summary="Rien.", body_md="Un joueur peut être absent.")
    )
    service.create(_faq(title="Sans rapport", summary="Rien du tout."))
    found = service.search("ABSENCE d'un joueur")
    assert [hit.article.id for hit in found] == [in_title.id, in_text.id]
    assert found[0].rank > found[1].rank
    assert [h.article.id for h in service.search("évènement")] == []


def test_search_uses_wordings_and_synonyms(service):
    article = service.create(_faq(title="Un joueur ne vient pas", wordings=["lapin"]))
    assert [h.article.id for h in service.search("il m'a posé un lapin")] == [article.id]
    assert service.search("meneur") == []
    service.set_synonyms("MJ, meneur", TEST_ADMIN_USER_ID)
    service.update(article.id, {"summary": "Le MJ lui écrit."})
    assert [h.article.id for h in service.search("meneur")] == [article.id]


def test_search_leaves_drafts_to_the_try_box(service):
    draft = service.create(_faq(published=False))
    assert service.search("inscrire") == []
    assert [h.article.id for h in service.search("inscrire", published_only=False)] == [draft.id]


@pytest.mark.parametrize("question", ["", "a", "  "])
def test_a_too_short_question_finds_nothing(service, question):
    service.create(_faq())
    assert service.search(question) == []


def test_synonyms_are_kept(service, db_session):
    assert service.set_synonyms("  MJ, meneur \n", TEST_ADMIN_USER_ID) == "MJ, meneur"
    assert service.synonyms_text() == "MJ, meneur"
    service.set_synonyms("", TEST_ADMIN_USER_ID)
    assert service.synonyms_text() == ""
    with pytest.raises(ValidationError):
        service.set_synonyms("x" * 4001, TEST_ADMIN_USER_ID)
    assert HELP_SYNONYMS_KEY == "help_synonyms"


def test_unanswered_searches_are_counted_without_a_name(service, db_session):
    service.record_unanswered("Où est le  Pub ?", address="203.0.113.1")
    service.record_unanswered("où est le pub", user_id="123")
    service.record_unanswered("pu", address="203.0.113.1")  # too short to say anything
    rows = service.list_unanswered()
    assert [(r.query, r.example, r.count) for r in rows] == [("ou est le pub", "où est le pub", 2)]
    service.forget_unanswered(rows[0].id)
    assert service.list_unanswered() == []
    with pytest.raises(NotFoundError):
        service.forget_unanswered(rows[0].id)


def test_old_unanswered_searches_are_forgotten(service, db_session):
    db_session.add(
        HelpUnansweredSearch(
            query="vieux", example="vieux", last_at=now_utc() - timedelta(days=181)
        )
    )
    db_session.flush()
    service.record_unanswered("nouveau", address="203.0.113.1")
    assert [r.query for r in service.list_unanswered()] == ["nouveau"]


def test_unanswered_beyond_the_limit_are_not_recorded(db_session):
    db_session.query(HelpUnansweredSearch).delete()
    limits = Mock()
    limits.hit_from_address.side_effect = RateLimitedError("Too many requests.")
    HelpService(rate_limits=limits).record_unanswered("une question", address="203.0.113.1")
    assert db_session.query(HelpUnansweredSearch).count() == 0


def test_feedback(service):
    article = service.create(_faq())
    service.give_feedback(article.slug, True, "203.0.113.1")
    service.give_feedback(article.slug, False, "203.0.113.1")
    service.give_feedback(article.slug, True, "203.0.113.1")
    refreshed = service.get(article.id)
    assert (refreshed.helpful, refreshed.unhelpful) == (2, 1)
    draft = service.create(_faq(title="Brouillon", published=False))
    with pytest.raises(NotFoundError):
        service.give_feedback(draft.slug, True, "203.0.113.1")


def test_the_admins_guide_is_read_by_the_admins_alone(service):
    shown = service.create(_faq(title="Tenir la todo", audience="admin", featured=True))
    other = service.create(_faq(title="Lire la todo", related=[shown.slug], featured=True))
    assert [a.slug for a in service.list_published()] == [other.slug]
    assert [a.slug for a in service.featured()] == [other.slug]
    assert service.related(other) == []
    assert [hit.article.slug for hit in service.search("todo")] == [other.slug]
    with pytest.raises(NotFoundError):
        service.get_published(shown.slug)
    with pytest.raises(NotFoundError):
        service.give_feedback(shown.slug, True, "203.0.113.1")
    assert service.readable_by_id(shown.id) is None
    assert {a.slug for a in service.list_published(with_admin=True)} == {shown.slug, other.slug}
    assert service.get_published(shown.slug, with_admin=True) == shown
    assert service.related(other, with_admin=True) == [shown]
    assert shown.slug in {h.article.slug for h in service.search("todo", with_admin=True)}
    assert service.readable_by_id(shown.id, with_admin=True) == shown


def test_the_admins_guide_never_goes_to_the_faq_channel(service, db_session):
    article = service.create(_faq(audience="admin", discord=True))
    assert article.discord is False
    assert _tasks(db_session) == 0


@pytest.mark.parametrize(
    "is_admin, permissions, expected",
    [
        (True, set(), True),
        (False, {"help.manage"}, True),
        (False, {"member.welcome"}, False),
        (False, set(), False),
    ],
)
def test_who_reads_the_admins_guide(is_admin, permissions, expected):
    assert reads_admin_guide(is_admin, permissions) is expected
    user = Mock(is_admin=is_admin, permissions=permissions)
    assert HelpService.user_reads_admin_guide(user) is expected


def test_a_visitor_does_not_read_the_admins_guide():
    assert HelpService.user_reads_admin_guide(None) is False


def test_a_discord_member_reads_it_by_role_or_grant(db_session, test_app):
    admin_role = test_app.config["DISCORD_ADMIN_ROLE_ID"]
    PermissionService().grant("help.manage", PermissionGrant.SUBJECT_USER, "help-reader-1")
    assert HelpService.member_reads_admin_guide("help-reader-0", [admin_role])
    assert HelpService.member_reads_admin_guide("help-reader-1", [])
    assert not HelpService.member_reads_admin_guide("help-reader-2", ["another-role"])


def test_several_faq_articles_change_at_once(service, db_session):
    one = service.create(_faq(title="Un", published=False, discord=True))
    two = service.create(_faq(title="Deux", published=False, discord=False))
    service.update_many([one.id, two.id], {"published": True, "featured": True})
    assert (one.published, one.featured, two.published, two.featured) == (True, True, True, True)
    assert _tasks(db_session) == 1  # « Un » now shows in the channel
    service.update_many([two.id], {"featured": False})
    assert (two.featured, _tasks(db_session)) == (False, 1)


@pytest.mark.parametrize("changes", [{}, {"other": True}])
def test_a_bulk_change_needs_a_change(service, changes):
    article = service.create(_faq())
    with pytest.raises(ValidationError):
        service.update_many([article.id], changes)


def test_a_bulk_change_takes_faq_articles_only(service, db_session):
    article = service.create(_faq())
    guide = HelpArticle(
        slug="guide-x", source="guide", title="G", summary="S", category="C", published=True
    )
    db_session.add(guide)
    db_session.flush()
    for ids in ([], [article.id, guide.id], [article.id, 999999]):
        with pytest.raises(ValidationError):
            service.update_many(ids, {"published": False})
    assert article.published is True


def test_a_rules_like_word_is_still_an_address(service):
    assert service.create(_faq(slug="reglement-du-club")).slug == "reglement-du-club"


@pytest.mark.parametrize("document", ["general", "gm"])
def test_the_rules_addresses_are_the_ones_kept(document):
    assert RULES_SLUG.fullmatch(rules_slug(document, 42))

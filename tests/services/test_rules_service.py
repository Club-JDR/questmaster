"""Tests for the club's rules: the draft, its versions, the Discord channel and « Détail »."""

import importlib.util
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from config.constants import HELP_SOURCE_RULES, RULES_DOCUMENTS
from core.exceptions import DiscordAPIError, NotFoundError, ValidationError
from core.models import (
    DiscordTask,
    HelpArticle,
    RuleArticle,
    RulesDiscordMessage,
    RuleVersion,
    User,
)
from core.models.user import ProfileLookup, restore_profile_lookups, set_profile_lookup
from core.services.discord_outbox import DiscordOutboxService
from core.services.help import HelpService
from core.services.help_rules import rules_slug
from core.services.rules import RulesService
from core.services.rules_discord import SYNC_RULES_TASK, sync_rules
from core.services.rules_interaction import (
    MSG_ACCEPTED,
    MSG_ALREADY_ACCEPTED,
    MSG_GONE,
    MSG_NOT_PUBLISHED,
    RulesInteractionService,
)
from core.utils.help_message import answer_embed
from core.utils.rules_message import accept_button, article_heading, rules_messages

CHANNEL = "930000000000000001"
RULES_DRAFT_MIGRATION = "b8d4f1a6c2e7_import_the_rules_draft.py"


def _article(**changes) -> dict:
    return {
        "emoji": "🎲",
        "title": "Comportement",
        "summary": "",
        "body_md": "Restez poli.",
        **changes,
    }


@pytest.fixture
def service(db_session, test_app, monkeypatch):
    monkeypatch.setitem(test_app.config, "RULES_CHANNEL_ID", CHANNEL)
    for model in (RuleVersion, RuleArticle, RulesDiscordMessage, DiscordTask):
        db_session.query(model).delete()
    db_session.query(HelpArticle).filter_by(source=HELP_SOURCE_RULES).delete()
    return RulesService(outbox=DiscordOutboxService(discord_service=Mock()))


def _tasks(db_session) -> int:
    return db_session.query(DiscordTask).filter_by(task_type=SYNC_RULES_TASK).count()


def test_articles_are_written_in_order_and_checked(service):
    first = service.create("general", _article())
    second = service.create("general", _article(title="Contenu", emoji=""))
    service.create("gm", _article(title="Responsabilités"))
    assert [a.id for a in service.draft("general").articles] == [first.id, second.id]
    with pytest.raises(ValidationError) as missing:
        service.create("general", _article(title="  "))
    assert missing.value.field == "title"
    with pytest.raises(ValidationError) as long:
        service.update(first.id, {"body_md": "x" * 4001})
    assert long.value.field == "body_md"
    with pytest.raises(NotFoundError):
        service.create("other", _article())


def test_update_keeps_what_is_not_sent(service):
    article = service.create("general", _article(summary="En bref."))
    service.update(article.id, {"title": "Respect"})
    assert (article.title, article.summary, article.body_md) == (
        "Respect",
        "En bref.",
        "Restez poli.",
    )


def test_reorder_needs_every_article(service):
    first, second = service.create("gm", _article()), service.create("gm", _article(title="B"))
    assert [a.id for a in service.reorder("gm", [second.id, first.id]).articles] == [
        second.id,
        first.id,
    ]
    with pytest.raises(ValidationError):
        service.reorder("gm", [first.id])


def test_publishing_takes_a_snapshot_as_the_next_version(service, db_session):
    with pytest.raises(ValidationError) as empty:
        service.publish("general", None)
    assert empty.value.code == "RULES_EMPTY"
    article = service.create("general", _article())
    assert service.draft("general").changes == 1
    with patch("core.services.rules.ShowcaseService.purge_site_pages") as purge:
        draft = service.publish("general", None)
    assert (draft.version.number, draft.changes) == (1, 0)
    assert _tasks(db_session) == 1
    purge.assert_called_once()  # the public site shows the rules too
    assert [v.document for v in service.published_all()] == ["general"]
    with pytest.raises(ValidationError) as same:
        service.publish("general", None)
    assert same.value.code == "RULES_UNCHANGED"

    service.update(article.id, {"body_md": "Restez courtois."})
    assert service.published("general").articles[0]["body_md"] == "Restez poli."
    assert service.publish("general", None).version.number == 2
    assert service.published("general").articles[0]["body_md"] == "Restez courtois."


def test_changes_count_moves_and_removals(service):
    first, second = (
        service.create("general", _article()),
        service.create("general", _article(title="B")),
    )
    service.publish("general", None)
    service.reorder("general", [second.id, first.id])
    assert service.draft("general").changes == 2
    service.delete(first.id)
    assert service.draft("general").changes == 2  # B moved up, the first one removed


def test_an_unpublished_document_is_not_read(service):
    service.create("gm", _article())
    with pytest.raises(NotFoundError):
        service.published("gm")


def test_a_deleted_publisher_leaves_the_version(service, db_session):
    user = User(id="930000000000000099", name="Admin")
    db_session.add(user)
    db_session.flush()
    service.create("general", _article())
    version = service.publish("general", user.id).version
    db_session.delete(user)
    db_session.flush()
    db_session.refresh(version)
    assert version.published_by_id is None


# -- Discord -------------------------------------------------------------------------


def _version(articles, document="general", number=1) -> RuleVersion:
    from datetime import datetime, timezone

    return RuleVersion(
        document=document,
        number=number,
        articles=articles,
        published_at=datetime(2026, 12, 21, 10, tzinfo=timezone.utc),
    )


def test_messages_show_the_short_version_with_a_detail_button():
    articles = [
        {"id": 7, "emoji": "📨", "title": "Contact", "summary": "En bref.", "body_md": "Tout."},
        {"id": 8, "emoji": "", "title": "Gratuité", "summary": "", "body_md": "Gratuit."},
    ]
    [message] = rules_messages(_version(articles))
    header, contact, free = message["embeds"]
    assert header["title"] == "Règlement du Club JDR"
    assert "Version 1, en vigueur depuis le 21/12/2026" in header["description"]
    assert (contact["title"], contact["description"]) == ("📨 Article 1 – Contact", "En bref.")
    assert (free["title"], free["description"]) == ("Article 2 – Gratuité", "Gratuit.")
    [button] = message["components"][0]["components"]
    assert (button["custom_id"], button["label"]) == ("rules:7", "Détail : Article 1")


def test_a_long_document_takes_several_messages():
    articles = [
        {"id": n, "emoji": "", "title": f"Titre {n}", "summary": "", "body_md": "x" * 3000}
        for n in range(1, 4)
    ]
    messages = rules_messages(_version(articles, document="gm"))
    assert len(messages) == 3
    assert messages[1]["embeds"][0]["title"] == "Article MJ2 – Titre 2"


def test_the_channel_holds_the_general_rules_then_the_gms(service):
    service.create("gm", _article(title="Responsabilités"))
    service.publish("gm", None)
    service.create("general", _article())
    service.publish("general", None)
    discord = _discord()
    discord.create_message.side_effect = [{"id": "1"}, {"id": "2"}]
    sync_rules(discord, {}, lambda _: None)
    titles = [c.kwargs["embeds"][0]["title"] for c in discord.create_message.call_args_list]
    assert titles == ["Règlement du Club JDR", "Règlement des MJ"]

    sync_rules(discord, {}, lambda _: None)  # unchanged: nothing sent again
    assert discord.create_message.call_count == 2
    discord.update_message.assert_not_called()


def test_a_message_deleted_by_hand_is_posted_again(service, db_session):
    service.create("general", _article())
    service.publish("general", None)
    discord = _discord()
    discord.create_message.side_effect = [{"id": "1"}, {"id": "2"}]
    sync_rules(discord, {}, lambda _: None)
    db_session.query(RulesDiscordMessage).one().digest = "changed"
    discord.update_message.side_effect = DiscordAPIError("gone", status_code=404)
    sync_rules(discord, {}, lambda _: None)
    assert db_session.query(RulesDiscordMessage).one().message_id == "2"


def test_without_a_channel_nothing_is_posted(service, test_app, monkeypatch):
    monkeypatch.setitem(test_app.config, "RULES_CHANNEL_ID", None)
    service.create("general", _article())
    service.publish("general", None)
    discord = _discord()
    sync_rules(discord, {}, lambda _: None)
    discord.create_message.assert_not_called()


def _discord() -> Mock:
    return Mock()


def test_channels_are_clickable_on_discord(service, db_session):
    service.create("general", _article(body_md="Présentez-vous dans <#77|👋︱accueil>, pas ici."))
    service.publish("general", None)
    discord = _discord()
    discord.create_message.side_effect = [{"id": "1"}, {"id": "2"}]
    sync_rules(discord, {}, lambda _: None)
    [_header, embed] = discord.create_message.call_args.kwargs["embeds"]
    text = embed["description"]
    assert text == "Présentez-vous dans <#77>, pas ici."  # Discord shows the channel's name


def test_the_published_rules_are_searched_in_the_help_centre(service):
    kept = service.create("general", _article(title="Ponctualité", body_md="Soyez à l'heure."))
    gone = service.create("general", _article(title="Retards", body_md="Prévenez."))
    service.create("gm", _article(title="Responsabilités", summary="Le MJ veille."))
    service.publish("general", None)
    service.publish("gm", None)
    help_service = HelpService(outbox=DiscordOutboxService(discord_service=Mock()))

    def rules_hits(question):  # the guide's articles may answer too
        hits = help_service.search(question)
        return [h for h in hits if h.article.source == HELP_SOURCE_RULES]

    [hit] = rules_hits("ponctualité")
    assert (hit.article.slug, hit.article.title) == (
        rules_slug("general", kept.id),
        "Article 1 – Ponctualité",
    )
    assert hit.article.link_path == "/reglement/#article-1"
    assert hit.article.summary == "Soyez à l'heure."  # no short version: the text's start
    embed = answer_embed(hit.article)  # /aide on Discord leads to the rules' page
    assert embed["url"].endswith("/reglement/#article-1")
    assert "Lire dans le règlement" in embed["description"]
    [gm] = rules_hits("responsabilités")
    assert (gm.article.audience, gm.article.summary) == ("gm", "Le MJ veille.")
    assert gm.article.link_path == "/reglement/mj/#article-mj-1"

    help_service.update(hit.article.id, {"extra_wordings": ["en retard"], "featured": True})
    service.delete(gone.id)
    service.update(kept.id, {"title": "Être à l'heure"})
    service.publish("general", None)
    assert not rules_hits("prévenez")  # removed with its article
    [hit] = rules_hits("en retard")  # the admins' wordings kept
    assert hit.article.title == "Article 1 – Être à l'heure"
    assert hit.article.featured is True  # and put forward still
    with pytest.raises(ValidationError):
        help_service.update(hit.article.id, {"title": "Autre"})
    with pytest.raises(ValidationError):
        help_service.delete(hit.article.id)


def _click(article_id) -> dict:
    return {"type": 3, "data": {"custom_id": f"rules:{article_id}"}}


def test_detail_shows_the_published_text_to_the_reader_alone(service):
    article = service.create("general", _article(summary="En bref."))
    interactions = RulesInteractionService(service)
    assert interactions.handles(_click(article.id))
    assert MSG_GONE.split(".")[0] in interactions.handle(_click(article.id))["data"]["content"]

    service.publish("general", None)
    service.update(article.id, {"body_md": "Brouillon pas encore publié."})
    answer = interactions.handle(_click(article.id))["data"]
    assert answer["flags"] == 64
    [embed] = answer["embeds"]
    assert embed["title"] == article_heading(
        "general", 1, {"emoji": "🎲", "title": "Comportement"}
    )
    assert embed["description"] == "Restez poli."
    assert embed["url"].endswith("/reglement/#article-1")


def _typing(value, command="avertir", option="article") -> dict:
    return {
        "type": 4,
        "data": {
            "name": command,
            "options": [
                {"name": "membre", "type": 6, "value": "42"},
                {"name": option, "type": 4, "value": value, "focused": True},
            ],
        },
    }


def test_avertir_is_offered_the_articles_in_force(service):
    respect = service.create("general", _article(title="Respect"))
    service.create("general", _article(title="Ponctualité"))
    service.publish("general", None)
    gm_respect = service.create("gm", _article(title="Respect des joueurs"))
    service.publish("gm", None)
    service.create("general", _article(title="Pas encore publié"))
    interactions = RulesInteractionService(service)

    assert interactions.handles(_typing(""))
    assert not interactions.handles(_typing("", command="aide"))
    assert not interactions.handles(_typing("", option="raison"))
    answer = interactions.handle(_typing(""))
    assert answer["type"] == 8
    assert [c["name"] for c in answer["data"]["choices"]] == [
        "Article 1 – Respect",
        "Article 2 – Ponctualité",
        "Article MJ1 – Respect des joueurs",
    ]
    choices = interactions.handle(_typing("respect"))["data"]["choices"]
    assert [c["value"] for c in choices] == [str(respect.id), str(gm_respect.id)]
    assert interactions.handle(_typing("mj 1"))["data"]["choices"][0]["value"] == str(
        gm_respect.id
    )
    assert interactions.handle(_typing("PONCTUALITE"))["data"]["choices"][0]["name"].endswith(
        "Ponctualité"
    )


# -- The imported draft ------------------------------------------------------------------


def test_the_rules_draft_passes_the_admins_checks():
    path = Path(__file__).parents[2] / "migrations" / "versions" / RULES_DRAFT_MIGRATION
    spec = importlib.util.spec_from_file_location("rules_draft", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for document, emoji, title, summary, body in module.RULES:
        assert document in RULES_DOCUMENTS
        data = {"emoji": emoji, "title": title, "summary": summary, "body_md": body}
        assert RulesService._values(data) == data, title
        assert "!alerte" not in summary + body, title
    assert [r[0] for r in module.RULES].count("general") == 9


# -- Acceptance ------------------------------------------------------------------------


def test_an_acceptance_lasts_until_a_version_asks_again(service, db_session):
    member = User(id="930000000000000101", name="Nouvelle")
    db_session.add(member)
    db_session.flush()
    assert service.has_accepted(member.id, "general")  # nothing published yet

    article = service.create("general", _article())
    service.publish("general", None)  # the first version always asks
    assert service.to_accept(member.id) == ["general"]
    assert service.accept(member.id, "general")[1] is True
    assert service.accept(member.id, "general")[1] is False  # already
    assert service.to_accept(member.id) == []

    service.update(article.id, {"title": "Coquille corrigée"})
    service.publish("general", None)
    assert service.has_accepted(member.id, "general")

    service.update(article.id, {"body_md": "Une vraie règle nouvelle."})
    service.publish("general", None, ask_acceptance=True)
    assert not service.has_accepted(member.id, "general")
    version, new = service.accept(member.id, "general")
    assert (version.number, new) == (3, True)
    assert service.has_accepted(member.id, "general")


def test_a_double_click_on_accept_records_one_acceptance(service, db_session):
    member = User(id="930000000000000102", name="Pressée")
    db_session.add(member)
    db_session.flush()
    service.create("general", _article())
    service.publish("general", None)
    service.accept(member.id, "general")

    # The second click read « not accepted yet » before the first one was committed.
    with patch.object(service.acceptances, "last_number", return_value=None):
        version, new = service.accept(member.id, "general")

    assert (version.number, new) == (1, False)


def test_unpublished_rules_cannot_be_accepted(service):
    with pytest.raises(NotFoundError):
        service.accept("930000000000000101", "gm")


def test_each_document_ends_with_its_accept_button():
    articles = [{"id": 7, "emoji": "", "title": "Contact", "summary": "Bref.", "body_md": "Tout."}]
    [message] = rules_messages(_version(articles, document="gm"))
    details, accept = message["components"]
    assert details["components"][0]["custom_id"] == "rules:7"
    assert accept["components"] == [accept_button("gm")]
    assert accept["components"][0]["custom_id"] == "rules-accept:gm"
    assert accept["components"][0]["label"] == "J'accepte le règlement des MJ"

    many = [
        {"id": i, "emoji": "", "title": f"Article {i}", "summary": "Bref.", "body_md": "x"}
        for i in range(25)
    ]
    *firsts, last = rules_messages(_version(many))
    assert all(len(m["components"]) <= 2 for m in firsts)  # ten embeds a message
    assert last["components"][-1]["components"] == [accept_button("general")]


def _accept_click(document="general", user_id="930000000000000102") -> dict:
    return {
        "type": 3,
        "member": {"user": {"id": user_id, "username": "nouvelle", "global_name": "Nouvelle"}},
        "data": {"custom_id": f"rules-accept:{document}"},
    }


def test_a_newcomer_accepts_the_rules_on_discord(service, db_session):
    service.create("general", _article())
    service.publish("general", None)
    interactions = RulesInteractionService(service)
    assert interactions.handles(_accept_click())

    # As in a request: cached profiles only, and no lookup of the new account.
    lookups = set_profile_lookup(ProfileLookup.CACHED)
    try:
        with patch("core.services.user.UserService.sync_profile") as sync_profile:
            answer = interactions.handle(_accept_click())["data"]
    finally:
        restore_profile_lookups(lookups)
    sync_profile.assert_not_called()  # Discord waits for the answer
    assert answer["flags"] == 64
    assert answer["content"] == MSG_ACCEPTED.format(number=1, name="Règlement du Club JDR")
    stored = db_session.query(User.name).filter_by(id="930000000000000102").scalar()
    assert stored == "Nouvelle"
    assert service.has_accepted("930000000000000102", "general")

    assert interactions.handle(_accept_click())["data"]["content"] == (
        MSG_ALREADY_ACCEPTED.format(name="Règlement du Club JDR")
    )
    assert interactions.handle(_accept_click("gm"))["data"]["content"] == MSG_NOT_PUBLISHED
    assert interactions.handle(_accept_click("other"))["data"]["content"] == MSG_NOT_PUBLISHED

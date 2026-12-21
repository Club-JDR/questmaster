"""Tests for the Discord side of the help centre: the FAQ channel, « Réponse » and ``/aide``."""

from unittest.mock import Mock

import pytest

from core.exceptions import DiscordAPIError
from core.models import DiscordTask, HelpArticle, HelpDiscordMessage, HelpUnansweredSearch
from core.repositories.help import HelpArticleRepository
from core.services.discord_outbox import DiscordOutboxService
from core.services.help import HelpService, article_search_texts
from core.services.help_discord import sync_help_faq
from core.services.help_interaction import MSG_GONE, MSG_TOO_SHORT, HelpInteractionService
from core.utils.help_message import contents_message, faq_messages

CHANNEL, GUILD = "920000000000000001", "920000000000000002"


def _article(db_session, title, category="Jouer", position=0, **changes) -> HelpArticle:
    values = {
        "slug": title.lower().replace(" ", "-"),
        "source": "faq",
        "title": title,
        "summary": f"Réponse courte à {title}.",
        "body_md": f"Le détail de {title}.",
        "category": category,
        "position": position,
        "published": True,
        "discord": True,
        **changes,
    }
    article = HelpArticle(**values)
    article_search_texts(article)
    db_session.add(article)
    db_session.flush()
    return article


@pytest.fixture
def clean(db_session, test_app, monkeypatch):
    monkeypatch.setitem(test_app.config, "HELP_FAQ_CHANNEL_ID", CHANNEL)
    monkeypatch.setitem(test_app.config, "DISCORD_GUILD_ID", GUILD)
    for model in (HelpArticle, HelpDiscordMessage, HelpUnansweredSearch, DiscordTask):
        db_session.query(model).delete()
    return db_session


@pytest.fixture
def discord():
    mock = Mock()
    mock.create_message.side_effect = [{"id": str(900 + n)} for n in range(50)]
    return mock


def _sync(discord):
    sync_help_faq(discord, {}, lambda _progress: None)


def test_messages_by_category_with_an_answer_button_for_a_detail():
    articles = [
        HelpArticle(id=1, title="Un", summary="a", body_md="détail", category="Jouer"),
        HelpArticle(id=2, title="Deux", summary="b", body_md="", category="Jouer"),
        HelpArticle(id=3, title="Trois", summary="c", body_md="d", category="L'association"),
    ]
    messages = faq_messages(articles)
    assert [m["label"] for m in messages] == ["Jouer", "L'association"]
    first = messages[0]
    assert [e["title"] for e in first["embeds"]] == ["Un", "Deux"]
    assert first["embeds"][0]["author"] == {"name": "Jouer"} and "author" not in first["embeds"][1]
    buttons = first["components"][0]["components"]
    assert [(b["custom_id"], b["label"]) for b in buttons] == [("help:1", "Réponse : Un")]


def test_a_long_category_takes_several_messages():
    articles = [
        HelpArticle(id=n, title=f"Q{n}", summary="x", body_md="y", category="Jouer")
        for n in range(12)
    ]
    messages = faq_messages(articles)
    assert [len(m["embeds"]) for m in messages] == [10, 2]
    assert [len(row["components"]) for row in messages[0]["components"]] == [5, 5]


def test_contents_link_each_category_once():
    message = contents_message([("Jouer", "u1"), ("Jouer", "u2"), ("Le Club", "u3")])
    buttons = message["components"][0]["components"]
    assert [(b["label"], b.get("url")) for b in buttons[:2]] == [
        ("Jouer", "u1"),
        ("Le Club", "u3"),
    ]
    assert buttons[2]["url"].endswith("/aide/")


def test_sync_posts_the_contents_first_then_edits_only_what_changed(clean, discord):
    first = _article(clean, "Un", position=0)
    _article(clean, "Deux", category="Le Club", position=1)
    _article(clean, "Brouillon", position=2, published=False)
    _article(clean, "Pas sur Discord", position=3, discord=False)
    _sync(discord)
    calls = discord.create_message.call_args_list
    assert len(calls) == 3
    assert calls[0].kwargs["content"] == "La foire aux questions arrive."
    assert [e["title"] for e in calls[1].kwargs["embeds"]] == ["Un"]
    contents = discord.update_message.call_args
    assert contents.args == ("900", CHANNEL)
    links = [b["url"] for b in contents.kwargs["components"][0]["components"][:2]]
    assert links == [f"https://discord.com/channels/{GUILD}/{CHANNEL}/{n}" for n in (901, 902)]

    discord.reset_mock()
    _sync(discord)  # nothing changed: nothing sent
    assert not discord.create_message.called and not discord.update_message.called

    first.summary = "Nouvelle réponse."
    _sync(discord)
    assert [c.args[0] for c in discord.update_message.call_args_list] == ["901"]


def test_sync_deletes_what_is_left_over(clean, discord):
    _article(clean, "Un", position=0)
    gone = _article(clean, "Deux", category="Le Club", position=1)
    _sync(discord)
    gone.discord = False
    _sync(discord)
    discord.delete_message.assert_called_once_with("902", CHANNEL)
    assert [r.position for r in clean.query(HelpDiscordMessage).order_by("position")] == [0, 1]


def test_a_message_deleted_by_hand_is_posted_again(clean, discord):
    article = _article(clean, "Un")
    _sync(discord)
    article.summary = "Changée."
    discord.update_message.side_effect = [DiscordAPIError("gone", status_code=404), {}]
    _sync(discord)  # its message was gone; the contents' link changes
    assert discord.create_message.call_count == 3
    row = clean.query(HelpDiscordMessage).filter_by(position=1).one()
    assert row.message_id == "902"


def test_a_new_channel_starts_over(clean, discord, test_app, monkeypatch):
    _article(clean, "Un")
    _sync(discord)
    monkeypatch.setitem(test_app.config, "HELP_FAQ_CHANNEL_ID", "920000000000000009")
    _sync(discord)
    assert discord.delete_message.call_count == 2
    assert {r.channel_id for r in clean.query(HelpDiscordMessage)} == {"920000000000000009"}


def test_an_empty_faq_clears_the_channel(clean, discord):
    article = _article(clean, "Un")
    _sync(discord)
    article.published = False
    _sync(discord)
    assert discord.delete_message.call_count == 2
    assert clean.query(HelpDiscordMessage).count() == 0


def test_the_outbox_runs_it(clean, discord):
    _article(clean, "Un")
    outbox = DiscordOutboxService(discord_service=discord)
    HelpService(outbox=outbox).reorder([a.id for a in clean.query(HelpArticle)])
    outbox.drain()
    assert discord.create_message.call_count == 2


def _command(question):
    return {
        "type": 2,
        "data": {"name": "aide", "options": [{"name": "question", "value": question}]},
        "member": {"user": {"id": "123"}},
    }


def test_answer_button(clean):
    article = _article(clean, "Un", link_path="/annonces/")
    service = HelpInteractionService()
    click = {"type": 3, "data": {"custom_id": f"help:{article.id}"}}
    assert service.handles(click)
    answer = service.handle(click)
    assert answer["data"]["flags"] == 64
    embed = answer["data"]["embeds"][0]
    assert embed["title"] == "Un" and embed["url"].endswith("/aide/un/")
    assert "Le détail de Un." in embed["description"]
    assert "/annonces/)" in embed["description"]
    article.published = False
    assert service.handle(click)["data"]["content"] == MSG_GONE
    assert (
        service.handle({"type": 3, "data": {"custom_id": "help:x"}})["data"]["content"] == MSG_GONE
    )


def test_help_command(clean):
    _article(clean, "Inscription à une partie", position=0)
    _article(clean, "Partie complète", position=1)
    service = HelpInteractionService()
    assert service.handles(_command("x")) and not service.handles(
        {"type": 2, "data": {"name": "info"}}
    )
    answer = service.handle(_command("inscription partie"))["data"]
    assert answer["embeds"][0]["title"] == "Inscription à une partie"
    assert answer["embeds"][1]["title"] == "Voir aussi"
    assert service.handle(_command("a"))["data"]["content"] == MSG_TOO_SHORT


def test_help_command_without_an_answer_tells_the_admins(clean):
    answer = HelpInteractionService().handle(_command("dragons volants"))["data"]
    assert "dragons volants" in answer["content"]
    assert [r.query for r in clean.query(HelpUnansweredSearch)] == ["dragons volants"]


def test_the_admins_guide_answers_the_admins_alone(clean, test_app):
    article = _article(clean, "Tenir la todo", audience="admin", discord=False)
    service = HelpInteractionService()
    asked = _command("tenir la todo")
    assert "Je n'ai pas trouvé" in service.handle(asked)["data"]["content"]
    asked["member"]["roles"] = [test_app.config["DISCORD_ADMIN_ROLE_ID"]]
    assert service.handle(asked)["data"]["embeds"][0]["title"] == "Tenir la todo"
    click = {"type": 3, "data": {"custom_id": f"help:{article.id}"}, "member": asked["member"]}
    assert service.handle(click)["data"]["embeds"][0]["title"] == "Tenir la todo"
    click["member"] = {"user": {"id": "123"}}
    assert service.handle(click)["data"]["content"] == MSG_GONE


def test_the_faq_channel_never_shows_the_admins_guide(clean):
    _article(clean, "Tenir la todo", audience="admin")
    assert HelpArticleRepository().get_faq_for_discord() == []

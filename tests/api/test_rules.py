"""The rules' endpoints: /rules/<document>/ (public) and their admin section (``rules.manage``)."""

import re

import pytest

from core.models import DiscordTask, RuleArticle, RuleVersion
from core.services.permission import PermissionService
from tests.constants import TEST_REGULAR_USER_ID

DRAFT = "/api/v1/rule-documents/general/"
BODY = {
    "emoji": "📨",
    "title": "Contact avec les Admins",
    "summary": "Urgence : `/signaler`.",
    "body_md": "Le salon : <#123456789|Accueil>. En urgence, `/signaler message: …`.",
}


@pytest.fixture
def clean(db_session):
    for model in (RuleVersion, RuleArticle, DiscordTask):
        db_session.query(model).delete()
    return db_session


@pytest.fixture
def editor(api_client, player_headers, clean):
    """A member holding ``rules.manage`` alone."""
    PermissionService().grant("rules.manage", "user", TEST_REGULAR_USER_ID)
    return api_client, player_headers


def test_admin_needs_rules_manage(api_client, player_headers, clean):
    assert api_client.get(DRAFT, headers=player_headers).status_code == 403
    assert api_client.post(f"{DRAFT}publish/", headers=player_headers).status_code == 403


def test_write_publish_and_read(editor, api_client):
    client, headers = editor
    assert api_client.get("/api/v1/rules/general/").status_code == 404  # never published

    created = client.post(f"{DRAFT}articles/", json=BODY, headers=headers)
    assert created.status_code == 201
    article = created.get_json()
    second = client.post(f"{DRAFT}articles/", json={**BODY, "title": "Gratuité"}, headers=headers)
    ids = [second.get_json()["id"], article["id"]]
    draft = client.put(f"{DRAFT}order/", json={"ids": ids}, headers=headers).get_json()
    assert [a["id"] for a in draft["articles"]] == ids
    assert (draft["version"], draft["changes"], draft["path"]) == (None, 2, "/reglement/")

    published = client.post(f"{DRAFT}publish/", headers=headers).get_json()
    assert (published["version"]["number"], published["changes"]) == (1, 0)
    again = client.post(f"{DRAFT}publish/", headers=headers)
    assert (again.status_code, again.get_json()["code"]) == (400, "RULES_UNCHANGED")

    page = api_client.get("/api/v1/rules/general/").get_json()  # public
    assert (page["name"], page["number"]) == ("Règlement du Club JDR", 1)
    first, contact = page["articles"]
    assert (first["label"], contact["label"], contact["id"]) == (
        "Article 1",
        "Article 2",
        article["id"],
    )
    assert "summary_html" not in contact  # the short version is the channel's
    assert (first["anchor"], contact["anchor"]) == ("article-1", "article-2")
    assert '<a href="https://discord.com/channels/' in contact["body_html"]
    assert ">Accueil</a>" in contact["body_html"]
    command = '<a href="/aide/commandes-discord/#commande-signaler" class="command-link tooltip"'
    assert command in contact["body_html"]

    # The public site shows the same page, its commands' help on QuestMaster.
    site = api_client.get("/api/v1/public/rules/general/").get_json()
    assert [a["anchor"] for a in site["articles"]] == ["article-1", "article-2"]
    help_link = r'href="https?://[^"/]+/aide/commandes-discord/#commande-signaler"'
    assert re.search(help_link, site["articles"][1]["body_html"])
    assert api_client.get("/api/v1/public/rules/gm/").status_code == 404
    sitemap = api_client.get("/api/v1/public/sitemap/").get_json()["items"]
    assert sitemap[0]["path"] == "/reglement/"
    assert "/reglement/mj/" not in [item["path"] for item in sitemap]

    one = f"/api/v1/rule-articles/{article['id']}/"
    assert (
        client.patch(one, json={"title": "  "}, headers=headers).get_json()["details"]["field"]
        == "title"
    )
    assert (
        client.patch(one, json={"title": "Contact"}, headers=headers).get_json()["title"]
        == "Contact"
    )
    assert client.get(one, headers=headers).get_json()["summary"] == BODY["summary"]
    assert client.delete(one, headers=headers).status_code == 204
    assert client.get(DRAFT, headers=headers).get_json()["changes"] == 1  # the one removed


def test_unknown_document(editor):
    client, headers = editor
    assert client.get("/api/v1/rule-documents/other/", headers=headers).status_code == 404
    assert client.get("/api/v1/rules/other/").status_code == 404

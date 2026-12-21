"""The help centre's endpoints: /help/ (public) and its admin section (``help.manage``)."""

import pytest

from core.models import DiscordTask, HelpArticle, HelpUnansweredSearch
from core.services.permission import PermissionService
from core.services.setting import SettingsService
from tests.constants import TEST_REGULAR_USER_ID

ADMIN = "/api/v1/help-articles/"
BODY = {
    "title": "Un joueur ne vient pas, que faire ?",
    "summary": "Écrivez-lui d'abord, puis `/signaler` sans réponse.",
    "body_md": "Les admins décident de la suite. Le salon : <#123456789>.",
    "category": "Mener une partie",
    "audience": "gm",
    "wordings": ["lapin"],
    "published": True,
}


@pytest.fixture
def clean(db_session):
    for model in (HelpArticle, HelpUnansweredSearch, DiscordTask):
        db_session.query(model).delete()
    return db_session


@pytest.fixture
def editor(api_client, player_headers, clean):
    """A member holding ``help.manage`` alone."""
    PermissionService().grant("help.manage", "user", TEST_REGULAR_USER_ID)
    return api_client, player_headers


def test_admin_needs_help_manage(api_client, player_headers, clean):
    for url in (ADMIN, "/api/v1/help-settings/", "/api/v1/help-unanswered/"):
        assert api_client.get(url, headers=player_headers).status_code == 403


def test_write_read_search_and_delete(editor, api_client):
    client, headers = editor
    created = client.post(ADMIN, json=BODY, headers=headers)
    assert created.status_code == 201
    article = created.get_json()
    assert (article["slug"], article["source"]) == ("un-joueur-ne-vient-pas-que-faire", "faq")
    assert client.post(ADMIN, json=BODY, headers=headers).get_json()["code"] == "SLUG_TAKEN"

    index = api_client.get("/api/v1/help/").get_json()  # public
    assert [a["slug"] for a in index["articles"]] == [article["slug"]]
    assert index["featured"] == []

    page = api_client.get(f"/api/v1/help/{article['slug']}/").get_json()
    assert "<code>/signaler</code>" in page["summary_html"]
    assert 'href="https://discord.com/channels/' in page["body_html"]
    assert page["related"] == []

    hits = api_client.get("/api/v1/help/search/?q=posé+un+lapin").get_json()
    assert [h["slug"] for h in hits] == [article["slug"]] and hits[0]["rank"] > 0

    one = f"{ADMIN}{article['id']}/"
    changed = client.patch(one, json={"published": False, "featured": True}, headers=headers)
    assert changed.get_json()["published"] is False
    assert api_client.get(f"/api/v1/help/{article['slug']}/").status_code == 404
    tried = client.get("/api/v1/help-settings/try/?q=lapin", headers=headers).get_json()
    assert [(h["id"], h["published"]) for h in tried] == [(article["id"], False)]

    assert client.delete(one, headers=headers).status_code == 204
    assert client.get(one, headers=headers).status_code == 404


def test_refusals_name_the_field(editor):
    client, headers = editor
    body = client.post(ADMIN, json={**BODY, "link_path": "https://ailleurs.fr"}, headers=headers)
    assert body.status_code == 400
    assert body.get_json()["details"]["field"] == "link_path"


def test_a_guide_article_keeps_its_text(editor, clean):
    client, headers = editor
    guide = HelpArticle(
        slug="g", source="guide", title="T", summary="S", category="C", published=True
    )
    clean.add(guide)
    clean.flush()
    refused = client.patch(f"{ADMIN}{guide.id}/", json={"title": "X"}, headers=headers)
    assert refused.get_json()["code"] == "HELP_GUIDE_READ_ONLY"
    kept = client.patch(f"{ADMIN}{guide.id}/", json={"extra_wordings": ["x"]}, headers=headers)
    assert kept.get_json()["extra_wordings"] == ["x"]
    assert client.delete(f"{ADMIN}{guide.id}/", headers=headers).status_code == 400


def test_order(editor):
    client, headers = editor
    first = client.post(ADMIN, json=BODY, headers=headers).get_json()
    second = client.post(ADMIN, json={**BODY, "title": "Autre"}, headers=headers).get_json()
    ordered = client.put(
        f"{ADMIN}order/", json={"ids": [second["id"], first["id"]]}, headers=headers
    )
    assert [a["id"] for a in ordered.get_json()] == [second["id"], first["id"]]
    assert client.put(f"{ADMIN}order/", json={"ids": [1]}, headers=headers).status_code == 400


def test_settings(editor):
    client, headers = editor
    saved = client.put("/api/v1/help-settings/", json={"synonyms": "MJ, meneur"}, headers=headers)
    assert saved.get_json() == {"synonyms": "MJ, meneur"}
    assert client.get("/api/v1/help-settings/", headers=headers).get_json() == saved.get_json()


def test_unanswered_searches_are_recorded_only_when_asked(editor, api_client):
    client, headers = editor
    api_client.get("/api/v1/help/search/?q=dragons")
    api_client.get("/api/v1/help/search/?q=dragons+volants&record=1")
    rows = client.get("/api/v1/help-unanswered/", headers=headers).get_json()
    assert [(r["query"], r["count"]) for r in rows] == [("dragons volants", 1)]
    forgotten = client.delete(f"/api/v1/help-unanswered/{rows[0]['id']}/", headers=headers)
    assert forgotten.status_code == 204
    assert client.get("/api/v1/help-unanswered/", headers=headers).get_json() == []


def test_feedback(editor, api_client):
    client, headers = editor
    article = client.post(ADMIN, json=BODY, headers=headers).get_json()
    url = f"/api/v1/help/{article['slug']}/feedback/"
    assert api_client.post(url, json={"helpful": False}).status_code == 204
    assert api_client.post(url, json={}).status_code == 400
    assert (
        api_client.post("/api/v1/help/inconnu/feedback/", json={"helpful": True}).status_code
        == 404
    )
    assert client.get(f"{ADMIN}{article['id']}/", headers=headers).get_json()["unhelpful"] == 1


def test_the_admins_guide_is_read_by_the_admins_alone(admin_api, api_client, player_headers):
    client, admin_headers = admin_api
    body = {**BODY, "title": "Tenir la todo", "audience": "admin", "wordings": []}
    slug = client.post(ADMIN, json=body, headers=admin_headers).get_json()["slug"]

    for headers in ({}, player_headers):
        assert slug not in [
            a["slug"]
            for a in api_client.get("/api/v1/help/", headers=headers).get_json()["articles"]
        ]
        assert api_client.get(f"/api/v1/help/{slug}/", headers=headers).status_code == 404
        hits = api_client.get("/api/v1/help/search/?q=todo", headers=headers).get_json()
        assert slug not in [h["slug"] for h in hits]
        found = api_client.get("/api/v1/search/?q=todo", headers=headers).get_json()["help"]
        assert slug not in [h["slug"] for h in found]

    index = client.get("/api/v1/help/", headers=admin_headers).get_json()
    assert slug in [a["slug"] for a in index["articles"]]
    assert client.get(f"/api/v1/help/{slug}/", headers=admin_headers).status_code == 200
    hits = client.get("/api/v1/help/search/?q=todo", headers=admin_headers).get_json()
    assert slug in [h["slug"] for h in hits]


def test_the_index_says_how_members_get_the_gm_role(api_client, clean):
    SettingsService().update(operational={"gm_role_mode": "request"})
    assert api_client.get("/api/v1/help/").get_json()["gm_role_mode"] == "request"


def test_bulk_publishes_and_puts_forward(editor):
    client, headers = editor
    ids = [
        client.post(
            ADMIN, json={**BODY, "title": t, "published": False}, headers=headers
        ).get_json()["id"]
        for t in ("Première question", "Deuxième question")
    ]
    answer = client.post(
        f"{ADMIN}bulk/", json={"ids": ids, "published": True, "featured": True}, headers=headers
    )
    assert answer.status_code == 200
    assert all(a["published"] and a["featured"] for a in answer.get_json() if a["id"] in ids)
    refused = client.post(f"{ADMIN}bulk/", json={"ids": ids}, headers=headers)
    assert refused.status_code == 400


def test_bulk_needs_help_manage(api_client, player_headers, clean):
    answer = api_client.post(
        f"{ADMIN}bulk/", json={"ids": [1], "published": True}, headers=player_headers
    )
    assert answer.status_code == 403

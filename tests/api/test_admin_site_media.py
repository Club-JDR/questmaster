"""Tests for the public site CMS and media library endpoints."""

import os
from io import BytesIO
from unittest.mock import patch

import pytest
from PIL import Image

from core.models import AppSetting, Media, Page, Post, Redirect, Vtt
from core.services.media import MediaService
from core.services.permission import PermissionService
from tests.constants import TEST_REGULAR_USER_ID
from tests.factories import MediaFactory, PageFactory, PostFactory, RedirectFactory, VttFactory


@pytest.fixture
def editor_headers(player_headers):
    """A member holding ``site.edit`` but not ``site.publish``."""
    PermissionService().grant("site.edit", "user", TEST_REGULAR_USER_ID)
    return player_headers


@pytest.fixture
def media_root(tmp_path):
    with patch("qm.api.media.media_service", MediaService(root=tmp_path)):
        yield tmp_path


def _png(size=(800, 400)):
    buffer = BytesIO()
    Image.new("RGB", size, (200, 30, 90)).save(buffer, "PNG")
    return buffer.getvalue()


class TestPages:
    def test_create_get_update_delete(self, admin_api, db_session):
        client, headers = admin_api
        created = client.post(
            "/api/v1/site/pages/",
            json={"title": "Nous rejoindre API", "status": "published", "show_in_menu": True},
            headers=headers,
        )
        assert created.status_code == 201
        page = created.get_json()
        assert page["slug"] == "nous-rejoindre-api"
        assert page["path"] == "/nous-rejoindre-api/"
        assert page["status"] == "published"
        assert page["public_url"].endswith("/nous-rejoindre-api/")
        assert "/apercu/" in page["preview_url"]

        renamed = client.put(
            f"/api/v1/site/pages/{page['id']}/",
            json={"title": "Adhérer API", "slug": "adherer-api", "status": "published"},
            headers=headers,
        )
        assert renamed.status_code == 200
        assert renamed.get_json()["path"] == "/adherer-api/"
        redirect = db_session.query(Redirect).filter_by(source_path="/nous-rejoindre-api/").one()
        assert redirect.target_url == "/adherer-api/"

        fetched = client.get(f"/api/v1/site/pages/{page['id']}/", headers=headers)
        assert fetched.get_json()["title"] == "Adhérer API"

        deleted = client.delete(f"/api/v1/site/pages/{page['id']}/", headers=headers)
        assert deleted.status_code == 204
        assert db_session.get(Page, page["id"]) is None

    def test_list_and_parent_choices(self, admin_api, db_session):
        client, headers = admin_api
        parent = PageFactory(db_session, title="Parent unique API")
        child = PageFactory(db_session, parent_id=parent.id)
        listed = client.get("/api/v1/site/pages/?search=Parent unique API", headers=headers)
        assert [p["id"] for p in listed.get_json()["items"]] == [parent.id]
        assert listed.get_json()["items"][0]["has_children"] is True

        choices = client.get(
            f"/api/v1/site/pages/parent-choices/?exclude={parent.id}", headers=headers
        ).get_json()
        ids = {p["id"] for p in choices}
        assert parent.id not in ids
        assert child.id not in ids

    def test_slug_taken(self, admin_api, db_session):
        client, headers = admin_api
        existing = PageFactory(db_session)
        response = client.post(
            "/api/v1/site/pages/", json={"title": "x", "slug": existing.slug}, headers=headers
        )
        assert response.status_code == 400
        assert response.get_json()["code"] == "SLUG_TAKEN"

    def test_delete_with_children_refused(self, admin_api, db_session):
        client, headers = admin_api
        parent = PageFactory(db_session)
        PageFactory(db_session, parent_id=parent.id)
        response = client.delete(f"/api/v1/site/pages/{parent.id}/", headers=headers)
        assert response.status_code == 400
        assert response.get_json()["code"] == "HAS_CHILDREN"

    def test_title_required(self, admin_api):
        client, headers = admin_api
        response = client.post("/api/v1/site/pages/", json={"title": " "}, headers=headers)
        assert response.status_code == 400


class TestPublishRight:
    def test_editor_cannot_publish(self, api_client, editor_headers):
        response = api_client.post(
            "/api/v1/site/pages/",
            json={"title": "Brouillon forcé API", "status": "published"},
            headers=editor_headers,
        )
        assert response.status_code == 201
        assert response.get_json()["status"] == "draft"
        assert response.get_json()["public_url"] is None

    def test_editor_cannot_delete(self, api_client, editor_headers, db_session):
        post = PostFactory(db_session)
        response = api_client.delete(f"/api/v1/site/posts/{post.id}/", headers=editor_headers)
        assert response.status_code == 403
        assert response.get_json()["details"]["permission"] == "site.publish"

    @pytest.mark.parametrize("kind", ["pages", "posts"])
    def test_editor_changes_drafts_not_what_is_online(
        self, api_client, editor_headers, db_session, kind
    ):
        factory = PageFactory if kind == "pages" else PostFactory
        draft = factory(db_session, body_md="avant")
        online = factory(db_session, body_md="avant", status="published")
        db_session.commit()
        body = {"title": "Modifié", "body_md": "après"}

        saved = api_client.put(
            f"/api/v1/site/{kind}/{draft.id}/", json=body, headers=editor_headers
        )
        refused = api_client.put(
            f"/api/v1/site/{kind}/{online.id}/", json=body, headers=editor_headers
        )

        assert saved.status_code == 200
        assert (refused.status_code, refused.get_json()["code"]) == (403, "PUBLISH_REQUIRED")
        db_session.refresh(online)
        assert online.body_md == "avant"

    def test_editor_cannot_change_redirects(self, api_client, editor_headers, db_session):
        redirect = RedirectFactory(db_session)
        db_session.commit()
        created = api_client.post(
            "/api/v1/site/redirects/",
            json={"source_path": "/ancien-api/", "target_url": "https://example.com/"},
            headers=editor_headers,
        )
        deleted = api_client.delete(
            f"/api/v1/site/redirects/{redirect.id}/", headers=editor_headers
        )
        listed = api_client.get("/api/v1/site/redirects/", headers=editor_headers)
        assert created.status_code == deleted.status_code == 403
        assert created.get_json()["details"]["permission"] == "site.publish"
        assert listed.status_code == 200

    def test_member_without_grant(self, api_client, player_headers):
        response = api_client.get("/api/v1/site/pages/", headers=player_headers)
        assert response.status_code == 403


class TestPosts:
    def test_publish_dates_it_and_scheduling(self, admin_api, db_session):
        client, headers = admin_api
        published = client.post(
            "/api/v1/site/posts/",
            json={"title": "Article API daté", "status": "published"},
            headers=headers,
        ).get_json()
        assert published["published_at"] is not None
        assert published["path"] == f"/actualites/{published['slug']}/"

        scheduled = client.put(
            f"/api/v1/site/posts/{published['id']}/",
            json={
                "title": "Article API daté",
                "status": "published",
                "published_at": "2030-01-01T10:00:00",
            },
            headers=headers,
        ).get_json()
        assert scheduled["published_at"].startswith("2030-01-01T09:00:00")

    def test_list_get_delete(self, admin_api, db_session):
        client, headers = admin_api
        post = PostFactory(db_session, title="Article unique liste API")
        listed = client.get("/api/v1/site/posts/?search=unique liste API", headers=headers)
        assert [p["id"] for p in listed.get_json()["items"]] == [post.id]
        assert listed.get_json()["items"][0]["author"] == (
            post.author.to_public_dict() if post.author else None
        )
        assert client.get(f"/api/v1/site/posts/{post.id}/", headers=headers).status_code == 200
        assert client.delete(f"/api/v1/site/posts/{post.id}/", headers=headers).status_code == 204
        assert db_session.get(Post, post.id) is None

    def test_unknown_cover_media(self, admin_api):
        client, headers = admin_api
        response = client.post(
            "/api/v1/site/posts/",
            json={"title": "Couverture absente", "cover_media_id": 999999999},
            headers=headers,
        )
        assert response.status_code == 400
        assert response.get_json()["details"]["field"] == "cover_media_id"


class TestHomeTexts:
    URL = "/api/v1/site/home/"

    @pytest.fixture(autouse=True)
    def clean_texts(self, db_session):
        db_session.query(AppSetting).delete()
        db_session.commit()
        yield
        db_session.query(AppSetting).delete()
        db_session.commit()

    def test_read_and_change(self, admin_api):
        client, headers = admin_api
        before = client.get(self.URL, headers=headers).get_json()
        changed = client.patch(self.URL, json={"club_title": "Nous"}, headers=headers)
        assert changed.status_code == 200
        assert changed.get_json() == {**before, "club_title": "Nous"}

    def test_invalid(self, admin_api):
        client, headers = admin_api
        response = client.patch(self.URL, json={"donation_url": "http://x.fr"}, headers=headers)
        assert response.status_code == 400
        assert response.get_json()["details"]["field"] == "donation_url"

    def test_preview_opens_the_unsaved_page_to_anyone(self, api_client, admin_api, test_app):
        client, headers = admin_api
        body = {"club_title": "Pas encore", "donation_url": "https://www.helloasso.com/don"}
        created = client.post(f"{self.URL}preview/", json=body, headers=headers)
        assert created.status_code == 201
        prefix = f"{test_app.config['SITE_BASE_URL']}/apercu/accueil/"
        url = created.get_json()["preview_url"]
        assert url.startswith(prefix)

        preview = api_client.get(f"/api/v1/public/home/preview/{url.removeprefix(prefix)}")
        assert preview.status_code == 200
        assert preview.headers["Cache-Control"] == "no-store"
        assert preview.get_json()["texts"]["club_title"] == "Pas encore"
        assert preview.get_json()["texts"]["donation_url"] == body["donation_url"]
        assert client.get(self.URL, headers=headers).get_json()["club_title"] != "Pas encore"
        assert api_client.get("/api/v1/public/home/preview/unknown/").status_code == 404

    def test_changing_needs_the_publish_right(self, api_client, editor_headers):
        preview = api_client.post(f"{self.URL}preview/", json={}, headers=editor_headers)
        assert preview.status_code == 403
        assert api_client.get(self.URL, headers=editor_headers).status_code == 200
        response = api_client.patch(self.URL, json={"club_title": "x"}, headers=editor_headers)
        assert response.status_code == 403

    def test_reading_needs_the_edit_right(self, api_client, player_headers):
        assert api_client.get(self.URL, headers=player_headers).status_code == 403


class TestRedirects:
    def test_create_list_delete(self, admin_api, db_session):
        client, headers = admin_api
        created = client.post(
            "/api/v1/site/redirects/",
            json={"source_path": "https://club-jdr.fr/vieux-api/", "target_url": "/actualites/"},
            headers=headers,
        )
        assert created.status_code == 201
        body = created.get_json()
        assert body["source_path"] == "/vieux-api/"
        assert body["status_code"] == 301

        taken = client.post(
            "/api/v1/site/redirects/",
            json={"source_path": "/vieux-api/", "target_url": "/"},
            headers=headers,
        )
        assert taken.get_json()["code"] == "TAKEN"

        listed = client.get("/api/v1/site/redirects/?search=vieux-api", headers=headers)
        assert [r["id"] for r in listed.get_json()["items"]] == [body["id"]]

        deleted = client.delete(f"/api/v1/site/redirects/{body['id']}/", headers=headers)
        assert deleted.status_code == 204

    @pytest.mark.parametrize(
        "payload",
        [
            {"source_path": "pas-un-chemin", "target_url": "/"},
            {"source_path": "/a/", "target_url": "/a/"},
            {"source_path": "/a/", "target_url": "/b/", "status_code": 307},
        ],
    )
    def test_invalid(self, admin_api, payload):
        client, headers = admin_api
        response = client.post("/api/v1/site/redirects/", json=payload, headers=headers)
        assert response.status_code == 400

    def test_delete_missing(self, admin_api, db_session):
        client, headers = admin_api
        redirect = RedirectFactory(db_session)
        client.delete(f"/api/v1/site/redirects/{redirect.id}/", headers=headers)
        response = client.delete(f"/api/v1/site/redirects/{redirect.id}/", headers=headers)
        assert response.status_code == 404


class TestMedia:
    def test_upload_get_describe_delete(self, admin_api, db_session, media_root):
        client, headers = admin_api
        uploaded = client.post(
            "/api/v1/media/",
            data={"file": (BytesIO(_png()), "affiche.png"), "alt_text": "Affiche"},
            content_type="multipart/form-data",
            headers=headers,
        )
        assert uploaded.status_code == 201
        media = uploaded.get_json()
        assert media["mime"] == "image/webp"
        assert media["url"].endswith(media["path"])
        assert "320w" in media["srcset"]
        assert (media_root / media["path"]).exists()

        detail = client.get(f"/api/v1/media/{media['id']}/", headers=headers).get_json()
        assert detail["references"] == 0

        described = client.patch(
            f"/api/v1/media/{media['id']}/", json={"is_decorative": True}, headers=headers
        )
        assert described.status_code == 200
        assert described.get_json()["alt_text"] is None

        deleted = client.delete(f"/api/v1/media/{media['id']}/", headers=headers)
        assert deleted.status_code == 204
        assert db_session.get(Media, media["id"]) is None
        assert not (media_root / media["path"]).exists()

    def test_upload_above_the_global_body_limit(self, admin_api, db_session, media_root):
        """The API upload gets the media limit, not the 1 MB global one."""
        client, headers = admin_api
        noise = Image.frombytes("RGB", (700, 700), os.urandom(700 * 700 * 3))
        buffer = BytesIO()
        noise.save(buffer, "PNG")
        assert len(buffer.getvalue()) > 1024 * 1024
        response = client.post(
            "/api/v1/media/",
            data={"file": (BytesIO(buffer.getvalue()), "bruit.png"), "alt_text": "Bruit"},
            content_type="multipart/form-data",
            headers=headers,
        )
        assert response.status_code == 201

    def test_upload_requires_file(self, admin_api, media_root):
        client, headers = admin_api
        response = client.post(
            "/api/v1/media/", data={}, content_type="multipart/form-data", headers=headers
        )
        assert response.status_code == 400
        assert response.get_json()["details"]["field"] == "file"

    def test_informative_image_needs_alt_text(self, admin_api, media_root):
        client, headers = admin_api
        response = client.post(
            "/api/v1/media/",
            data={"file": (BytesIO(_png()), "sans-alt.png")},
            content_type="multipart/form-data",
            headers=headers,
        )
        assert response.status_code == 400
        assert response.get_json()["details"]["field"] == "alt_text"

    def test_list(self, admin_api, db_session):
        client, headers = admin_api
        media = MediaFactory(db_session, original_name="liste-unique-api.png")
        body = client.get("/api/v1/media/?search=liste-unique-api", headers=headers).get_json()
        assert [m["id"] for m in body["items"]] == [media.id]
        assert body["max_upload_bytes"] > 0

    def test_delete_in_use(self, admin_api, db_session):
        client, headers = admin_api
        media = MediaFactory(db_session)
        PageFactory(db_session, og_image_media_id=media.id)
        response = client.delete(f"/api/v1/media/{media.id}/", headers=headers)
        assert response.status_code == 409
        assert response.get_json()["code"] == "RESOURCE_IN_USE"

    def test_requires_permission(self, api_client, player_headers):
        assert api_client.get("/api/v1/media/", headers=player_headers).status_code == 403


class TestImageChoices:
    """``GET /media/images/``: the admin forms' media picker."""

    def test_lists_images_with_a_thumbnail(self, admin_api, db_session):
        client, headers = admin_api
        image = MediaFactory(db_session, original_name="picker-api.png")
        document = MediaFactory(db_session, kind="document", mime="application/pdf")

        choices = client.get("/api/v1/media/images/", headers=headers).get_json()

        mine = next(c for c in choices if c["id"] == image.id)
        assert mine["original_name"] == "picker-api.png"
        assert mine["thumbnail_url"].startswith("http")
        assert document.id not in [c["id"] for c in choices]

    @pytest.mark.parametrize("permission", ["system.manage", "vtt.manage", "site.edit"])
    def test_open_to_the_sections_that_pick_an_image(self, api_client, player_headers, permission):
        PermissionService().grant(permission, "user", TEST_REGULAR_USER_ID)
        response = api_client.get("/api/v1/media/images/", headers=player_headers)
        assert response.status_code == 200

    def test_refused_without_any_of_them(self, api_client, player_headers):
        PermissionService().grant("app_log.view", "user", TEST_REGULAR_USER_ID)
        response = api_client.get("/api/v1/media/images/", headers=player_headers)
        assert response.status_code == 403
        assert response.get_json()["code"] == "PERMISSION_REQUIRED"

    def test_any_of_gate_rejects_unknown_keys(self):
        from qm.api.auth import api_any_permission_required

        with pytest.raises(ValueError):
            api_any_permission_required("system.manage", "no.such.permission")
        with pytest.raises(ValueError):
            api_any_permission_required()


def test_vtt_icon_from_media_library(admin_api, db_session):
    """Picking a library image sets the VTT's icon to that image's URL."""
    client, headers = admin_api
    media = MediaFactory(db_session)
    vtt = VttFactory(db_session)

    response = client.patch(
        f"/api/v1/vtts/{vtt.id}/", json={"icon_media_id": media.id}, headers=headers
    )

    assert response.status_code == 200
    stored = db_session.get(Vtt, vtt.id)
    assert stored.icon_media_id == media.id
    assert stored.icon.startswith("http") and stored.icon.endswith(media.path)


class TestSeoCheck:
    def test_names_the_contents_sharing_a_value(self, admin_api, db_session):
        client, headers = admin_api
        post = PostFactory(db_session, focus_keyphrase="Murder party API")
        response = client.get(
            "/api/v1/site/seo-check/?kind=page&title=Autre&focus_keyphrase=murder+party+api",
            headers=headers,
        )
        assert response.status_code == 200
        body = response.get_json()
        assert body["slug"] == [] and body["seo_title"] == []
        assert {
            "kind": "post",
            "id": post.id,
            "title": post.title,
            "path": f"/actualites/{post.slug}/",
        } in body["focus_keyphrase"]

    def test_unknown_kind(self, admin_api):
        client, headers = admin_api
        response = client.get("/api/v1/site/seo-check/?kind=menu&title=x", headers=headers)
        assert response.status_code == 400

    def test_requires_site_edit(self, api_client, player_headers):
        response = api_client.get("/api/v1/site/seo-check/?kind=page", headers=player_headers)
        assert response.status_code == 403

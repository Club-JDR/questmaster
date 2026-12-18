"""Tests for the public site's read-only API (``/api/v1/public/``), anonymous."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

import pytest

from core.models import MembershipTier
from core.services.content import ContentService
from core.services.home_content import HomeContentService
from core.services.showcase import ShowcaseService
from core.utils.preview import make_preview_token
from tests.factories import (
    GameFactory,
    GameSessionFactory,
    MediaFactory,
    PageFactory,
    PostFactory,
    RedirectFactory,
)

BASE = "/api/v1/public"


@pytest.fixture(autouse=True)
def fresh_cache():
    """Menu, sitemap and redirections are cached in the shared Redis."""
    ContentService.clear_cache()
    yield
    ContentService.clear_cache()


@pytest.fixture(autouse=True)
def no_discord():
    """The invite link is fixed, whatever the settings."""
    with patch(
        "qm.api.public_site.showcase_service.get_discord_url",
        return_value="https://discord.com/invite/club-jdr",
    ):
        yield


def _uid() -> str:
    return uuid4().hex[:8]


def _published_post(db_session, **overrides):
    """A visible post, newer than the content already in the database."""
    published_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    return PostFactory(db_session, status="published", published_at=published_at, **overrides)


class TestLayout:
    def test_menu_discord_and_questmaster_links(self, api_client, db_session, test_app):
        uid = _uid()
        parent = PageFactory(
            db_session, slug=f"jeux-{uid}", title="Jeux", status="published", show_in_menu=True
        )
        PageFactory(
            db_session,
            slug="dnd",
            title="Donjons & Dragons",
            menu_label="D&D 5e",
            parent_id=parent.id,
            status="published",
            show_in_menu=True,
        )
        draft = PageFactory(db_session, status="draft", show_in_menu=True)

        response = api_client.get(f"{BASE}/layout/")

        assert response.status_code == 200
        data = response.get_json()
        assert {
            "path": f"/jeux-{uid}/",
            "label": "Jeux",
            "children": [{"path": f"/jeux-{uid}/dnd/", "label": "D&D 5e"}],
        } in data["menu"]
        assert all(item["path"] != draft.path for item in data["menu"])
        assert data["discord_url"] == "https://discord.com/invite/club-jdr"
        assert data["questmaster_url"] == test_app.config["QUESTMASTER_BASE_URL"].rstrip("/")
        assert data["membership"] is None  # no HelloAsso credentials in the tests

    @pytest.mark.parametrize("url", ["https://www.helloasso.com/don", None])
    def test_layout_gives_the_donation_link(self, api_client, url):
        with patch("qm.api.public_site.home_content_service.get_donation_url", return_value=url):
            data = api_client.get(f"{BASE}/layout/").get_json()

        assert data["donation_url"] == url

    def test_layout_advertises_the_open_season(self, api_client, test_app):
        tier = MembershipTier(season=2099, label="Adhésion", price_cents=1500)
        with patch("qm.api.public_site.membership_service.current_offer", return_value=tier):
            data = api_client.get(f"{BASE}/layout/").get_json()

        base = test_app.config["QUESTMASTER_BASE_URL"].rstrip("/")
        membership = data["membership"]
        assert membership.pop("text_html").startswith("<p>Adhérer, c’est aussi")
        assert membership == {
            "season": 2099,
            "label": "Adhésion",
            "price_cents": 1500,
            "join_url": f"{base}/adherer/",
        }

    def test_layout_fills_the_tiers_site_text(self, api_client):
        tier = MembershipTier(
            season=2099,
            label="Adhésion",
            price_cents=1550,
            site_text="Saison {saison} : **{prix}**.\n\n<script>x</script>",
        )
        with patch("qm.api.public_site.membership_service.current_offer", return_value=tier):
            data = api_client.get(f"{BASE}/layout/").get_json()

        html = data["membership"]["text_html"]
        assert "<p>Saison 2099 : <strong>15,50&nbsp;€</strong>.</p>" in html
        assert "<script>" not in html


class TestCacheVersion:
    def test_changes_when_the_site_is_purged(self, api_client):
        first = api_client.get(f"{BASE}/cache-version/")
        assert first.status_code == 200
        assert first.headers["Cache-Control"] == "no-store"
        version = first.get_json()["version"]
        assert api_client.get(f"{BASE}/cache-version/").get_json()["version"] == version

        ShowcaseService.purge_site_pages()

        assert api_client.get(f"{BASE}/cache-version/").get_json()["version"] != version


class TestHome:
    def test_texts_are_rendered_and_sanitized(self, api_client):
        home = {
            **HomeContentService().get(),
            "hero_title": "Jouez <b> *ensemble*",
            "pillar_2_text": "Une **table**.\n\n<script>x</script>",
        }
        with patch("qm.api.public_site.home_content_service.get", return_value=home):
            texts = api_client.get(f"{BASE}/home/").get_json()["texts"]

        assert texts["hero_title_html"] == "Jouez &lt;b&gt; <em>ensemble</em>"
        assert len(texts["pillars"]) == 3
        assert texts["pillars"][1]["title"] == home["pillar_2_title"]
        assert "<p>Une <strong>table</strong>.</p>" in texts["pillars"][1]["html"]
        assert "<script>" not in texts["pillars"][1]["html"]
        assert texts["association_title"] == home["association_title"]

    def test_figures_games_and_posts(self, api_client, db_session):
        game = GameFactory(
            db_session,
            status="open",
            party_size=5,
            type="campaign",
            img="https://i.imgur.com/a.webp",
        )
        game_session = GameSessionFactory(db_session, game_id=game.id)
        post = _published_post(db_session)
        figures = {
            "players": 10,
            "gms": 2,
            "open_games": 1,
            "games_total": 3,
            "systems": 4,
            "members": 5,
        }
        events = [{"id": 3, "name": "Halloween", "emoji": None, "color": None, "open_games": 1}]

        with (
            patch("qm.api.public_site.showcase_service.get_key_figures", return_value=figures),
            patch("qm.api.public_site.showcase_service.list_upcoming_games", return_value=[game]),
            patch(
                "qm.api.public_site.showcase_service.list_upcoming_sessions",
                return_value=[game_session],
            ),
            patch("qm.api.public_site.showcase_service.list_running_events", return_value=events),
        ):
            data = api_client.get(f"{BASE}/home/").get_json()

        assert data["figures"] == figures
        assert data["events"] == events
        assert data["games"] == [
            {
                "slug": game.slug,
                "name": game.name,
                "type": "campaign",
                "date": game.date.isoformat(),
                "img": "https://i.imgur.com/a.webp",
                "system": game.system.name,
                "gm": game.gm.name,
                "party_size": 5,
                "player_count": 0,
                "party_selection": False,
            }
        ]
        assert data["sessions"] == [
            {
                "slug": game.slug,
                "name": game.name,
                "type": "campaign",
                "status": "open",
                "start": game_session.start.isoformat(),
                "img": "https://i.imgur.com/a.webp",
                "system": game.system.name,
                "gm": game.gm.name,
                "party_size": 5,
                "player_count": 0,
                "party_selection": False,
            }
        ]
        assert post.slug in [p["slug"] for p in data["posts"]]


class TestPosts:
    def test_lists_only_visible_posts(self, api_client, db_session):
        visible = _published_post(db_session)
        draft = PostFactory(db_session, status="draft")
        scheduled = PostFactory(
            db_session,
            status="published",
            published_at=datetime.now(timezone.utc) + timedelta(days=3),
        )

        slugs = [p["slug"] for p in api_client.get(f"{BASE}/posts/").get_json()["items"]]

        assert visible.slug in slugs
        assert draft.slug not in slugs
        assert scheduled.slug not in slugs

    def test_lists_twelve_a_page_newest_first(self, api_client, db_session):
        newest = [_published_post(db_session, title=f"Article {n}") for n in range(13)][::-1]

        first = api_client.get(f"{BASE}/posts/").get_json()
        second = api_client.get(f"{BASE}/posts/?page=2").get_json()

        assert (first["page"], first["per_page"]) == (1, 12)
        assert first["pages"] == -(-first["total"] // 12) >= 2
        assert [p["slug"] for p in first["items"]] == [p.slug for p in newest[:12]]
        assert second["items"][0]["slug"] == newest[12].slug

    def test_a_page_past_the_last_one_is_not_found(self, api_client, db_session):
        _published_post(db_session)
        pages = api_client.get(f"{BASE}/posts/").get_json()["pages"]

        assert api_client.get(f"{BASE}/posts/?page={pages + 1}").status_code == 404
        assert api_client.get(f"{BASE}/posts/?page=abc").get_json()["page"] == 1
        assert api_client.get(f"{BASE}/posts/?page=-3").get_json()["page"] == 1

    def test_post_with_rendered_body_cover_and_seo_fallbacks(self, api_client, db_session):
        cover = MediaFactory(db_session, width=1600, height=900, alt_text="Une table")
        post = _published_post(
            db_session,
            body_md="## Ordre du jour\n\n<script>x</script>Texte.",
            cover_media_id=cover.id,
        )
        other = _published_post(db_session)

        response = api_client.get(f"{BASE}/posts/{post.slug}/")

        assert response.status_code == 200
        data = response.get_json()
        assert data["path"] == f"/actualites/{post.slug}/"
        assert "<h2>Ordre du jour</h2>" in data["body_html"]
        assert "<script>" not in data["body_html"]
        assert data["cover"]["alt"] == "Une table"
        assert data["cover"]["src"].endswith("-1280.webp")
        assert data["cover"]["src_card"].endswith("-640.webp")
        # Sharing falls back to the cover, the description to the excerpt.
        assert data["seo"]["image"] == data["cover"]
        assert data["seo"]["description"] == post.excerpt
        assert data["seo"]["title"] == post.title
        assert other.slug in [p["slug"] for p in data["related"]]
        assert post.slug not in [p["slug"] for p in data["related"]]

    def test_decorative_cover_has_empty_alt(self, api_client, db_session):
        cover = MediaFactory(db_session, alt_text=None, is_decorative=True)
        post = _published_post(db_session, cover_media_id=cover.id)

        data = api_client.get(f"{BASE}/posts/{post.slug}/").get_json()

        assert data["cover"]["alt"] == ""

    def test_draft_post_is_not_found(self, api_client, db_session):
        draft = PostFactory(db_session, status="draft")

        response = api_client.get(f"{BASE}/posts/{draft.slug}/")

        assert response.status_code == 404
        assert response.get_json()["code"] == "NOT_FOUND"


class TestPages:
    def test_page_with_table_of_contents(self, api_client, db_session):
        page = PageFactory(
            db_session,
            title="Foire aux questions",
            body_md="## Adhérer\n\nA\n\n## Jouer\n\nB\n\n## Contact\n\nC",
            meta_description="Toutes les réponses.",
            status="published",
        )

        data = api_client.get(f"{BASE}/pages/{page.slug}/").get_json()

        assert data["path"] == f"/{page.slug}/"
        assert data["parent"] is None
        assert [s["title"] for s in data["toc"]] == ["Adhérer", "Jouer", "Contact"]
        assert '<h2 id="adherer">Adhérer</h2>' in data["body_html"]
        assert data["seo"] == {
            "title": "Foire aux questions",
            "description": "Toutes les réponses.",
            "noindex": False,
            "image": None,
        }

    def test_a_draft_parent_stays_private(self, api_client, db_session):
        slug = f"secret-{_uid()}"
        parent = PageFactory(db_session, slug=slug, title="Secret", status="draft")
        PageFactory(db_session, slug="visible", parent_id=parent.id, status="published")

        response = api_client.get(f"{BASE}/pages/{slug}/visible/")

        assert response.status_code == 200
        assert response.get_json()["parent"] is None
        assert "Secret" not in response.get_data(as_text=True)

    def test_sub_page_and_parent_listing(self, api_client, db_session):
        slug = f"univers-{_uid()}"
        parent = PageFactory(
            db_session, slug=slug, title="Univers", body_md="  ", status="published"
        )
        long_text = "Un monde de légendes. " * 20
        PageFactory(
            db_session,
            slug="laelith",
            title="Laelith",
            body_md=f"**Laelith**, la cité. {long_text}",
            parent_id=parent.id,
            status="published",
        )
        PageFactory(db_session, slug="cache", parent_id=parent.id, status="draft")

        sub = api_client.get(f"{BASE}/pages/{slug}/laelith/").get_json()
        listing = api_client.get(f"{BASE}/pages/{slug}/").get_json()

        assert sub["parent"] == {"path": f"/{slug}/", "title": "Univers"}
        assert listing["body_html"] == ""
        assert listing["toc"] == []
        assert [s["path"] for s in listing["subpages"]] == [f"/{slug}/laelith/"]
        summary = listing["subpages"][0]["summary"]
        assert summary.startswith("Laelith, la cité. Un monde de légendes.")
        assert summary.endswith("...")
        assert len(summary) <= 160
        assert "<" not in summary

    def test_draft_page_is_not_found(self, api_client, db_session):
        page = PageFactory(db_session, status="draft")

        assert api_client.get(f"{BASE}/pages/{page.slug}/").status_code == 404


class TestPreview:
    def test_draft_page_from_a_signed_token(self, api_client, db_session, test_app):
        page = PageFactory(db_session, title="En chantier", status="draft")
        token = make_preview_token("page", page.id, test_app.config["SITE_PREVIEW_SECRET"])

        response = api_client.get(f"{BASE}/preview/{token}/")

        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        data = response.get_json()
        assert data["kind"] == "page"
        assert data["page"]["title"] == "En chantier"

    def test_unpublished_post(self, api_client, db_session, test_app):
        post = PostFactory(db_session, status="draft")
        token = make_preview_token("post", post.id, test_app.config["SITE_PREVIEW_SECRET"])

        data = api_client.get(f"{BASE}/preview/{token}/").get_json()

        assert data["kind"] == "post"
        assert data["post"]["published_at"] is None

    def test_forged_token(self, api_client, db_session):
        token = make_preview_token("page", 1, "not-the-secret")

        assert api_client.get(f"{BASE}/preview/{token}/").status_code == 404


class TestRedirect:
    def test_found_with_or_without_trailing_slash(self, api_client, db_session):
        source = f"/ancien-{_uid()}/"
        RedirectFactory(db_session, source_path=source, target_url="/actualites/", status_code=301)

        for path in (source, source.rstrip("/")):
            response = api_client.get(f"{BASE}/redirect/", query_string={"path": path})
            assert response.status_code == 200
            assert response.get_json() == {"target_url": "/actualites/", "status_code": 301}

    def test_unknown_path(self, api_client, db_session):
        response = api_client.get(
            f"{BASE}/redirect/", query_string={"path": f"/nulle-part-{_uid()}/"}
        )

        assert response.status_code == 404

    @pytest.mark.parametrize("path", ["", "blog/", "/" + "a" * 2048])
    def test_invalid_path(self, api_client, path):
        response = api_client.get(f"{BASE}/redirect/", query_string={"path": path})

        assert response.status_code == 400
        assert response.get_json()["code"] == "VALIDATION_ERROR"


class TestSitemap:
    def test_indexable_content_only(self, api_client, db_session):
        page = PageFactory(db_session, status="published")
        hidden = PageFactory(db_session, status="published", noindex=True)
        post = _published_post(db_session)

        paths = [e["path"] for e in api_client.get(f"{BASE}/sitemap/").get_json()["items"]]

        assert page.path in paths
        assert hidden.path not in paths
        assert f"/actualites/{post.slug}/" in paths

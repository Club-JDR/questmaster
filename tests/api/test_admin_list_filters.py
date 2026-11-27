"""The admin lists' filters (the search field's `clé:valeur`), read by the API.

Every test isolates its rows with a unique token: the suite runs on a database
other tests leave rows in.
"""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from core.models import DiscordTask
from tests.factories import (
    DiscordMessageFactory,
    GameEventFactory,
    GameFactory,
    PageFactory,
    PostFactory,
    SystemFactory,
    UserFactory,
)


def _token() -> str:
    return uuid4().hex[:10]


def _ids(client, headers, url: str) -> list:
    response = client.get(url, headers=headers)
    assert response.status_code == 200, response.get_json()
    return [item["id"] for item in response.get_json()["items"]]


class TestAdminGames:
    """``/admin/games/``: status, type, public, system, GM, badges."""

    def test_filters(self, admin_api, db_session, default_system):
        client, headers = admin_api
        token = _token()
        gm = UserFactory(db_session, name=f"MJ {token}")
        other_system = SystemFactory(db_session)
        draft = GameFactory(db_session, name=f"G {token} a", gm_id=gm.id, status="draft")
        archived = GameFactory(
            db_session,
            name=f"G {token} b",
            gm_id=gm.id,
            status="archived",
            type="campaign",
            trophies_awarded=True,
            system_id=other_system.id,
        )
        url = f"/api/v1/admin/games/?search={token}&per_page=100"
        assert set(_ids(client, headers, url)) == {draft.id, archived.id}
        assert _ids(client, headers, f"{url}&status=archived") == [archived.id]
        assert _ids(client, headers, f"{url}&status=draft&status=open") == [draft.id]
        assert _ids(client, headers, f"{url}&type=campaign") == [archived.id]
        assert _ids(client, headers, f"{url}&trophies=false") == [draft.id]
        assert _ids(client, headers, f"{url}&trophies=true") == [archived.id]
        assert _ids(client, headers, f"{url}&system_id={other_system.id}") == [archived.id]
        assert _ids(client, headers, f"{url}&restriction=18%2B") == []
        both = _ids(client, headers, f"/api/v1/admin/games/?gm={token}&per_page=100")
        assert set(both) == {draft.id, archived.id}

    @pytest.mark.parametrize("query", ["status=lost", "type=larp", "trophies=peut-etre"])
    def test_bad_filters(self, admin_api, query):
        client, headers = admin_api
        assert client.get(f"/api/v1/admin/games/?{query}", headers=headers).status_code == 400


class TestGameEvents:
    """``/game-events/``: action, user, game, period."""

    def test_filters(self, admin_api, db_session, default_system):
        client, headers = admin_api
        token = _token()
        actor = UserFactory(db_session, name=f"Acteur {token}")
        game = GameFactory(db_session, name=f"Annonce {token}", system_id=default_system.id)
        other = GameFactory(db_session, system_id=default_system.id)
        now = datetime.now(timezone.utc)
        old = GameEventFactory(
            db_session,
            game_id=game.id,
            action="register",
            user_id=actor.id,
            timestamp=now - timedelta(days=10),
        )
        recent = GameEventFactory(db_session, game_id=game.id, action="edit", timestamp=now)
        elsewhere = GameEventFactory(
            db_session, game_id=other.id, action="register", user_id=actor.id
        )

        url = "/api/v1/game-events/?per_page=100"
        assert set(_ids(client, headers, f"{url}&game={token}")) == {old.id, recent.id}
        assert set(_ids(client, headers, f"{url}&user={token}")) == {old.id, elsewhere.id}
        assert _ids(client, headers, f"{url}&game={token}&action=edit") == [recent.id]
        both = _ids(client, headers, f"{url}&game={token}&action=edit&action=register")
        assert set(both) == {old.id, recent.id}
        since = (now - timedelta(days=1)).replace(tzinfo=None).isoformat()  # UTC, no offset
        assert _ids(client, headers, f"{url}&game={token}&start={since}") == [recent.id]
        assert _ids(client, headers, f"{url}&game={token}&end={since}") == [old.id]

    @pytest.mark.parametrize("query", ["action=dance", "start=hier"])
    def test_bad_filters(self, admin_api, query):
        client, headers = admin_api
        assert client.get(f"/api/v1/game-events/?{query}", headers=headers).status_code == 400


class TestOutboxTasks:
    """``/discord/tasks/``: creation period and attempts, with the status."""

    def test_filters(self, admin_api, db_session):
        client, headers = admin_api
        long_ago = datetime(2001, 1, 1, tzinfo=timezone.utc)
        tasks = [
            DiscordTask(
                task_type="delete_role",
                payload={"role_id": "1"},
                status=status,
                attempts=attempts,
                created_at=long_ago + timedelta(hours=hours),
            )
            for status, attempts, hours in (("failed", 8, 0), ("failed", 2, 1), ("done", 5, 30))
        ]
        db_session.add_all(tasks)
        db_session.flush()
        many, few, done = tasks

        url = (
            "/api/v1/discord/tasks/?per_page=100&start=2001-01-01T00:00:00&end=2001-01-01T23:59:00"
        )
        assert set(_ids(client, headers, url)) == {many.id, few.id}
        assert _ids(client, headers, f"{url}&min_attempts=3") == [many.id]
        assert _ids(client, headers, f"{url}&max_attempts=2") == [few.id]
        assert _ids(client, headers, f"{url}&min_attempts=2&max_attempts=2") == [few.id]
        later = "/api/v1/discord/tasks/?per_page=100&start=2001-01-02T00:00:00&end=2001-01-03"
        assert _ids(client, headers, f"{later}&status=done") == [done.id]

    @pytest.mark.parametrize("query", ["min_attempts=-1", "max_attempts=beaucoup", "end=demain"])
    def test_bad_filters(self, admin_api, query):
        client, headers = admin_api
        assert client.get(f"/api/v1/discord/tasks/?{query}", headers=headers).status_code == 400


class TestDiscordMessages:
    """``/discord/messages/``: channel and parts (text, embeds, buttons)."""

    def test_filters(self, admin_api, db_session):
        client, headers = admin_api
        token = _token()
        channel = f"9{uuid4().int % 10**17:017d}"
        embed = DiscordMessageFactory(
            db_session, content=None, embeds=[{"title": f"Embed {token}"}], channel_id=channel
        )
        text = DiscordMessageFactory(
            db_session,
            content=f"Texte {token}",
            embeds=[],
            buttons=[{"label": "Voir", "url": "https://club-jdr.fr/"}],
        )
        url = f"/api/v1/discord/messages/?search={token}&per_page=100"
        assert set(_ids(client, headers, url)) == {embed.id, text.id}
        assert _ids(client, headers, f"{url}&channel_id={channel}") == [embed.id]
        assert _ids(client, headers, f"{url}&with=embeds") == [embed.id]
        assert _ids(client, headers, f"{url}&with=content&with=buttons") == [text.id]
        assert _ids(client, headers, f"{url}&without=buttons") == [embed.id]
        assert _ids(client, headers, f"{url}&with=embeds&without=embeds") == []

    def test_unknown_part(self, admin_api):
        client, headers = admin_api
        response = client.get("/api/v1/discord/messages/?with=images", headers=headers)
        assert response.status_code == 400


class TestSiteContent:
    """``/site/pages/`` (status, menu, SEO) and ``/site/posts/`` (status, author, SEO)."""

    def test_page_filters(self, admin_api, db_session):
        client, headers = admin_api
        token = _token()
        menu = PageFactory(
            db_session, title=f"P {token} a", show_in_menu=True, status="published", seo_score=90
        )
        hidden = PageFactory(db_session, title=f"P {token} b", seo_score=40)
        unscored = PageFactory(db_session, title=f"P {token} c")
        url = f"/api/v1/site/pages/?search={token}&per_page=100"
        assert set(_ids(client, headers, url)) == {menu.id, hidden.id, unscored.id}
        assert _ids(client, headers, f"{url}&in_menu=true") == [menu.id]
        assert set(_ids(client, headers, f"{url}&in_menu=false")) == {hidden.id, unscored.id}
        assert _ids(client, headers, f"{url}&status=published") == [menu.id]
        assert _ids(client, headers, f"{url}&max_seo=49") == [hidden.id]
        assert _ids(client, headers, f"{url}&min_seo=40&max_seo=90&status=draft") == [hidden.id]

    def test_post_filters(self, admin_api, db_session):
        client, headers = admin_api
        token = _token()
        author = UserFactory(db_session, name=f"Plume {token}")
        signed = PostFactory(db_session, title=f"A {token} a", author_id=author.id, seo_score=75)
        anonymous = PostFactory(db_session, title=f"A {token} b", seo_score=30)
        url = f"/api/v1/site/posts/?search={token}&per_page=100"
        assert set(_ids(client, headers, url)) == {signed.id, anonymous.id}
        assert _ids(client, headers, f"{url}&author=plume") == [signed.id]
        assert _ids(client, headers, f"{url}&min_seo=50") == [signed.id]
        assert _ids(client, headers, f"{url}&status=published") == []

    @pytest.mark.parametrize(
        "url",
        [
            "/api/v1/site/pages/?in_menu=parfois",
            "/api/v1/site/pages/?status=hidden",
            "/api/v1/site/posts/?min_seo=haut",
        ],
    )
    def test_bad_filters(self, admin_api, url):
        client, headers = admin_api
        assert client.get(url, headers=headers).status_code == 400

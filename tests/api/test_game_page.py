"""Tests for the game page endpoints: public read model, activity, report, notify, carry-over.

Against the real database through the real services; Discord lookups patched,
the inline Discord calls (report, notification) mocked on the service.
"""

from datetime import datetime
from unittest.mock import patch

import pytest

from core.exceptions import ValidationError
from core.models import DiscordTask, Todo
from core.services.discord_outbox import GM_SETUP_RETRY_COOLDOWN
from core.utils.timezone import now_utc
from tests.api.conftest import make_jwt_token
from tests.constants import TEST_ADMIN_USER_ID, TEST_GM_USER_ID, TEST_REGULAR_USER_ID
from tests.factories import GameEventFactory, GameFactory, GameSessionFactory, UserFactory

FAR_FUTURE = datetime(2031, 3, 1, 20, 0)
PAGE = "/api/v1/games/{}/page/"


def _viewing_as(app, member_id: str, admin) -> dict:
    """Headers of an admin's view-as session as ``member_id``."""
    token = make_jwt_token(app, member_id, act={"sub": admin.id, "name": admin.name})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def game(db_session, default_system, mock_discord_lookups):
    """An open one-shot run by the GM test user, with a channel and a Markdown description."""
    return GameFactory(
        db_session,
        gm_id=TEST_GM_USER_ID,
        system_id=default_system.id,
        status="open",
        channel="1180000000000000001",
        date=FAR_FUTURE,
        description="**Gras** <script>alert(1)</script>",
        open_to_viewers=True,
    )


@pytest.fixture
def with_player(db_session, game, regular_user):
    game.players.append(regular_user)
    db_session.commit()
    return game


class TestGamePage:
    def test_public_for_anonymous(self, api_client, game):
        response = api_client.get(PAGE.format(game.slug))

        assert response.status_code == 200
        data = response.get_json()
        assert data["slug"] == game.slug
        assert set(data["gm"]) == {"id", "name", "avatar"}
        assert data["channel_url"] is None
        assert data["viewers"] == []

    def test_markdown_is_rendered_and_sanitized(self, api_client, game):
        html = api_client.get(PAGE.format(game.slug)).get_json()["description_html"]

        assert "<strong>Gras</strong>" in html
        assert "<script>" not in html

    def test_players_are_public_users(self, api_client, with_player):
        data = api_client.get(PAGE.format(with_player.slug)).get_json()

        assert data["players"] == [
            {
                "id": TEST_REGULAR_USER_ID,
                "name": data["players"][0]["name"],
                "avatar": data["players"][0]["avatar"],
            }
        ]
        assert set(data["system_stats"]["players"]) == {TEST_REGULAR_USER_ID}
        assert set(data["system_stats"]["gm"]) == {"oneshots", "campaigns", "sessions"}

    def test_declared_experience_only_shown_and_to_members(
        self, api_client, auth_headers_gm, db_session, with_player, regular_user
    ):
        regular_user.experience, regular_user.experience_shown = 5, True
        db_session.commit()
        url = PAGE.format(with_player.slug)

        assert api_client.get(url).get_json()["declared_experience"] == {}
        member = api_client.get(url, headers=auth_headers_gm).get_json()
        assert member["declared_experience"] == {TEST_REGULAR_USER_ID: 5}

        regular_user.experience_shown = False
        db_session.commit()
        assert api_client.get(url, headers=auth_headers_gm).get_json()["declared_experience"] == {}

    def test_sessions_sorted_by_start(self, api_client, db_session, game):
        late = GameSessionFactory(
            db_session,
            game_id=game.id,
            start=datetime(2031, 3, 8, 20),
            end=datetime(2031, 3, 8, 23),
        )
        early = GameSessionFactory(
            db_session,
            game_id=game.id,
            start=datetime(2031, 3, 1, 20),
            end=datetime(2031, 3, 1, 23),
        )

        sessions = api_client.get(PAGE.format(game.slug)).get_json()["sessions"]

        assert [s["id"] for s in sessions] == [early.id, late.id]

    @patch("qm.api.game_page.settings_service")
    def test_channel_link_for_players(
        self, mock_settings, api_client, auth_headers_user, with_player
    ):
        mock_settings.get.return_value = "999"

        data = api_client.get(PAGE.format(with_player.slug), headers=auth_headers_user).get_json()

        assert data["channel_url"] == "https://discord.com/channels/999/1180000000000000001"

    @patch("qm.api.game_page.settings_service")
    def test_no_channel_link_for_other_members(
        self, mock_settings, api_client, auth_headers_user, game
    ):
        mock_settings.get.return_value = "999"

        data = api_client.get(PAGE.format(game.slug), headers=auth_headers_user).get_json()

        assert data["channel_url"] is None

    def test_draft_hidden_from_others(self, api_client, auth_headers_user, db_session, game):
        game.status = "draft"
        db_session.flush()

        assert api_client.get(PAGE.format(game.slug)).status_code == 404
        response = api_client.get(PAGE.format(game.slug), headers=auth_headers_user)
        assert response.status_code == 404

    def test_draft_visible_to_gm_and_admin(
        self, api_client, auth_headers_gm, auth_headers_admin, db_session, game
    ):
        game.status = "draft"
        db_session.flush()

        assert api_client.get(PAGE.format(game.slug), headers=auth_headers_gm).status_code == 200
        response = api_client.get(PAGE.format(game.slug), headers=auth_headers_admin)
        assert response.status_code == 200

    def test_unknown_game(self, api_client):
        assert api_client.get(PAGE.format("no-such-game")).status_code == 404


class TestDiscordRetry:
    @pytest.fixture
    def failed(self, db_session, game):
        db_session.add(
            DiscordTask(
                task_type="setup_game_resources",
                payload={"game_id": game.id},
                game_id=game.id,
                status="failed",
                completed_at=now_utc() - GM_SETUP_RETRY_COOLDOWN,
            )
        )
        db_session.commit()
        return game

    def _retry(self, api_client, game, headers):
        return api_client.post(f"/api/v1/games/{game.slug}/discord-setup/retry/", headers=headers)

    def test_told_to_the_gm_only(self, api_client, auth_headers_gm, auth_headers_user, failed):
        url = PAGE.format(failed.slug)
        mine = api_client.get(url, headers=auth_headers_gm).get_json()
        assert mine["discord_retry"]["remaining"] == 2
        for headers in ({}, auth_headers_user):
            data = api_client.get(url, headers=headers).get_json()
            assert (data["discord_sync"], data["discord_retry"]) == ("failed", None)

    def test_gm_retries_once(self, api_client, auth_headers_gm, failed):
        response = self._retry(api_client, failed, auth_headers_gm)
        assert response.status_code == 200
        assert response.get_json()["discord_sync"] == "pending"

        again = self._retry(api_client, failed, auth_headers_gm)
        assert (again.status_code, again.get_json()["code"]) == (400, "SETUP_NOT_FAILED")

    def test_others_refused(self, api_client, auth_headers_user, failed):
        assert self._retry(api_client, failed, auth_headers_user).status_code == 403
        assert self._retry(api_client, failed, {}).status_code == 403


class TestGameEvents:
    def test_gm_sees_activity_newest_first(self, api_client, auth_headers_gm, db_session, game):
        GameEventFactory(
            db_session, game_id=game.id, action="create", timestamp=datetime(2030, 1, 1)
        )
        GameEventFactory(
            db_session,
            game_id=game.id,
            action="register",
            timestamp=datetime(2030, 1, 2),
            user_id=TEST_REGULAR_USER_ID,
        )

        data = api_client.get(
            f"/api/v1/games/{game.slug}/events/", headers=auth_headers_gm
        ).get_json()

        assert [e["action"] for e in data] == ["register", "create"]
        assert set(data[0]["user"]) == {"id", "name", "avatar"}
        assert data[1]["user"] is None

    def test_other_members_cannot_read_it(self, api_client, auth_headers_user, game):
        response = api_client.get(f"/api/v1/games/{game.slug}/events/", headers=auth_headers_user)
        assert response.status_code == 403


class TestAlert:
    def test_player_reports(self, db_session, api_client, auth_headers_user, with_player):
        response = api_client.post(
            f"/api/v1/games/{with_player.slug}/alert/",
            json={"message": "  Souci  "},
            headers=auth_headers_user,
        )

        assert response.status_code == 204
        todo = db_session.query(Todo).order_by(Todo.id.desc()).first()
        assert (todo.source, todo.created_by_id) == ("report", TEST_REGULAR_USER_ID)
        assert todo.body.startswith("Souci\n")
        assert [e.action for e in with_player.events] == ["alert"]
        assert with_player.events[0].user_id is None

    @patch("qm.api.game_page.game_service.todos.add_report")
    def test_non_participant_refused(self, add_report, api_client, auth_headers_user, game):
        response = api_client.post(
            f"/api/v1/games/{game.slug}/alert/", json={"message": "x"}, headers=auth_headers_user
        )

        assert response.status_code == 403
        assert response.get_json()["details"]["action"] == "game_participant"
        add_report.assert_not_called()

    @patch("qm.api.game_page.game_service.todos.add_report")
    def test_empty_message(self, add_report, api_client, auth_headers_gm, game):
        response = api_client.post(
            f"/api/v1/games/{game.slug}/alert/", json={"message": "   "}, headers=auth_headers_gm
        )

        assert response.status_code == 400
        add_report.assert_not_called()

    @patch("qm.api.game_page.game_service.todos.add_report")
    def test_refused_while_viewing_as_the_member(
        self, add_report, test_app, api_client, admin_user, with_player
    ):
        response = api_client.post(
            f"/api/v1/games/{with_player.slug}/alert/",
            json={"message": "Souci"},
            headers=_viewing_as(test_app, TEST_REGULAR_USER_ID, admin_user),
        )

        assert (response.status_code, response.get_json()["code"]) == (403, "VIEWING_AS")
        add_report.assert_not_called()
        assert with_player.events == []


class TestNotify:
    @patch("qm.api.game_page.game_service.notify_players")
    def test_gm_notifies(self, mock_notify, api_client, auth_headers_gm, game):
        response = api_client.post(
            f"/api/v1/games/{game.slug}/notify/",
            json={"message": "Ce soir !"},
            headers=auth_headers_gm,
        )

        assert response.status_code == 204
        mock_notify.assert_called_once_with(game.slug, "Ce soir !", user_id=TEST_GM_USER_ID)

    @patch("qm.api.game_page.game_service.notify_players")
    def test_too_long_carries_the_overflow(self, mock_notify, api_client, auth_headers_gm, game):
        mock_notify.side_effect = ValidationError(
            "too long", field="message", code="MESSAGE_TOO_LONG", details={"overflow": 12}
        )

        response = api_client.post(
            f"/api/v1/games/{game.slug}/notify/", json={"message": "x"}, headers=auth_headers_gm
        )

        assert response.status_code == 400
        body = response.get_json()
        assert body["code"] == "MESSAGE_TOO_LONG"
        assert body["details"]["overflow"] == 12

    @patch("qm.api.game_page.game_service.notify_players")
    def test_refused_while_viewing_as_the_gm(
        self, mock_notify, test_app, api_client, admin_user, gm_user, game
    ):
        response = api_client.post(
            f"/api/v1/games/{game.slug}/notify/",
            json={"message": "Ce soir !"},
            headers=_viewing_as(test_app, TEST_GM_USER_ID, admin_user),
        )

        assert (response.status_code, response.get_json()["code"]) == (403, "VIEWING_AS")
        mock_notify.assert_not_called()

    def test_players_cannot_notify(self, api_client, auth_headers_user, with_player):
        response = api_client.post(
            f"/api/v1/games/{with_player.slug}/notify/",
            json={"message": "x"},
            headers=auth_headers_user,
        )
        assert response.status_code == 403


class TestCarryOver:
    @pytest.fixture
    def campaign(self, db_session, default_system, regular_user, admin_user):
        campaign = GameFactory(
            db_session,
            gm_id=TEST_GM_USER_ID,
            system_id=default_system.id,
            type="campaign",
            status="open",
            date=FAR_FUTURE,
        )
        campaign.players.extend([regular_user, admin_user])
        db_session.commit()
        return campaign

    def test_carries_only_the_campaigns_players(
        self, api_client, auth_headers_gm, db_session, game, campaign
    ):
        stranger = UserFactory(db_session)
        game.status = "closed"
        db_session.flush()

        response = api_client.post(
            f"/api/v1/games/{game.slug}/players/carry-over/",
            json={
                "source_slug": campaign.slug,
                "player_ids": [TEST_REGULAR_USER_ID, stranger.id, TEST_REGULAR_USER_ID],
            },
            headers=auth_headers_gm,
        )

        assert response.status_code == 200
        assert {p["id"] for p in response.get_json()["players"]} == {TEST_REGULAR_USER_ID}

    def test_already_registered_is_skipped(
        self, api_client, auth_headers_gm, db_session, with_player, campaign
    ):
        response = api_client.post(
            f"/api/v1/games/{with_player.slug}/players/carry-over/",
            json={
                "source_slug": campaign.slug,
                "player_ids": [TEST_REGULAR_USER_ID, TEST_ADMIN_USER_ID],
            },
            headers=auth_headers_gm,
        )

        assert response.status_code == 200
        assert {p["id"] for p in response.get_json()["players"]} == {
            TEST_REGULAR_USER_ID,
            TEST_ADMIN_USER_ID,
        }

    def test_another_gm_s_campaign_is_refused(
        self, api_client, auth_headers_gm, db_session, default_system, game, regular_user
    ):
        """Its GM's one-shot does not let them register another GM's players."""
        foreign = GameFactory(
            db_session,
            gm_id=TEST_ADMIN_USER_ID,
            system_id=default_system.id,
            type="campaign",
            status="open",
            date=FAR_FUTURE,
        )
        foreign.players.append(regular_user)
        db_session.commit()

        response = api_client.post(
            f"/api/v1/games/{game.slug}/players/carry-over/",
            json={"source_slug": foreign.slug, "player_ids": [TEST_REGULAR_USER_ID]},
            headers=auth_headers_gm,
        )

        assert response.status_code == 403
        db_session.refresh(game)
        assert game.players == []

    def test_other_users_refused(self, api_client, auth_headers_user, game, campaign):
        response = api_client.post(
            f"/api/v1/games/{game.slug}/players/carry-over/",
            json={"source_slug": campaign.slug, "player_ids": []},
            headers=auth_headers_user,
        )
        assert response.status_code == 403

"""Focused tests for game view endpoints.

Each test exercises a single action with mocked Discord and factory data.
For end-to-end scenarios with real Discord, see test_e2e.py.
"""

import re
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest

from qm.views.games import game_service
from tests.constants import TEST_ADMIN_USER_ID, TEST_GM_USER_ID
from tests.factories import (
    GameFactory,
)

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _purge_leaked_games(test_app):
    """Remove only the games that escaped this test's savepoint rollback.

    Some view actions (publishing, status changes) commit through a path the
    per-test ``db_session`` savepoint does not capture, leaking committed game
    rows that would skew later search/pagination tests (``open_game`` gets
    pushed off page 1). We snapshot the committed game ids before the test and,
    afterwards, delete only the rows that appeared during it — leaving any
    pre-existing persistent data intact, so this is safe whether or not
    ``--drop-db`` is used. Runs on a fresh connection, after the savepoint
    rollback, to avoid lock contention.
    """
    from sqlalchemy import bindparam, text

    from core.extensions import db

    def _committed_game_ids() -> set[int]:
        with db.engine.connect() as conn:
            return {row[0] for row in conn.execute(text("SELECT id FROM game"))}

    before = _committed_game_ids()
    yield
    leaked = sorted(_committed_game_ids() - before)
    if not leaked:
        return
    # game_event cascades on delete; game_session/game_players do not, so clear
    # the leaked games' children explicitly before removing the games themselves.
    # Their Discord outbox tasks go too, so no scheduler ever replays them.
    with db.engine.begin() as conn:
        for table, column in (
            ("discord_task", "game_id"),
            ("game_session", "game_id"),
            ("game_players", "game_id"),
            ("game", "id"),
        ):
            stmt = text(f"DELETE FROM {table} WHERE {column} IN :ids").bindparams(
                bindparam("ids", expanding=True)
            )
            conn.execute(stmt, {"ids": leaked})


def _flashed(client) -> list[str]:
    """The messages flashed in the client's session and not shown yet."""
    with client.session_transaction() as session:
        return [message for _category, message in session.get("_flashes", [])]


def _redirected_game(response):
    """The game whose page (a Vue front page) a response redirected to."""
    assert response.status_code == 302
    match = re.fullmatch(r"/annonces/([^/]+)/", urlsplit(response.location).path)
    assert match, response.location
    return game_service.get_by_slug(match.group(1))


def _game_form_data(system_id, vtt_id, **overrides):
    """Build form data dict for game creation/edit POST."""
    data = {
        "name": "Test Game",
        "type": "oneshot",
        "length": "1 session",
        "gm_id": TEST_ADMIN_USER_ID,
        "system": str(system_id),
        "vtt": str(vtt_id),
        "description": "A test game description.",
        "restriction": "all",
        "restriction_tags": "[]",
        "party_size": "4",
        "xp": "all",
        "frequency": "",
        "characters": "self",
        "complement": "",
        "serious": "on",
        "class-action": "2",
        "class-investigation": "2",
        "class-interaction": "1",
        "class-horror": "1",
        "img": "",
        "action": "draft",
        # Future by default so publish flows aren't blocked by the past-date guard.
        "date": (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d 20:30"),
        "session_length": "3.5",
    }
    data.update(overrides)
    return data


# -- Game Creation ---------------------------------------------------------


class TestGameCreation:
    """POST /annonce/ — create a new game."""

    def test_create_draft_game(
        self,
        logged_in_admin,
        mock_discord_lookups,
        mock_csrf,
        mock_discord_service,
        db_session,
        default_system,
        default_vtt,
    ):
        data = _game_form_data(default_system.id, default_vtt.id, action="draft")
        response = logged_in_admin.post("/annonce/", data=data)
        assert _redirected_game(response).status == "draft"
        assert "Annonce Test Game enregistrée." in _flashed(logged_in_admin)

    def test_create_game_missing_action_defaults_to_draft(
        self,
        logged_in_admin,
        mock_discord_lookups,
        mock_csrf,
        mock_discord_service,
        db_session,
        default_system,
        default_vtt,
    ):
        """A malformed submission missing the `action` field doesn't 500."""
        data = _game_form_data(default_system.id, default_vtt.id)
        del data["action"]
        response = logged_in_admin.post("/annonce/", data=data)
        assert _redirected_game(response).status == "draft"
        assert "Annonce Test Game enregistrée." in _flashed(logged_in_admin)

    def test_create_and_publish_game(
        self,
        logged_in_admin,
        mock_discord_lookups,
        mock_csrf,
        mock_discord_service,
        db_session,
        default_system,
        default_vtt,
    ):
        data = _game_form_data(default_system.id, default_vtt.id, action="open")
        response = logged_in_admin.post("/annonce/", data=data)
        # Publish only queues the Discord setup: the page shows it as pending.
        assert game_service.discord_sync(_redirected_game(response)) == "pending"
        mock_discord_service.create_channel.assert_not_called()

        game_service.outbox.drain()

        mock_discord_service.create_role.assert_called_once()
        mock_discord_service.create_channel.assert_called_once()

    def test_gm_can_create_game(
        self,
        logged_in_gm,
        mock_discord_lookups,
        mock_csrf,
        mock_discord_service,
        db_session,
        default_system,
        default_vtt,
    ):
        data = _game_form_data(
            default_system.id, default_vtt.id, gm_id=TEST_GM_USER_ID, action="draft"
        )
        response = logged_in_gm.post("/annonce/", data=data)
        game = _redirected_game(response)
        assert (game.status, game.gm_id) == ("draft", TEST_GM_USER_ID)

    def test_non_gm_cannot_create_game(
        self,
        logged_in_user,
        mock_discord_lookups,
        mock_csrf,
        db_session,
        default_system,
        default_vtt,
    ):
        data = _game_form_data(default_system.id, default_vtt.id)
        response = logged_in_user.post("/annonce/", data=data)
        # Back to the game list (a front page, shown with the flashed message).
        assert response.location == "/annonces/"
        assert "Vous devez être MJ pour poster une annonce." in _flashed(logged_in_user)

    def test_blocked_gm_cannot_create_game(
        self,
        logged_in_admin,
        admin_user,
        mock_discord_lookups,
        mock_csrf,
        mock_discord_service,
        db_session,
        default_system,
        default_vtt,
    ):
        admin_user.can_post_games = False
        db_session.flush()

        data = _game_form_data(default_system.id, default_vtt.id, action="open")
        response = logged_in_admin.post("/annonce/", data=data)
        assert response.location == "/annonces/"
        assert any("n'êtes pas autorisé" in message for message in _flashed(logged_in_admin))
        mock_discord_service.create_role.assert_not_called()

    def test_create_special_event_game(
        self,
        logged_in_admin,
        mock_discord_lookups,
        mock_csrf,
        mock_discord_service,
        db_session,
        default_system,
        default_vtt,
    ):
        data = _game_form_data(
            default_system.id, default_vtt.id, type="specialevent-1000", action="draft"
        )
        response = logged_in_admin.post("/annonce/", data=data)
        assert _redirected_game(response).special_event_id == 1000

    def test_gm_cannot_spoof_gm_id(
        self,
        logged_in_gm,
        mock_discord_lookups,
        mock_csrf,
        mock_discord_service,
        db_session,
        default_system,
        default_vtt,
    ):
        """A tampered gm_id form field can't attribute the game to someone else."""
        from core.models import Game

        data = _game_form_data(
            default_system.id,
            default_vtt.id,
            name="Spoofed GM Game",
            gm_id=TEST_ADMIN_USER_ID,
            action="draft",
        )
        response = logged_in_gm.post("/annonce/", data=data, follow_redirects=True)
        assert response.status_code == 200

        game = db_session.query(Game).filter_by(name="Spoofed GM Game").one()
        assert game.gm_id == TEST_GM_USER_ID

    def test_admin_can_create_game_for_another_gm(
        self,
        logged_in_admin,
        mock_discord_lookups,
        mock_csrf,
        mock_discord_service,
        db_session,
        default_system,
        default_vtt,
    ):
        """Unlike a regular GM, an admin may post a game on someone else's behalf."""
        from core.models import Game

        data = _game_form_data(
            default_system.id,
            default_vtt.id,
            name="Admin Posted For GM",
            gm_id=TEST_GM_USER_ID,
            action="draft",
        )
        response = logged_in_admin.post("/annonce/", data=data, follow_redirects=True)
        assert response.status_code == 200

        game = db_session.query(Game).filter_by(name="Admin Posted For GM").one()
        assert game.gm_id == TEST_GM_USER_ID

    def test_create_open_to_viewers(
        self,
        logged_in_admin,
        mock_discord_lookups,
        mock_csrf,
        mock_discord_service,
        db_session,
        default_system,
        default_vtt,
    ):
        from core.models import Game

        data = _game_form_data(
            default_system.id, default_vtt.id, action="draft", open_to_viewers="on"
        )
        logged_in_admin.post("/annonce/", data=data, follow_redirects=True)

        game = db_session.query(Game).filter_by(name="Test Game").one()
        assert game.open_to_viewers is True


# -- Game Details ----------------------------------------------------------


# -- Game Status -----------------------------------------------------------


# -- Game Edit -------------------------------------------------------------


class TestGameEdit:
    """GET/POST /annonces/<slug>/editer/ — edit game."""

    def test_get_edit_form(self, logged_in_admin, mock_discord_lookups, db_session, draft_game):
        response = logged_in_admin.get(f"/annonces/{draft_game.slug}/editer/")
        body = response.data.decode()
        assert response.status_code == 200
        assert "Vous êtes en train de modifier une annonce." in body

    def test_get_clone_form(self, logged_in_admin, mock_discord_lookups, db_session, open_game):
        response = logged_in_admin.get(f"/annonces/{open_game.slug}/cloner/")
        body = response.data.decode()
        assert response.status_code == 200
        assert "Vous êtes en train de cloner une annonce." in body

    def test_edit_draft_game(
        self,
        logged_in_admin,
        mock_discord_lookups,
        mock_csrf,
        mock_discord_service,
        db_session,
        draft_game,
        default_system,
        default_vtt,
    ):
        data = _game_form_data(
            default_system.id,
            default_vtt.id,
            name=draft_game.name,
            complement="New complement text",
        )
        response = logged_in_admin.post(f"/annonces/{draft_game.slug}/editer/", data=data)
        assert _redirected_game(response).complement == "New complement text"
        assert "Annonce modifiée." in _flashed(logged_in_admin)

    def test_edit_sets_open_to_viewers(
        self,
        logged_in_admin,
        mock_discord_lookups,
        mock_csrf,
        mock_discord_service,
        db_session,
        draft_game,
        default_system,
        default_vtt,
    ):
        data = _game_form_data(
            default_system.id,
            default_vtt.id,
            name=draft_game.name,
            open_to_viewers="on",
        )
        logged_in_admin.post(
            f"/annonces/{draft_game.slug}/editer/",
            data=data,
            follow_redirects=True,
        )
        db_session.refresh(draft_game)
        assert draft_game.open_to_viewers is True

    def test_edit_and_publish_draft(
        self,
        logged_in_admin,
        mock_discord_lookups,
        mock_csrf,
        mock_discord_service,
        db_session,
        draft_game,
        default_system,
        default_vtt,
    ):
        data = _game_form_data(
            default_system.id,
            default_vtt.id,
            name=draft_game.name,
            action="open-silent",
        )
        response = logged_in_admin.post(f"/annonces/{draft_game.slug}/editer/", data=data)
        assert _redirected_game(response).status == "closed"
        assert any(m.startswith("Annonce modifiée et ouverte.") for m in _flashed(logged_in_admin))

    def test_non_owner_gm_cannot_edit_game(
        self,
        logged_in_gm,
        mock_discord_lookups,
        mock_csrf,
        mock_discord_service,
        db_session,
        draft_game,
        default_system,
        default_vtt,
    ):
        """A GM (non-admin, non-owner) cannot edit another GM's game."""
        data = _game_form_data(
            default_system.id,
            default_vtt.id,
            name=draft_game.name,
            complement="Sneaky edit",
        )
        response = logged_in_gm.post(
            f"/annonces/{draft_game.slug}/editer/",
            data=data,
        )
        assert response.status_code == 403
        db_session.refresh(draft_game)
        assert draft_game.complement != "Sneaky edit"

    def test_non_owner_gm_cannot_get_edit_form(
        self, logged_in_gm, mock_discord_lookups, db_session, draft_game
    ):
        """A GM (non-admin, non-owner) cannot open another GM's edit form."""
        response = logged_in_gm.get(f"/annonces/{draft_game.slug}/editer/")
        assert response.status_code == 403


# -- Branch a campaign into a quick one-shot --------------------------------


class TestGameBranch:
    """GET/POST /annonces/<slug>/brancher/ — branch a campaign into a one-shot."""

    def test_get_branch_form(
        self, logged_in_admin, mock_discord_lookups, db_session, open_campaign
    ):
        response = logged_in_admin.get(f"/annonces/{open_campaign.slug}/brancher/")
        body = response.data.decode()
        assert response.status_code == 200
        assert "Vous êtes en train de créer un one-shot ponctuel pour cette campagne." in body

    def test_branch_form_does_not_reuse_campaign_data(
        self, logged_in_admin, mock_discord_lookups, db_session, open_campaign
    ):
        """Description is blank; only system/VTT/type/party_size carry over."""
        open_campaign.description = "Une description très spécifique à la campagne"
        db_session.flush()

        response = logged_in_admin.get(f"/annonces/{open_campaign.slug}/brancher/")
        body = response.data.decode()
        assert open_campaign.description not in body
        # The name field starts empty, not pre-filled with the campaign's own name.
        name_tag = body.split('id="game_name"')[1].split(">")[0]
        assert 'value=""' in name_tag

    def test_branch_form_defaults_party_size_to_app_default_without_players(
        self, logged_in_admin, mock_discord_lookups, db_session, open_campaign
    ):
        """An empty campaign doesn't shrink party_size down to 1 — falls back to 4."""
        response = logged_in_admin.get(f"/annonces/{open_campaign.slug}/brancher/")
        body = response.data.decode()
        party_size_tag = body.split('id="party_size_input"')[1].split(">")[0]
        assert 'value="4"' in party_size_tag

    def test_branch_form_defaults_party_size_to_campaign_headcount(
        self, logged_in_admin, mock_discord_lookups, db_session, open_campaign, regular_user
    ):
        open_campaign.players.append(regular_user)
        db_session.flush()

        response = logged_in_admin.get(f"/annonces/{open_campaign.slug}/brancher/")
        body = response.data.decode()
        party_size_tag = body.split('id="party_size_input"')[1].split(">")[0]
        assert 'value="1"' in party_size_tag

    def test_branch_form_defaults_party_selection_checked(
        self, logged_in_admin, mock_discord_lookups, db_session, open_campaign
    ):
        """A branched table is GM-curated by default, not open self-registration."""
        response = logged_in_admin.get(f"/annonces/{open_campaign.slug}/brancher/")
        body = response.data.decode()
        party_selection_tag = body.split('id="party_selection"')[1].split(">")[0]
        assert "checked" in party_selection_tag

    def test_get_branch_form_rejects_oneshot(
        self, logged_in_admin, mock_discord_lookups, db_session, open_game
    ):
        response = logged_in_admin.get(f"/annonces/{open_game.slug}/brancher/")
        assert response.location == f"/annonces/{open_game.slug}/"
        assert "Seule une campagne publiée peut être branchée en one-shot." in _flashed(
            logged_in_admin
        )

    def test_get_branch_form_rejects_draft_campaign(
        self, logged_in_admin, mock_discord_lookups, db_session, default_system, default_vtt
    ):
        draft_campaign = GameFactory(
            db_session,
            type="campaign",
            status="draft",
            system_id=default_system.id,
            vtt_id=default_vtt.id,
        )
        response = logged_in_admin.get(f"/annonces/{draft_campaign.slug}/brancher/")
        assert response.location == f"/annonces/{draft_campaign.slug}/"
        assert "Seule une campagne publiée peut être branchée en one-shot." in _flashed(
            logged_in_admin
        )

    def test_get_branch_form_rejects_archived_campaign(
        self, logged_in_admin, mock_discord_lookups, db_session, default_system, default_vtt
    ):
        archived_campaign = GameFactory(
            db_session,
            type="campaign",
            status="archived",
            system_id=default_system.id,
            vtt_id=default_vtt.id,
        )
        response = logged_in_admin.get(f"/annonces/{archived_campaign.slug}/brancher/")
        assert response.location == f"/annonces/{archived_campaign.slug}/"
        assert "Seule une campagne publiée peut être branchée en one-shot." in _flashed(
            logged_in_admin
        )

    def test_branch_creates_closed_oneshot_with_resources(
        self,
        logged_in_admin,
        mock_discord_lookups,
        mock_csrf,
        mock_discord_service,
        db_session,
        open_campaign,
        default_system,
        default_vtt,
    ):
        data = _game_form_data(
            default_system.id,
            default_vtt.id,
            name="Session de rattrapage",
            type="oneshot",
            gm_id=TEST_ADMIN_USER_ID,
        )
        response = logged_in_admin.post(f"/annonces/{open_campaign.slug}/brancher/", data=data)
        new_game = _redirected_game(response)
        # The page then offers to carry the campaign's players over.
        assert parse_qs(urlsplit(response.location).query) == {"branch_from": [open_campaign.slug]}
        assert new_game.status == "closed"
        assert "One-shot « Session de rattrapage » créé." in _flashed(logged_in_admin)
        game_service.outbox.drain()
        mock_discord_service.create_role.assert_called_once()
        mock_discord_service.create_channel.assert_called_once()
        # Silent publish: no public announcement sent.
        assert all(
            call.kwargs.get("embed_type") != "annonce"
            for call in mock_discord_service.send_game_embed.call_args_list
        )

    def test_branch_post_rejects_oneshot(
        self,
        logged_in_admin,
        mock_discord_lookups,
        mock_csrf,
        mock_discord_service,
        db_session,
        open_game,
        default_system,
        default_vtt,
    ):
        data = _game_form_data(default_system.id, default_vtt.id, type="oneshot")
        response = logged_in_admin.post(f"/annonces/{open_game.slug}/brancher/", data=data)
        assert response.location == f"/annonces/{open_game.slug}/"
        assert "Seule une campagne publiée peut être branchée en one-shot." in _flashed(
            logged_in_admin
        )

    def test_branch_gm_only(
        self,
        logged_in_gm,
        mock_discord_lookups,
        mock_csrf,
        mock_discord_service,
        db_session,
        open_campaign,
    ):
        """A GM (non-admin) cannot branch another GM's campaign."""
        response = logged_in_gm.post(
            f"/annonces/{open_campaign.slug}/brancher/",
            data={"csrf_token": "test"},
        )
        assert response.status_code == 403

    def test_branch_gm_cannot_spoof_gm_id(
        self,
        logged_in_gm,
        gm_user,
        mock_discord_lookups,
        mock_csrf,
        mock_discord_service,
        db_session,
        default_system,
        default_vtt,
    ):
        """Branching a GM's own campaign can't attribute the one-shot to someone else."""
        from core.models import Game

        own_campaign = GameFactory(
            db_session,
            type="campaign",
            status="open",
            gm_id=gm_user.id,
            system_id=default_system.id,
            vtt_id=default_vtt.id,
        )
        data = _game_form_data(
            default_system.id,
            default_vtt.id,
            name="Spoofed Branch",
            type="oneshot",
            gm_id=TEST_ADMIN_USER_ID,
        )
        response = logged_in_gm.post(
            f"/annonces/{own_campaign.slug}/brancher/",
            data=data,
            follow_redirects=True,
        )
        assert response.status_code == 200

        game = db_session.query(Game).filter_by(name="Spoofed Branch").one()
        assert game.gm_id == TEST_GM_USER_ID


# -- Player Registration --------------------------------------------------


# -- GM Player Management -------------------------------------------------


# -- Game Sessions ---------------------------------------------------------


# -- Game Alert ------------------------------------------------------------


# -- Follow as viewer -------------------------------------------------------


# -- Game Form Access ------------------------------------------------------


class TestGameFormAccess:
    """GET /annonce/ — access the game creation form."""

    def test_admin_can_access_form(self, logged_in_admin, mock_discord_lookups, db_session):
        response = logged_in_admin.get("/annonce/")
        body = response.data.decode()
        assert response.status_code == 200
        assert "Nouvelle annonce" in body

    def test_gm_can_access_form(self, logged_in_gm, mock_discord_lookups, db_session):
        response = logged_in_gm.get("/annonce/")
        body = response.data.decode()
        assert response.status_code == 200
        assert "Nouvelle annonce" in body

    def test_regular_user_cannot_access_form(
        self, logged_in_user, mock_discord_lookups, db_session
    ):
        response = logged_in_user.get("/annonce/")
        assert response.status_code == 403


class TestGameFormDefaults:
    """User game-form defaults: only pre-fill new games, never edit/clone."""

    def test_new_game_form_prefills_from_user_defaults(
        self, logged_in_admin, mock_discord_lookups, db_session, admin_user
    ):
        admin_user.game_defaults = {"description": "Ma trame habituelle"}
        db_session.flush()

        response = logged_in_admin.get("/annonce/")
        body = response.data.decode()
        assert response.status_code == 200
        assert "Ma trame habituelle" in body

    def test_edit_form_ignores_user_defaults(
        self, logged_in_admin, mock_discord_lookups, db_session, draft_game, admin_user
    ):
        admin_user.game_defaults = {"description": "Ma trame habituelle"}
        db_session.flush()

        response = logged_in_admin.get(f"/annonces/{draft_game.slug}/editer/")
        body = response.data.decode()
        assert response.status_code == 200
        assert "Ma trame habituelle" not in body
        assert draft_game.description in body

    def test_clone_form_ignores_user_defaults(
        self, logged_in_admin, mock_discord_lookups, db_session, open_game, admin_user
    ):
        admin_user.game_defaults = {"description": "Ma trame habituelle"}
        db_session.flush()

        response = logged_in_admin.get(f"/annonces/{open_game.slug}/cloner/")
        body = response.data.decode()
        assert response.status_code == 200
        assert "Ma trame habituelle" not in body
        assert open_game.description in body


# -- Game Search -----------------------------------------------------------


class TestGameSearch:
    """GET /annonces/cards/ — the dashboard's open-games fragment (the lists are the front's)."""

    def test_search_by_name(self, client, mock_discord_lookups, db_session, open_game):
        """Searching by name matches the open_game's name via ilike filter."""
        response = client.get(f"/annonces/cards/?name={open_game.name}")
        body = response.data.decode()
        assert response.status_code == 200
        assert open_game.name in body

    def test_search_by_system(
        self, client, mock_discord_lookups, db_session, open_game, default_system
    ):
        """open_game uses default_system, so filtering by its ID returns it."""
        response = client.get(f"/annonces/cards/?system={default_system.id}")
        body = response.data.decode()
        assert response.status_code == 200
        assert open_game.name in body

    def test_search_by_vtt(self, client, mock_discord_lookups, db_session, open_game, default_vtt):
        """open_game uses default_vtt, so filtering by its ID returns it."""
        response = client.get(f"/annonces/cards/?vtt={default_vtt.id}")
        body = response.data.decode()
        assert response.status_code == 200
        assert open_game.name in body

    def test_card_shows_open_to_viewers_indicator(
        self, client, mock_discord_lookups, db_session, open_game
    ):
        open_game.open_to_viewers = True
        db_session.flush()
        response = client.get(f"/annonces/cards/?name={open_game.name}")
        body = response.data.decode()
        assert "Ouverte aux spectateur" in body

    def test_card_omits_open_to_viewers_indicator_by_default(
        self, client, mock_discord_lookups, db_session, open_game
    ):
        response = client.get(f"/annonces/cards/?name={open_game.name}")
        body = response.data.decode()
        assert "Ouverte aux spectateur" not in body

    def test_search_status_open_includes_open_game(
        self, client, mock_discord_lookups, db_session, open_game
    ):
        """Filtering by status=open should include the open_game."""
        response = client.get("/annonces/cards/?open=on")
        body = response.data.decode()
        assert response.status_code == 200
        assert open_game.name in body

    def test_search_status_archived_excludes_open_game(
        self, client, mock_discord_lookups, db_session, open_game
    ):
        """Filtering by status=archived only should exclude the open_game."""
        response = client.get("/annonces/cards/?archived=on")
        body = response.data.decode()
        assert response.status_code == 200
        assert open_game.name not in body

    def test_search_name_no_match(self, client, mock_discord_lookups, db_session, open_game):
        """A name filter that matches nothing should not show the open_game."""
        response = client.get("/annonces/cards/?name=NonExistentGame12345")
        body = response.data.decode()
        assert response.status_code == 200
        assert open_game.name not in body

    def test_search_combined_filters(
        self,
        client,
        mock_discord_lookups,
        db_session,
        open_game,
        default_system,
        default_vtt,
    ):
        """open_game matches all combined filters: system, vtt, open, oneshot, all-ages."""
        response = client.get(
            f"/annonces/cards/?system={default_system.id}&vtt={default_vtt.id}"
            "&open=on&oneshot=on&all=on"
        )
        body = response.data.decode()
        assert response.status_code == 200
        assert open_game.name in body


# -- Discord status (asynchronous publish) ------------------------------------

"""End-to-end view scenarios with real Discord integration.

These tests exercise full game lifecycles (create → edit → register →
archive) through the Flask test client **without** mocking the Discord
service layer (the game forms through their Jinja routes, the game page's
actions through the API: the page is the Vue front's).  They are marked as
integration tests and require valid Discord credentials to run.

For focused, mocked tests of individual endpoints see test_game_views.py.

These scenarios must stay idempotent against a non-empty database: game
names carry a per-run suffix (slugs would otherwise collide with existing
games by the same GM), session ids are read from the API's answers
(PostgreSQL sequences never roll back, so ids cannot be hardcoded), and
stats assertions avoid absolute counts that depend on pre-existing data.
"""

import re
import uuid
from unittest.mock import patch

import pytest

from core.extensions import cache
from qm.views.games import game_service
from tests.api.conftest import make_jwt_token

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _clean_cache(test_app):
    """Flush the shared Redis cache before each scenario.

    Cached pages (club stats via ``StatsService._compute_club``,
    leaderboards) live in Redis and survive across test runs, so a stale
    entry from a previous run would otherwise be served instead of the
    data created by this run.
    """
    cache.clear()


def _redirected_slug(response) -> str:
    """The slug of the game page (a Vue front page) a Jinja form redirected to."""
    assert response.status_code == 302
    match = re.fullmatch(r"/annonces/([^/?]+)/(\?.*)?", response.location)
    assert match, response.location
    return match.group(1)


@patch("flask_wtf.csrf.validate_csrf", return_value=True)
def test_e2e_scenario_1(
    mock_csrf,
    test_app,
    logged_in_admin,
    logged_in_user,
    admin_user,
    default_system,
    default_vtt,
    regular_user,
):
    # Create open Game
    suffix = uuid.uuid4().hex[:6]
    title = f"Les Masques de Nyarlathotep {suffix}"
    data = {
        "name": title,
        "type": "campaign",
        "length": "20+ sessions",
        "gm_id": admin_user.id,
        "system": default_system.id,
        "vtt": default_vtt.id,
        "description": """En avril 1919, Roger Carlyle, un richissime play-boy New-Yorkais, décide de financer et d'organiser une expédition archéologique. Accompagné des plus éminents égyptologues, photographes et médecins du moment, l'expédition fait une escale de quelques semaines à Londres afin de préparer les fouilles et d'étudier divers documents, avant de se rendre en Égypte, dans les régions de Gizeh, de Saqqarah et de Dahchour. Après deux mois de recherches, l'expédition décide d'aller se reposer quelques semaines au Kenya. Le groupe part pour un safari-photo de plusieurs jours le 3 août, et disparait. Il apparaît rapidement qu'il s'agit d'un crime à caractère raciste, et plusieurs membres d'une tribu kényane sont jugés et pendus. L'expédition de secours dirigée par la sœur de Roger Carlyle découvre un an plus tard les restes de l'expédition. Si les corps ne sont plus identifiables, le contenu des bagages prouve qu'il s'agit de l'expédition disparue.

Quelques années plus tard, Jackson Elias, un reporter spécialisé dans les cultes religieux d'Afrique et d'Asie, envoie un télégramme à son éditeur, lui indiquant qu'il possède des informations sur l'expédition Carlyle et qu'il dispose de documents prouvant que certains de ses membres ne sont pas morts. Il charge son vieil ami de trouver une équipe d'investigateurs susceptibles de l'aider dans ses recherches, et leur donne rendez-vous dans un hôtel.
        """,
        "restriction": "18+",
        "restriction_tags": '[{"value":"meurtres"},{"value":"folie"}]',
        "party_size": "1",
        "xp": "all",
        "frequency": "bi-weekly",
        "characters": "self",
        "complement": "",
        "serious": "on",
        "class-action": "2",
        "class-investigation": "2",
        "class-interaction": "2",
        "class-horror": "2",
        "img": "https://anubisarchives.com/content/images/2018/12/cthulhu3.jpg",
        "action": "open",
        "date": "2025-07-01 20:30",
        "session_length": "3.5",
        # The fixed date is in the past; confirm publication past the date guard.
        "confirm_past_date": "1",
    }
    # Refused: back to the game list (a front page), with the message flashed.
    response = logged_in_user.post("/annonce/", data=data)
    assert response.status_code == 302
    assert response.location == "/annonces/"
    with logged_in_user.session_transaction() as session:
        assert ("danger", "Vous devez être MJ pour poster une annonce.") in session["_flashes"]
    response = logged_in_admin.post("/annonce/", data=data)
    slug = _redirected_slug(response)
    assert slug == f"les-masques-de-nyarlathotep-{suffix}-par-notsag"
    # Publishing is asynchronous: run the Discord setup the scheduler would run.
    game_service.outbox.drain()

    # The game page is a Vue front page now (e2e/game-page.spec.ts): its data and
    # actions go through the API, with the GM's and the player's tokens.
    admin = {"Authorization": f"Bearer {make_jwt_token(test_app, admin_user.id, is_admin=True)}"}
    user = {"Authorization": f"Bearer {make_jwt_token(test_app, regular_user.id)}"}
    api = f"/api/v1/games/{slug}"
    page = logged_in_admin.get(f"{api}/page/", headers=admin).get_json()
    assert (page["name"], page["status"], page["discord_sync"]) == (title, "open", "done")
    assert page["channel_url"]

    # Add session
    bad = {"start": "2025-07-07T23:00", "end": "2025-07-07T20:00"}
    response = logged_in_admin.post(f"{api}/sessions/", json=bad, headers=admin)
    assert response.status_code == 400
    good = {"start": "2025-07-07T20:00", "end": "2025-07-07T23:00"}
    response = logged_in_admin.post(f"{api}/sessions/", json=good, headers=admin)
    assert response.status_code == 201
    session_id = response.get_json()["id"]

    # Edit session
    path = f"{api}/sessions/{session_id}/"
    response = logged_in_admin.patch(path, json=bad, headers=admin)
    assert response.status_code == 400
    response = logged_in_admin.patch(
        path, json={"start": "2025-07-08T20:00", "end": "2025-07-08T23:00"}, headers=admin
    )
    assert response.status_code == 200
    assert response.get_json()["start"].startswith("2025-07-08T18:00")  # 20:00 in Paris

    # Get stats with two sessions (all-time view: the July 2025 sessions count in it).
    # The /stats/ page is a Vue front page now (e2e/info-pages.spec.ts): check its data.
    response = logged_in_user.get("/api/v1/stats/?period=all")
    assert response.status_code == 200
    stats = response.get_json()
    assert stats["period"]["description"] == "depuis le début"
    assert stats["counts"]["total"] >= 2
    assert stats["gm_leaderboard"]
    # The per-game lists are a month-only view.
    assert stats["campaign_games"] is None

    # Get calendar info
    response = logged_in_user.get(
        "/api/v1/calendar/events/?start=2025-06-01T00:00:00+02:00&end=2025-07-13T00:00:00+02:00"
    )
    assert response.status_code == 200
    assert '"start":"2025-07-01T20:30:00"' in response.data.decode()
    assert f'"title":"{title}"' in response.data.decode()

    # Remove session
    response = logged_in_admin.delete(path, headers=admin)
    assert response.status_code == 204
    page = logged_in_user.get(f"{api}/page/", headers=user).get_json()
    assert session_id not in [s["id"] for s in page["sessions"]]
    # Not a player yet: no channel link.
    assert (page["players"], page["channel_url"]) == ([], None)

    # Close Game; a player cannot register then
    response = logged_in_admin.post(f"{api}/close/", headers=admin)
    assert response.get_json()["status"] == "closed"
    response = logged_in_user.post(f"{api}/register/", headers=user)
    assert (response.status_code, response.get_json()["code"]) == (409, "GAME_CLOSED")

    # Open Game
    response = logged_in_admin.post(f"{api}/reopen/", headers=admin)
    assert response.get_json()["status"] == "open"

    # GM cannot register to its own game
    response = logged_in_admin.post(f"{api}/register/", headers=admin)
    assert response.get_json()["code"] == "GM_CANNOT_REGISTER"

    # User can register, Game is full -> closed
    response = logged_in_user.post(f"{api}/register/", headers=user)
    assert response.status_code == 200
    assert response.get_json()["status"] == "closed"
    assert [p["id"] for p in response.get_json()["players"]] == [regular_user.id]

    # User can signal something on the game
    response = logged_in_user.post(
        f"{api}/alert/", json={"message": "Le MJ ne vient plus."}, headers=user
    )
    assert response.status_code == 204

    # Archive Game
    response = logged_in_admin.post(
        f"{api}/archive/", json={"award_trophies": True}, headers=admin
    )
    assert response.status_code == 200
    assert response.get_json()["status"] == "archived"
    assert response.get_json()["trophies_awarded"] is True

    # The badges and the leaderboard are Vue front pages now (e2e/, Playwright; their
    # shell in tests/views/test_front.py): check the badges archiving awarded, by API.
    response = logged_in_user.get(f"/api/v1/users/{regular_user.id}/badges/", headers=user)
    assert response.status_code == 200
    assert "Badge Campagne" in {badge["name"] for badge in response.get_json()}

    # Someone else's badges
    response = logged_in_user.get(f"/api/v1/users/{admin_user.id}/badges/", headers=user)
    assert response.status_code == 200
    assert "Badge Campagne GM" in {badge["name"] for badge in response.get_json()}


@patch("flask_wtf.csrf.validate_csrf", return_value=True)
def test_e2e_scenario_2(
    mock_csrf,
    test_app,
    logged_in_admin,
    logged_in_user,
    admin_user,
    regular_user,
    default_system,
    default_vtt,
):
    # Create draft Game
    suffix = uuid.uuid4().hex[:6]
    title = f"La Nécropole {suffix}"
    data = {
        "name": title,
        "type": "oneshot",
        "length": "1 session",
        "gm_id": admin_user.id,
        "system": default_system.id,
        "vtt": default_vtt.id,
        "description": """Quelles horreurs antiques renferme la tombe récemment découverte au cœur de la Vallée des Rois, en Égypte ?
        Debout au sommet des marches qui s'enfoncent dans les ténèbres, le moment est mal choisi pour vous laisser troubler par les superstitions locales et les malheureux incidents survenus à l'ouverture du tombeau de Toutankhamon…""",
        "restriction": "16+",
        "restriction_tags": "[]",
        "party_size": "4",
        "xp": "all",
        "frequency": "",
        "characters": "pregen",
        "complement": "",
        "serious": "on",
        "class-action": "2",
        "class-investigation": "2",
        "class-interaction": "1",
        "class-horror": "2",
        "img": "https://shop.novalisgames.com/product/image/large/escth13fr_illu1_20220112.jpg",
        "action": "draft",
        "date": "2025-07-10 20:30",
        "session_length": "3.5",
    }
    response = logged_in_admin.post("/annonce/", data=data)
    slug = _redirected_slug(response)
    base_slug = f"la-necropole-{suffix}-par-notsag"
    assert slug == base_slug
    admin = {"Authorization": f"Bearer {make_jwt_token(test_app, admin_user.id, is_admin=True)}"}
    api = f"/api/v1/games/{slug}"
    page = logged_in_admin.get(f"{api}/page/", headers=admin).get_json()
    assert (page["name"], page["status"]) == (title, "draft")

    # Get edit form
    response = logged_in_admin.get(f"/annonces/{slug}/editer/")
    assert response.status_code == 200
    assert "Vous êtes en train de modifier une annonce." in response.data.decode()
    assert "Enregistrer" in response.data.decode()
    assert "Publier" in response.data.decode()

    # Edit draft Game
    data["complement"] = "Scénario mortel pour les PJs."
    response = logged_in_admin.post(f"/annonces/{slug}/editer/", data=data)
    assert _redirected_slug(response) == slug
    page = logged_in_admin.get(f"{api}/page/", headers=admin).get_json()
    assert page["complement"] == "Scénario mortel pour les PJs."

    # GM adds a player, then removes them
    response = logged_in_admin.put(f"{api}/players/{regular_user.id}/", headers=admin)
    assert [p["id"] for p in response.get_json()["players"]] == [regular_user.id]
    response = logged_in_admin.delete(f"{api}/players/{regular_user.id}/", headers=admin)
    assert response.get_json()["players"] == []

    # Open Game without posting
    data["action"] = "open-silent"
    # The fixed date is in the past; confirm publication past the date guard.
    data["confirm_past_date"] = "1"
    response = logged_in_admin.post(f"/annonces/{slug}/editer/", data=data)
    assert _redirected_slug(response) == slug
    # Publishing is asynchronous: run the Discord setup the scheduler would run.
    game_service.outbox.drain()

    # Post game afterwards
    response = logged_in_admin.post(f"{api}/publish/", json={}, headers=admin)
    assert response.status_code == 200
    game_service.outbox.drain()

    # Archive Game
    response = logged_in_admin.post(
        f"{api}/archive/", json={"award_trophies": False}, headers=admin
    )
    assert response.get_json()["status"] == "archived"

    # Get clone Game form
    response = logged_in_admin.get(f"/annonces/{slug}/cloner/")
    assert response.status_code == 200
    assert "Vous êtes en train de cloner une annonce." in response.data.decode()
    assert "Brouillon" in response.data.decode()
    assert "Publier" in response.data.decode()

    # Clone Game in draft
    data["action"] = "draft"
    data["type"] = "specialevent-1000"
    response = logged_in_admin.post("/annonce/", data=data)
    slug = _redirected_slug(response)
    assert slug == f"{base_slug}-2"
    page = logged_in_admin.get(f"/api/v1/games/{slug}/page/", headers=admin).get_json()
    assert page["special_event"]["name"] == "CthulhuFest"
    # Delete draft
    response = logged_in_admin.delete(f"/api/v1/games/{slug}/", headers=admin)
    assert response.status_code == 204

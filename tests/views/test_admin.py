"""Tests for the custom admin blueprint (DaisyUI panel).

Covers access control plus CRUD round-trips through the new admin routes,
delegating to the existing service layer. Admin edits are database-only
(no Discord side effects), so these tests do not require Discord credentials.
"""

from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from core.models import (
    Game,
    GameEvent,
)
from tests.constants import TEST_ADMIN_USER_ID
from tests.factories import (
    GameFactory,
    UserFactory,
)

# Admin list routes still on Jinja that should be gated and render for admins
# (the dashboard and the migrated sections are front pages: tests/views/test_front.py).
ADMIN_LIST_ROUTES = [
    "/admin/games/",
]


@pytest.fixture
def admin_client(test_app):
    """A test client whose session is an authenticated admin."""
    client = test_app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = "admin"
        sess["is_admin"] = True
    return client


# -- Access control ----------------------------------------------------------


def test_admin_requires_admin_user(client):
    with client.session_transaction() as sess:
        sess["user_id"] = "test_user"
        sess["is_admin"] = False

    response = client.get("/admin/games/", follow_redirects=True)
    assert response.status_code == 403


@pytest.mark.parametrize(
    ("path", "lookups"), [("/admin/games/", "off"), ("/api/v1/health/", "cached")]
)
def test_admin_requests_skip_discord_profile_lookups(test_app, path, lookups):
    from contextlib import suppress

    from core.exceptions import UnauthorizedError
    from core.models import user as user_module

    with test_app.test_request_context(path):
        # App-level hooks run first; the admin guard then rejects the anonymous request.
        with suppress(UnauthorizedError):
            test_app.preprocess_request()
        assert user_module._profile_lookup.get() == lookups
        test_app.do_teardown_request()
        assert user_module._profile_lookup.get() == "live"


def test_users_loaded_in_a_request_never_call_discord(test_app, db_session):
    """A profile missing from Redis keeps the stored name: no Discord call in a request."""
    from unittest.mock import patch

    from core.extensions import cache
    from core.models import User
    from tests.factories import UserFactory

    user_id = UserFactory(db_session, name="Stored").id
    cache.delete(f"user_profile_{user_id}")
    db_session.expunge_all()

    with (
        patch("core.models.user.get_bot") as mock_get_bot,
        test_app.test_request_context("/api/v1/stats/"),
    ):
        test_app.preprocess_request()
        loaded = db_session.get(User, user_id)
        test_app.do_teardown_request()

    mock_get_bot.return_value.get_user.assert_not_called()
    assert loaded.name == "Stored"


@pytest.mark.parametrize("path", ADMIN_LIST_ROUTES)
def test_admin_view_requires_admin_user(client, path):
    with client.session_transaction() as sess:
        sess["user_id"] = "some_user"
        sess["is_admin"] = False

    response = client.get(path)
    assert response.status_code == 403


@pytest.mark.parametrize("path", ADMIN_LIST_ROUTES)
def test_admin_view_accessible_to_admin(admin_client, db_session, path):
    response = admin_client.get(path)
    assert response.status_code == 200


# -- Games -------------------------------------------------------------------


def test_admin_full_field_game_edit(admin_client, db_session, mock_csrf, default_system):
    game = GameFactory(db_session, status="open", system_id=default_system.id)
    data = {
        "name": "Edited By Admin",
        "slug": game.slug,
        "type": "campaign",
        "status": "closed",
        "gm_id": TEST_ADMIN_USER_ID,
        "system_id": str(default_system.id),
        "vtt_id": "",
        "length": "5 sessions",
        "session_length": "4.0",
        "date": "2026-03-01T20:00",
        "frequency": "weekly",
        "party_size": "6",
        "party_selection": "on",
        "open_to_viewers": "on",
        "xp": "beginners",
        "characters": "pregen",
        "restriction": "16+",
        "restriction_tags": "horreur, violence",
        "description": "A brand new description.",
        "complement": "",
        "class-action": "1",
        "class-investigation": "2",
        "class-interaction": "0",
        "class-horror": "2",
        "serious": "on",
        "epic": "on",
        "img": "",
        "channel": "",
        "msg_id": "",
        "role": "",
        "special_event_id": "",
    }
    response = admin_client.post(f"/admin/games/{game.id}/edit", data=data)
    assert response.status_code == 302
    db_session.refresh(game)
    assert game.name == "Edited By Admin"
    assert game.type == "campaign"
    assert game.status == "closed"
    assert game.party_size == 6
    assert game.party_selection is True
    assert game.open_to_viewers is True
    assert game.restriction == "16+"
    assert game.restriction_tags == "horreur, violence"
    assert game.classification == {
        "action": 1,
        "investigation": 2,
        "interaction": 0,
        "horror": 2,
    }
    assert sorted(game.ambience) == ["epic", "serious"]
    assert float(game.session_length) == 4.0


def test_admin_delete_game(admin_client, db_session, mock_csrf, default_system):
    game = GameFactory(db_session, system_id=default_system.id)
    game_id = game.id
    admin_client.post(f"/admin/games/{game_id}/delete")
    assert db_session.get(Game, game_id) is None


def test_admin_edit_game_lists_players_and_viewers(admin_client, db_session, default_system):
    from core.models import GameViewer

    game = GameFactory(db_session, system_id=default_system.id, open_to_viewers=True)
    player = UserFactory(db_session, name="Rostered Player")
    viewer = UserFactory(db_session, name="Following Viewer")
    game.players.append(player)
    db_session.add(GameViewer(game_id=game.id, user_id=viewer.id))
    db_session.flush()

    resp = admin_client.get(f"/admin/games/{game.id}/edit")

    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "Rostered Player" in body
    assert "Following Viewer" in body


def test_admin_add_game_player(
    admin_client, db_session, mock_csrf, mock_discord_lookups, default_system
):
    game = GameFactory(db_session, system_id=default_system.id, status="open")
    target = UserFactory(db_session)

    with patch("qm.views.admin.games.game_service.discord", MagicMock()):
        response = admin_client.post(
            f"/admin/games/{game.id}/players/add",
            data={"discord_id": target.id},
            follow_redirects=True,
        )

    assert response.status_code == 200
    assert "Joueur·euse ajouté·e." in response.get_data(as_text=True)
    db_session.refresh(game)
    assert target in game.players


def test_admin_add_player_to_archived_game(
    admin_client, db_session, mock_csrf, mock_discord_lookups, default_system
):
    """The admin can still correct an archived game's roster."""
    game = GameFactory(db_session, system_id=default_system.id, status="archived")
    target = UserFactory(db_session)

    response = admin_client.post(
        f"/admin/games/{game.id}/players/add",
        data={"discord_id": target.id},
        follow_redirects=True,
    )

    assert "Joueur·euse ajouté·e." in response.get_data(as_text=True)
    db_session.refresh(game)
    assert target in game.players
    assert game.status == "archived"


def test_admin_add_non_player_flashes_french_message(
    admin_client, db_session, mock_csrf, mock_discord_lookups, default_system
):
    game = GameFactory(db_session, system_id=default_system.id, status="open")
    target = UserFactory(db_session)
    mock_discord_lookups[target.id] = []

    response = admin_client.post(
        f"/admin/games/{game.id}/players/add",
        data={"discord_id": target.id},
        follow_redirects=True,
    )

    assert "joueur·euse sur le Discord" in response.get_data(as_text=True)


def test_admin_remove_game_player(admin_client, db_session, mock_csrf, default_system):
    game = GameFactory(db_session, system_id=default_system.id, status="open")
    player = UserFactory(db_session)
    game.players.append(player)
    db_session.flush()

    response = admin_client.post(
        f"/admin/games/{game.id}/players/{player.id}/remove", follow_redirects=True
    )

    assert response.status_code == 200
    assert "Joueur·euse retiré·e." in response.get_data(as_text=True)
    db_session.refresh(game)
    assert player not in game.players


def test_admin_remove_game_player_not_registered_flashes_french_message(
    admin_client, db_session, mock_csrf, default_system
):
    """Removing a non-registered player flashes French text, not raw English."""
    game = GameFactory(db_session, system_id=default_system.id, status="open")
    stranger = UserFactory(db_session)

    response = admin_client.post(
        f"/admin/games/{game.id}/players/{stranger.id}/remove", follow_redirects=True
    )

    body = response.data.decode()
    assert response.status_code == 200
    assert "est pas inscrite à cette partie" in body
    assert "is not registered" not in body


def test_admin_remove_game_viewer(admin_client, db_session, mock_csrf, default_system):
    from core.models import GameViewer

    game = GameFactory(db_session, system_id=default_system.id, open_to_viewers=True)
    viewer = UserFactory(db_session)
    db_session.add(GameViewer(game_id=game.id, user_id=viewer.id))
    db_session.flush()

    response = admin_client.post(
        f"/admin/games/{game.id}/viewers/{viewer.id}/remove", follow_redirects=True
    )

    assert response.status_code == 200
    assert "Spectateur·ice retiré·e." in response.get_data(as_text=True)
    assert db_session.get(GameViewer, (game.id, viewer.id)) is None


def test_award_game_trophies(admin_client, db_session, mock_csrf, default_system):
    """An admin can award trophies for an archived game that opted out."""
    game = GameFactory(
        db_session,
        system_id=default_system.id,
        type="oneshot",
        status="archived",
        trophies_awarded=False,
    )
    # The logged game_event needs a real user row (FK); admin_client's default
    # session user_id ("admin") is a fixture placeholder, not a seeded user.
    with admin_client.session_transaction() as sess:
        sess["user_id"] = TEST_ADMIN_USER_ID

    response = admin_client.post(f"/admin/games/{game.id}/award-trophies", follow_redirects=True)
    assert response.status_code == 200
    assert "Badges distribués." in response.data.decode()
    db_session.refresh(game)
    assert game.trophies_awarded is True

    event = (
        db_session.query(GameEvent)
        .filter_by(game_id=game.id, action="edit")
        .order_by(GameEvent.id.desc())
        .first()
    )
    assert event is not None
    assert event.user_id == TEST_ADMIN_USER_ID


def test_award_game_trophies_already_awarded_flashes(
    admin_client, db_session, mock_csrf, default_system
):
    game = GameFactory(
        db_session,
        system_id=default_system.id,
        status="archived",
        trophies_awarded=True,
    )
    response = admin_client.post(f"/admin/games/{game.id}/award-trophies", follow_redirects=True)
    assert response.status_code == 200
    assert "déjà été distribués" in response.data.decode()


def test_award_game_trophies_failure_flashes_and_does_not_persist(
    admin_client, db_session, mock_csrf, default_system
):
    """A trophy-award failure flashes an error and leaves trophies_awarded=False."""
    game = GameFactory(
        db_session,
        system_id=default_system.id,
        type="oneshot",
        status="archived",
        trophies_awarded=False,
    )
    mock_trophy_service = MagicMock()
    mock_trophy_service.award.side_effect = Exception("Trophy DB error")

    with patch("qm.views.admin.games.game_service.trophy_service", mock_trophy_service):
        response = admin_client.post(
            f"/admin/games/{game.id}/award-trophies", follow_redirects=True
        )

    assert response.status_code == 200
    assert "n&#39;ont pas pu être distribués" in response.data.decode()
    db_session.refresh(game)
    assert game.trophies_awarded is False


def test_award_game_trophies_not_archived_flashes(
    admin_client, db_session, mock_csrf, default_system
):
    game = GameFactory(
        db_session,
        system_id=default_system.id,
        status="open",
        trophies_awarded=False,
    )
    response = admin_client.post(f"/admin/games/{game.id}/award-trophies", follow_redirects=True)
    assert response.status_code == 200
    assert "doit être archivée" in response.data.decode()
    db_session.refresh(game)
    assert game.trophies_awarded is False


def test_games_list_shows_award_button_when_archived_and_unawarded(
    admin_client, db_session, default_system
):
    game = GameFactory(
        db_session, system_id=default_system.id, status="archived", trophies_awarded=False
    )
    response = admin_client.get("/admin/games/")
    body = response.data.decode()
    assert response.status_code == 200
    assert f"/admin/games/{game.id}/award-trophies" in body
    assert f"/admin/games/{game.id}/revoke-trophies" not in body


def test_games_list_shows_awarded_badge_once_trophies_awarded(
    admin_client, db_session, default_system
):
    game = GameFactory(
        db_session, system_id=default_system.id, status="archived", trophies_awarded=True
    )
    response = admin_client.get("/admin/games/")
    body = response.data.decode()
    assert response.status_code == 200
    assert f"/admin/games/{game.id}/award-trophies" not in body
    assert f"/admin/games/{game.id}/revoke-trophies" in body
    assert "Badges distribués" in body


def test_games_list_hides_award_control_before_archiving(admin_client, db_session, default_system):
    game = GameFactory(
        db_session, system_id=default_system.id, status="open", trophies_awarded=False
    )
    response = admin_client.get("/admin/games/")
    body = response.data.decode()
    assert response.status_code == 200
    assert f"/admin/games/{game.id}/award-trophies" not in body
    assert f"/admin/games/{game.id}/revoke-trophies" not in body


def test_revoke_game_trophies(admin_client, db_session, mock_csrf, default_system):
    """An admin can revoke trophies previously awarded for an archived game."""
    game = GameFactory(
        db_session,
        system_id=default_system.id,
        type="oneshot",
        status="archived",
        trophies_awarded=True,
    )
    with admin_client.session_transaction() as sess:
        sess["user_id"] = TEST_ADMIN_USER_ID

    response = admin_client.post(f"/admin/games/{game.id}/revoke-trophies", follow_redirects=True)
    assert response.status_code == 200
    assert "Badges retirés." in response.data.decode()
    db_session.refresh(game)
    assert game.trophies_awarded is False

    event = (
        db_session.query(GameEvent)
        .filter_by(game_id=game.id, action="edit")
        .order_by(GameEvent.id.desc())
        .first()
    )
    assert event is not None
    assert event.user_id == TEST_ADMIN_USER_ID


def test_revoke_game_trophies_not_awarded_flashes(
    admin_client, db_session, mock_csrf, default_system
):
    game = GameFactory(
        db_session,
        system_id=default_system.id,
        status="archived",
        trophies_awarded=False,
    )
    response = admin_client.post(f"/admin/games/{game.id}/revoke-trophies", follow_redirects=True)
    assert response.status_code == 200
    assert "pas été distribués" in response.data.decode()


def test_revoke_game_trophies_not_archived_flashes(
    admin_client, db_session, mock_csrf, default_system
):
    game = GameFactory(
        db_session,
        system_id=default_system.id,
        status="open",
        trophies_awarded=False,
    )
    response = admin_client.post(f"/admin/games/{game.id}/revoke-trophies", follow_redirects=True)
    assert response.status_code == 200
    assert "doit être archivée" in response.data.decode()


# -- Search & pagination -----------------------------------------------------


def test_list_search_filters_results(admin_client, db_session, mock_csrf, default_system):
    """A simple list view filters rows by the ``q`` query parameter."""
    token = uuid4().hex[:10]
    match = GameFactory(db_session, name=f"Matching {token}", system_id=default_system.id)
    other = GameFactory(
        db_session, name=f"Unrelated {uuid4().hex[:10]}", system_id=default_system.id
    )

    response = admin_client.get(f"/admin/games/?q={token}")
    body = response.data.decode()

    assert response.status_code == 200
    assert match.name in body
    assert other.name not in body


# -- Granular permissions (RBAC) ---------------------------------------------


def _delegated_client(test_app, permissions):
    """Return a client whose session is a non-admin holding ``permissions``."""
    client = test_app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = "delegate"
        sess["is_admin"] = False
        sess["permissions"] = list(permissions)
    return client


def test_delegated_user_reaches_granted_section(test_app, db_session):
    """A non-admin with media.upload can open the media library."""
    client = _delegated_client(test_app, ["media.upload"])
    assert client.get("/admin/media/").status_code == 200


def test_delegated_user_blocked_from_other_section(test_app, db_session):
    """A non-admin with only media.upload is blocked from the site pages."""
    client = _delegated_client(test_app, ["media.upload"])
    assert client.get("/admin/site/pages/").status_code == 403


def test_delegated_user_blocked_from_admin_only_section(test_app, db_session):
    """A delegated user cannot reach admin-only sections (the raw games editor)."""
    client = _delegated_client(test_app, ["media.upload"])
    assert client.get("/admin/games/").status_code == 403


def test_user_without_grants_bounced_from_admin(test_app, db_session):
    """A logged-in user with no grants cannot reach the admin panel at all."""
    client = _delegated_client(test_app, [])
    assert client.get("/admin/media/").status_code == 403


def test_delegated_sidebar_lists_only_granted_sections(test_app, db_session):
    """The admin sidebar for a delegated user shows only their sections."""
    client = _delegated_client(test_app, ["media.upload"])
    body = client.get("/admin/media/").data.decode()
    assert 'href="/admin/media/"' in body
    assert 'href="/admin/systems/"' not in body
    assert 'href="/admin/settings/"' not in body


def test_delegated_menu_shows_only_groups_with_sections(test_app, db_session):
    """Groups without any granted section are hidden from a delegated user."""
    client = _delegated_client(test_app, ["media.upload"])
    body = client.get("/admin/media/").data.decode()
    assert '<li class="menu-title">Site</li>' in body
    assert '<li class="menu-title">Parties</li>' not in body
    assert '<li class="menu-title">Communauté</li>' not in body


def test_sidebar_highlights_the_section_of_a_sub_page(admin_client, db_session):
    """A section stays highlighted on its sub-pages, the longest match winning."""
    body = admin_client.get("/admin/site/redirects/").data.decode()
    current = body.split('aria-current="page"')[0].rsplit("<a ", 1)[1]
    assert 'href="/admin/site/pages/"' in current


def test_active_admin_href_picks_the_longest_prefix():
    """The highlight goes to the deepest section path, ``active_on`` prefixes included."""
    from qm.views.admin import active_admin_href

    assert active_admin_href("/admin/discord/tasks/3/retry") == "/admin/discord/tasks/"
    assert active_admin_href("/admin/discord/compose") == "/admin/discord/"
    assert active_admin_href("/admin/site/redirects/") == "/admin/site/pages/"
    assert active_admin_href("/admin/") is None


def test_visible_admin_groups_filters_sections():
    """Sections are filtered per permission and empty groups dropped."""
    from qm.views.admin import ADMIN_GROUPS, visible_admin_groups

    assert visible_admin_groups(True, []) == ADMIN_GROUPS
    groups = visible_admin_groups(False, ["app_log.view"])
    assert [g["label"] for g in groups] == ["Système"]
    assert [s["href"] for s in groups[0]["sections"]] == ["/admin/app-logs/"]

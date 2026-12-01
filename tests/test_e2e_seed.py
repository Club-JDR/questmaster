"""Tests for the E2E fixture command (``qm/e2e.py``, ``QM_E2E=1`` only)."""

import json
from datetime import timedelta
from uuid import uuid4

from config.constants import BADGE_CAMPAIGN_ID, DISCORD_CATEGORY_AUTO_THRESHOLD_DEFAULT
from core.models import (
    Channel,
    DiscordTask,
    Game,
    GameViewer,
    Infraction,
    Media,
    Page,
    PermissionGrant,
    Post,
    Redirect,
    SpecialEvent,
    System,
    Trophy,
    User,
    UserTrophy,
    Vtt,
)
from core.services.api_auth import ApiAuthService
from core.services.setting import SettingsService
from core.services.special_event import SpecialEventService
from core.services.trophy import TrophyService
from core.utils.timezone import now_utc
from qm.e2e import (
    ADMIN,
    ADMIN_REDIRECT_PREFIX,
    ADMIN_ROW_PREFIX,
    ADMIN_SESSIONS,
    AUDIT_DESCRIPTION,
    CATEGORY,
    DISCORD_CATEGORIES,
    DISCORD_GAMES,
    FORM_GAME_PREFIX,
    GAME_SLUG,
    GM,
    GM_GAME_SLUG,
    GM_SESSIONS,
    GRANTEE_ID,
    LIFE_GAMES,
    MEMBER,
    OPEN_GAME_SLUG,
    OUTPUT_PREFIX,
    PLAYER,
    SITE_PAGE,
    SITE_POST,
    SITE_SUBPAGE,
    SYSTEM_NAME,
    VOLUNTEER,
    VOLUNTEER_GRANTS,
    VOLUNTEER_SESSIONS,
    VTT_NAME,
    e2e_seed,
    e2e_session_soon,
)
from tests.factories import GameSessionFactory, UserFactory


def _seed(test_app, *args: str) -> dict:
    result = test_app.test_cli_runner().invoke(e2e_seed, list(args))
    assert result.exit_code == 0, result.output
    line = next(li for li in result.output.splitlines() if li.startswith(OUTPUT_PREFIX))
    return json.loads(line.removeprefix(OUTPUT_PREFIX))


def test_not_registered_outside_e2e_mode(test_app):
    assert "e2e-seed" not in test_app.cli.commands


def test_seed_opens_a_player_session_and_ranks_the_fixtures(test_app, db_session):
    first = _seed(test_app)
    seeded = _seed(test_app, "--sessions", "2")  # idempotent: reuses the same rows

    assert seeded["event"] == first["event"]
    assert seeded["system"] == {**first["system"], "name": SYSTEM_NAME}
    assert len(seeded["tokens"]) == 2
    for token in seeded["tokens"]:  # independent sessions
        user, _issued = ApiAuthService().rotate(token)
        assert user.id == PLAYER["id"] and user.is_player

    boards = TrophyService().get_badge_leaderboards()
    assert {"id": PLAYER["id"], "count": 7} in [
        {"id": e["user"]["id"], "count": e["count"]} for e in boards["oneshot_players"]
    ]
    events = SpecialEventService()
    event = events.get_leaderboard_data(seeded["event"]["id"])
    assert [e["user"]["name"] for e in event["players"]] == [PLAYER["name"]]
    assert [e["user"]["name"] for e in event["gms"]] == [GM["name"]]
    # One session this month (calendar, stats), not one per run.
    game = db_session.query(Game).filter_by(slug=GAME_SLUG).one()
    assert len(game.sessions) == 1
    # One audit-trail row by the GM (admin audit page), not one per run.
    audit = [e for e in game.events if e.description == AUDIT_DESCRIPTION]
    assert [(e.action, e.user_id) for e in audit] == [("create", GM["id"])]
    # One failed outbox task, replaced on each seed (the admin tasks page acts on it).
    tasks = db_session.query(DiscordTask).filter(DiscordTask.payload.contains({"e2e": True})).all()
    assert [(t.id, t.status, t.game_id) for t in tasks] == [
        (seeded["outboxTask"]["id"], "failed", game.id)
    ]
    # The game lists' open game: one row, still ahead, the player registered.
    open_game = db_session.query(Game).filter_by(slug=OPEN_GAME_SLUG).one()
    assert seeded["openGame"]["slug"] == OPEN_GAME_SLUG
    assert open_game.status == "open" and open_game.date > now_utc()
    assert [player.id for player in open_game.players] == [PLAYER["id"]]
    # The GM's campaign (game page scenario): reset to open, empty, ahead, on each seed.
    assert seeded["gmGame"]["slug"] == GM_GAME_SLUG
    gm_game = db_session.query(Game).filter_by(slug=GM_GAME_SLUG).one()
    assert (gm_game.status, gm_game.gm_id, gm_game.sessions) == ("open", GM["id"], [])
    assert gm_game.date > now_utc()
    assert len(seeded["gmTokens"]) == GM_SESSIONS
    user, _issued = ApiAuthService().rotate(seeded["gmTokens"][0])
    assert user.id == GM["id"] and user.is_gm
    # What the game form scenario left is gone: its drafts and the GM's preferences.
    leftover = Game(
        name=f"{FORM_GAME_PREFIX}abc",
        slug="e2e-annonce-abc",
        type="oneshot",
        length="1 session",
        gm_id=GM["id"],
        system_id=gm_game.system_id,
        description="d",
        restriction="all",
        party_size=4,
        xp="all",
        date=now_utc(),
        session_length=3,
        characters="with_gm",
        status="draft",
    )
    db_session.add(leftover)
    db_session.get(User, GM["id"]).game_defaults = {"party_size": 6}
    db_session.flush()
    _seed(test_app)
    assert db_session.query(Game).filter_by(slug="e2e-annonce-abc").first() is None
    assert db_session.get(User, GM["id"]).game_defaults is None
    # Rolled back after the test, and ids restart at each run: leave no cached leaderboard.
    TrophyService.clear_leaderboard_cache()
    events.clear_leaderboard_cache()


def test_seed_opens_admin_sessions_and_forgets_admin_rows(test_app, db_session):
    """The admin scenarios' sessions are a live admin's; what they created goes on each seed."""
    db_session.add_all(
        [
            System(name=f"{ADMIN_ROW_PREFIX}système"),
            Vtt(name=f"{ADMIN_ROW_PREFIX}vtt"),
            SpecialEvent(name=f"{ADMIN_ROW_PREFIX}événement"),
        ]
    )
    badge = Trophy(name=f"{ADMIN_ROW_PREFIX}badge")
    db_session.add(badge)
    db_session.flush()
    db_session.add(UserTrophy(user_id=UserFactory(db_session).id, trophy_id=badge.id, quantity=2))
    db_session.add(
        PermissionGrant(permission_key="vtt.manage", subject_type="user", subject_id=GRANTEE_ID)
    )
    db_session.flush()
    SettingsService().add_post_channel(f"{ADMIN_ROW_PREFIX}salon", "100000000000000030")
    db_session.add_all(
        [
            Page(title=f"{ADMIN_ROW_PREFIX}page", slug="e2e-admin-page"),
            Post(title=f"{ADMIN_ROW_PREFIX}article", slug="e2e-admin-article"),
            Redirect(source_path=f"{ADMIN_REDIRECT_PREFIX}old/", target_url="/", status_code=301),
            Media(
                original_name="e2e.pdf",
                path=f"e2e/{uuid4().hex}.pdf",
                mime="application/pdf",
                kind="document",
                size=3,
                alt_text=f"{ADMIN_ROW_PREFIX}document",
            ),
        ]
    )
    db_session.flush()

    seeded = _seed(test_app)

    assert seeded["admin"] == ADMIN
    assert len(seeded["adminTokens"]) == ADMIN_SESSIONS
    user, _issued = ApiAuthService().rotate(seeded["adminTokens"][0])
    user.refresh_roles()
    assert user.id == ADMIN["id"] and user.is_admin and not user.is_gm
    for model in (System, Vtt, SpecialEvent, Trophy):
        assert db_session.query(model).filter(model.name.startswith(ADMIN_ROW_PREFIX)).count() == 0
    assert db_session.query(PermissionGrant).filter_by(subject_id=GRANTEE_ID).count() == 0
    assert seeded["grantee"] == {"id": GRANTEE_ID}
    assert not SettingsService().is_post_channel("100000000000000030")
    for model in (Page, Post):
        assert (
            db_session.query(model).filter(model.title.startswith(ADMIN_ROW_PREFIX)).count() == 0
        )
    assert db_session.query(Media).filter(Media.alt_text.startswith(ADMIN_ROW_PREFIX)).count() == 0
    assert (
        db_session.query(Redirect)
        .filter(Redirect.source_path.startswith(ADMIN_REDIRECT_PREFIX))
        .count()
        == 0
    )
    # Rolled back after the test, and ids restart at each run: leave no cached leaderboard.
    TrophyService.clear_leaderboard_cache()
    SpecialEventService().clear_leaderboard_cache()


def test_seed_resets_the_category_and_its_settings(test_app, db_session):
    """The admin scenario edits the category and the threshold: both go back on each seed."""
    settings = SettingsService()
    settings.set_category_auto_threshold(3)
    _seed(test_app)
    category = db_session.get(Channel, CATEGORY["id"])
    category.size = 40
    db_session.flush()

    seeded = _seed(test_app)

    assert seeded["category"] == CATEGORY
    db_session.refresh(category)
    assert (category.type, category.size) == (CATEGORY["type"], CATEGORY["size"])
    assert (
        SettingsService().get_category_auto_threshold() == DISCORD_CATEGORY_AUTO_THRESHOLD_DEFAULT
    )


def test_seed_resets_the_member(test_app, db_session):
    """The admin users scenario renames the member and marks it inactive: undone on each seed."""
    _seed(test_app)
    member = db_session.get(User, MEMBER["id"])
    member.name, member.not_player_as_of, member.can_post_games = "Renommé", now_utc(), False
    db_session.add(Infraction(user_id=member.id, reason="E2E", severity=1))
    db_session.flush()

    seeded = _seed(test_app)

    assert seeded["member"] == MEMBER
    db_session.refresh(member)
    assert (member.name, member.not_player_as_of, member.can_post_games) == (
        MEMBER["name"],
        None,
        True,
    )
    assert db_session.query(Infraction).filter_by(user_id=MEMBER["id"]).count() == 0


def test_seed_makes_the_discord_games_again(test_app, db_session):
    """The Discord scenarios publish, rename and fill their games: drafts again on each seed."""
    first = _seed(test_app)["discordGames"]
    assert set(first) == set(DISCORD_GAMES)
    game = db_session.query(Game).filter_by(slug=first["journey"]["slug"]).one()
    game.slug, game.name, game.status = "renomme", game.name + " bis", "open"
    game.channel, game.role, game.msg_id = "1", "2", "3"
    game.players.append(db_session.get(User, PLAYER["id"]))
    GameSessionFactory(db_session, game_id=game.id)
    db_session.add(DiscordTask(task_type="game_embed", payload={}, game_id=game.id))
    category = db_session.get(Channel, DISCORD_CATEGORIES["campaign"])
    category.size = 4
    db_session.flush()

    assert _seed(test_app)["discordGames"] == first

    assert db_session.query(Game).filter_by(slug="renomme").count() == 0
    game = db_session.query(Game).filter_by(slug=first["journey"]["slug"]).one()
    assert (game.status, game.channel, game.role, game.msg_id) == ("draft", None, None, None)
    assert (game.players, game.sessions) == ([], [])
    db_session.refresh(category)
    assert category.size == 0


def test_seed_resets_the_lifecycle_games(test_app, db_session):
    """The roster and lifecycle scenarios fill, follow and archive their games: undone."""
    first = _seed(test_app)["lifeGames"]
    assert {key: game["slug"] for key, game in first.items()} == {
        key: slug for key, (slug, *_rest) in LIFE_GAMES.items()
    }
    slugs = {key: game["slug"] for key, game in first.items()}
    archived = db_session.query(Game).filter_by(slug=slugs["toArchive"]).one()
    archived.status, archived.trophies_awarded = "archived", True
    db_session.add(UserTrophy(user_id=PLAYER["id"], trophy_id=BADGE_CAMPAIGN_ID, quantity=1))
    full = db_session.query(Game).filter_by(slug=slugs["lastSeat"]).one()
    full.status = "closed"
    full.players.append(db_session.get(User, PLAYER["id"]))
    followed = db_session.query(Game).filter_by(slug=slugs["sameEvening"]).one()
    db_session.add(GameViewer(game_id=followed.id, user_id=ADMIN["id"]))
    db_session.flush()

    assert _seed(test_app)["lifeGames"] == first

    for game in (archived, full, followed):
        db_session.refresh(game)
    assert (archived.status, archived.trophies_awarded) == ("open", False)
    assert [player.id for player in archived.players] == [PLAYER["id"]]
    assert len(archived.sessions) == 1 and archived.sessions[0].end < now_utc()
    agenda = db_session.query(Game).filter_by(slug=slugs["agenda"]).one()
    assert len(agenda.sessions) == 1 and agenda.sessions[0].start > now_utc()
    assert (full.status, full.players, full.party_size) == ("open", [], 1)
    assert db_session.query(GameViewer).filter_by(game_id=followed.id).count() == 0
    assert followed.date == db_session.query(Game).filter_by(slug=OPEN_GAME_SLUG).one().date
    assert full.length == "1 session"
    open_game = db_session.query(Game).filter_by(slug=OPEN_GAME_SLUG).one()
    assert db_session.get(Vtt, open_game.vtt_id).name == VTT_NAME
    to_schedule = db_session.query(Game).filter_by(slug=slugs["toSchedule"]).one()
    assert (to_schedule.type, to_schedule.players) == ("campaign", [])
    draft = db_session.query(Game).filter_by(slug=slugs["hiddenDraft"]).one()
    assert (draft.status, draft.gm_id) == ("draft", GM["id"])
    assert (
        db_session.query(UserTrophy)
        .filter_by(user_id=PLAYER["id"], trophy_id=BADGE_CAMPAIGN_ID)
        .count()
        == 0
    )


def test_seed_forgets_published_form_games(test_app, db_session):
    """A clone or a branched one-shot is published: forgotten like a draft."""
    seeded = _seed(test_app)
    branched = Game(
        name=f"{FORM_GAME_PREFIX}branché",
        slug="e2e-annonce-branche",
        type="oneshot",
        length="3h",
        gm_id=GM["id"],
        system_id=seeded["system"]["id"],
        description="d",
        restriction="all",
        party_size=4,
        xp="all",
        date=now_utc(),
        session_length=3,
        characters="with_gm",
        status="closed",
    )
    branched.players.append(db_session.get(User, PLAYER["id"]))
    db_session.add(branched)
    db_session.flush()
    GameSessionFactory(db_session, game_id=branched.id)

    _seed(test_app)

    assert db_session.query(Game).filter_by(slug="e2e-annonce-branche").count() == 0


def test_seed_gives_the_volunteer_its_grants_and_sessions(test_app, db_session):
    """The volunteer: a GM blocked from posting, with two capabilities, granted again."""
    _seed(test_app)
    db_session.add(
        PermissionGrant(
            permission_key="system.manage", subject_type="user", subject_id=VOLUNTEER["id"]
        )
    )
    db_session.get(User, VOLUNTEER["id"]).can_post_games = True
    db_session.flush()

    seeded = _seed(test_app)

    assert seeded["volunteer"] == VOLUNTEER
    assert len(seeded["volunteerTokens"]) == VOLUNTEER_SESSIONS
    grants = db_session.query(PermissionGrant).filter_by(subject_id=VOLUNTEER["id"]).all()
    assert sorted(grant.permission_key for grant in grants) == sorted(VOLUNTEER_GRANTS)
    volunteer = db_session.get(User, VOLUNTEER["id"])
    db_session.refresh(volunteer)
    assert not volunteer.can_post_games


def test_seed_publishes_the_site_content(test_app, db_session):
    """The public site's suite reads a page in the menu, its sub-page and an article."""
    _seed(test_app)
    post = db_session.query(Post).filter_by(slug=SITE_POST["slug"]).one()
    post.status = "draft"
    db_session.flush()

    _seed(test_app)

    parent = db_session.query(Page).filter_by(slug=SITE_PAGE["slug"], parent_id=None).one()
    child = db_session.query(Page).filter_by(slug=SITE_SUBPAGE["slug"]).one()
    assert (parent.status, parent.show_in_menu) == ("published", True)
    assert (child.parent_id, child.status, child.show_in_menu) == (parent.id, "published", True)
    db_session.refresh(post)
    assert post.status == "published" and post.published_at < now_utc()


def test_session_soon_moves_the_next_session_into_the_reminder_horizon(test_app, db_session):
    """The reminder scenario does not wait a day: the next session is two hours away."""
    seeded = _seed(test_app)
    game = db_session.query(Game).filter_by(slug=seeded["lifeGames"]["toSchedule"]["slug"]).one()
    now = now_utc()
    later = GameSessionFactory(db_session, game_id=game.id)
    later.start, later.end = now + timedelta(days=9), now + timedelta(days=9, hours=3)
    sooner = GameSessionFactory(db_session, game_id=game.id)
    sooner.start, sooner.end = now + timedelta(days=5), now + timedelta(days=5, hours=2)
    db_session.flush()

    result = test_app.test_cli_runner().invoke(e2e_session_soon, [game.slug])

    assert result.exit_code == 0, result.output
    assert now_utc() < sooner.start < now_utc() + timedelta(hours=3)
    assert sooner.end - sooner.start == timedelta(hours=2)
    assert later.start > now_utc() + timedelta(days=8)


def test_session_soon_refuses_a_game_without_upcoming_session(test_app, db_session):
    seeded = _seed(test_app)

    result = test_app.test_cli_runner().invoke(
        e2e_session_soon, [seeded["lifeGames"]["toSchedule"]["slug"]]
    )

    assert result.exit_code != 0
    assert "No upcoming session to remind" in result.output

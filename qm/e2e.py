"""Fixtures for the browser end-to-end suite (``e2e/``, Playwright). Never in production.

``flask e2e-seed`` is only registered when ``QM_E2E=1`` (the E2E compose
override sets it). It writes a small, idempotent data set, makes the fake
fixture users look like club members to the Discord-backed code paths (role and
profile caches primed, so no real Discord account is involved), and opens API
sessions for the player and the GM: the printed refresh token is the cookie the browser
would hold after a Discord login, which an automated browser cannot do.

Writes go straight through the models: this is fixture tooling, like
``core.extensions._seed_test_data``, not a user action.
"""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import click
from flask import current_app
from flask.cli import with_appcontext

from config.constants import (
    API_REFRESH_COOKIE_PATH,
    BADGE_CAMPAIGN_GM_ID,
    BADGE_OS_GM_ID,
    BADGE_OS_ID,
    DEFAULT_AVATAR,
)
from core.extensions import cache, db
from core.models import (
    AppSetting,
    Channel,
    DiscordTask,
    Game,
    GameEvent,
    GameSession,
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
    UserSystemInterest,
    Vtt,
)
from core.models.trophy import UserTrophy
from core.services.api_auth import ApiAuthService
from core.services.game import GameService
from core.services.media import MediaService
from core.services.setting import (
    CATEGORY_AUTO_THRESHOLD_KEY,
    CATEGORY_NAME_TEMPLATES_KEY,
    SettingsService,
)
from core.services.special_event import SpecialEventService
from core.services.stats import StatsService
from core.services.trophy import TrophyService
from core.web.refresh_cookie import refresh_cookie_name

# Fake Discord ids, far from real snowflakes' current range.
PLAYER = {"id": "100000000000000001", "name": "E2E Joueuse", "username": "e2e-joueuse"}
GM = {"id": "100000000000000002", "name": "E2E Meneur", "username": "e2e-meneur"}
ADMIN = {"id": "100000000000000003", "name": "E2E Admin", "username": "e2e-admin"}
# A member the admin users scenario edits (no session, no cached profile): reset on each seed.
MEMBER = {"id": "100000000000000004", "name": "E2E Membre", "username": "e2e-membre"}
EVENT_NAME = "E2E Nuit des Dés"
SYSTEM_NAME = "E2E Système"
GAME_SLUG = "e2e-partie-de-l-evenement"
GAME_NAME = "E2E Partie de l'événement"
AUDIT_DESCRIPTION = "Annonce E2E créée (audit)."
OUTBOX_ERROR = "DiscordAPIError: [403] Missing Permissions (E2E)"
# A tracked Discord category (admin categories page): type and size reset on each seed.
CATEGORY = {"id": "100000000000000010", "type": "oneshot", "size": 3}
# The Discord user the admin permissions scenario grants a capability to (no account):
# its grants are deleted on each seed.
GRANTEE_ID = "100000000000000020"
OPEN_GAME_SLUG = "e2e-partie-ouverte"
OPEN_GAME_NAME = "E2E Partie ouverte"
GM_GAME_SLUG = "e2e-campagne-du-meneur"
GM_GAME_NAME = "E2E Campagne du meneur"
# Games the game form scenario creates (e2e/game-form.spec.ts), deleted on each seed.
FORM_GAME_PREFIX = "E2E Annonce "
# Systems, VTTs and events the admin scenarios create (e2e/admin.spec.ts), deleted on each seed.
ADMIN_ROW_PREFIX = "E2E Admin "
# Redirections the admin site scenario creates (their source path), deleted on each seed.
ADMIN_REDIRECT_PREFIX = "/e2e-admin-"
BADGES = (  # (user, badge, quantity): who ranks where on the global leaderboards
    (PLAYER, BADGE_OS_ID, 7),
    (GM, BADGE_OS_GM_ID, 5),
    (GM, BADGE_CAMPAIGN_GM_ID, 2),
)
# The GM's sessions (the game page scenarios logged in as the GM).
GM_SESSIONS = 20
# The admin's sessions (the admin scenarios).
ADMIN_SESSIONS = 48
# Prefix of the output line Playwright reads (app logs may share stdout).
OUTPUT_PREFIX = "E2E_SESSION="
# Long enough for a CI run; the seed is re-run before each suite anyway.
CACHE_SECONDS = 6 * 3600


def _ensure_user(data: dict) -> User:
    user = db.session.get(User, data["id"])
    if user is None:
        user = User(id=data["id"], name=data["name"], username=data["username"])
        db.session.add(user)
    return user


def _reset_member() -> User:
    """The member the admin users scenario renames and marks inactive, back as seeded.

    The moderation scenario warns it: its infractions go too.
    """
    member = _ensure_user(MEMBER)
    db.session.query(Infraction).filter_by(user_id=MEMBER["id"]).delete(synchronize_session=False)
    member.name, member.not_player_as_of, member.can_post_games = MEMBER["name"], None, True
    return member


def _ensure_badges() -> None:
    for user, badge_id, quantity in BADGES:
        row = (
            db.session.query(UserTrophy).filter_by(user_id=user["id"], trophy_id=badge_id).first()
        )
        if row is None:
            db.session.add(UserTrophy(user_id=user["id"], trophy_id=badge_id, quantity=quantity))
        else:
            row.quantity = quantity


def _ensure_session_this_month(game: Game) -> None:
    """A session of the game in the current month (calendar and stats pages).

    Noon UTC of today: the same calendar day in Europe/Paris, whatever the hour.
    """
    now = datetime.now(UTC)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if any(session.start >= month_start for session in game.sessions):
        return
    start = now.replace(hour=12, minute=0, second=0, microsecond=0)
    db.session.add(GameSession(game_id=game.id, start=start, end=start + timedelta(hours=3)))


def _ensure_event_game() -> tuple[SpecialEvent, System]:
    event = db.session.query(SpecialEvent).filter_by(name=EVENT_NAME).first()
    if event is None:
        event = SpecialEvent(name=EVENT_NAME, emoji="🎲", color=0x6B4FA3, active=True)
        db.session.add(event)
    system = db.session.query(System).filter_by(name=SYSTEM_NAME).first()
    if system is None:
        system = System(name=SYSTEM_NAME)
        db.session.add(system)
    db.session.flush()
    game = db.session.query(Game).filter_by(slug=GAME_SLUG).first()
    if game is None:
        game = Game(
            name=GAME_NAME,
            slug=GAME_SLUG,
            type="oneshot",
            length="3h",
            gm_id=GM["id"],
            system_id=system.id,
            description="Partie de test (suite E2E).",
            restriction="all",
            party_size=4,
            xp="all",
            date=datetime(2026, 10, 31, 20, 0, tzinfo=UTC),
            session_length=Decimal("3.0"),
            characters="self",
            status="archived",
            special_event_id=event.id,
            trophies_awarded=True,
        )
        game.players.append(db.session.get(User, PLAYER["id"]))
        db.session.add(game)
        db.session.flush()
    _ensure_session_this_month(game)
    _ensure_audit_event(game)
    return event, system


def _ensure_audit_event(game: Game) -> None:
    """The GM's "create" in the games' audit trail (the admin audit page)."""
    exists = (
        db.session.query(GameEvent)
        .filter_by(game_id=game.id, description=AUDIT_DESCRIPTION)
        .first()
    )
    if exists is None:
        db.session.add(
            GameEvent(
                action="create", game_id=game.id, description=AUDIT_DESCRIPTION, user_id=GM["id"]
            )
        )


def _reset_outbox_task(game: Game) -> DiscordTask:
    """One failed outbox task on the event game, new on each seed (admin tasks page).

    Marked ``{"e2e": true}`` in its payload. The E2E stack runs no scheduler, so
    a retried task stays pending.
    """
    db.session.query(DiscordTask).filter(DiscordTask.payload.contains({"e2e": True})).delete(
        synchronize_session=False
    )
    task = DiscordTask(
        task_type="game_embed",
        payload={"e2e": True, "embed_type": "annonce"},
        game_id=game.id,
        status="failed",
        attempts=8,
        last_error=OUTBOX_ERROR,
    )
    db.session.add(task)
    db.session.flush()
    return task


def _reset_category() -> Channel:
    """The E2E category back to its type and size, the category settings to their defaults.

    The admin scenario edits, then stops tracking, this category and changes the
    threshold. Creating and recounting write to Discord, which the stack has not:
    ``tests/api/test_admin_categories_live.py`` runs them on the Discord test server.
    """
    category = db.session.get(Channel, CATEGORY["id"])
    if category is None:
        category = Channel(id=CATEGORY["id"])
        db.session.add(category)
    category.type, category.size = CATEGORY["type"], CATEGORY["size"]
    db.session.query(AppSetting).filter(
        AppSetting.key.in_([CATEGORY_AUTO_THRESHOLD_KEY, CATEGORY_NAME_TEMPLATES_KEY])
    ).delete(synchronize_session=False)
    db.session.flush()
    return category


def _ensure_open_game(system: System) -> Game:
    """An open one-shot outside the event, a month ahead (the game lists' default view).

    Its date moves forward on each seed, so it never falls in the past.
    """
    game = db.session.query(Game).filter_by(slug=OPEN_GAME_SLUG).first()
    if game is None:
        game = Game(
            name=OPEN_GAME_NAME,
            slug=OPEN_GAME_SLUG,
            type="oneshot",
            length="4h",
            gm_id=GM["id"],
            system_id=system.id,
            description="Partie ouverte de test (suite E2E).",
            restriction="16+",
            restriction_tags="enquête, folie",
            party_size=5,
            xp="all",
            session_length=Decimal("4.0"),
            characters="pregen",
            status="open",
            open_to_viewers=True,
        )
        game.players.append(db.session.get(User, PLAYER["id"]))
        db.session.add(game)
    game.date = datetime.now(UTC).replace(hour=19, minute=0, second=0, microsecond=0) + timedelta(
        days=30
    )
    return game


def _ensure_gm_game(system: System) -> Game:
    """The GM's campaign the game page scenario manages, reset on each seed.

    Open, with no player and no session, a fortnight ahead: the scenario adds
    and removes a session and closes/reopens registrations on it, and no other
    scenario reads it.
    """
    game = db.session.query(Game).filter_by(slug=GM_GAME_SLUG).first()
    if game is None:
        game = Game(
            name=GM_GAME_NAME,
            slug=GM_GAME_SLUG,
            type="campaign",
            length="3 sessions",
            gm_id=GM["id"],
            system_id=system.id,
            description="Campagne de test (suite E2E), gérée par **le meneur**.",
            restriction="all",
            party_size=4,
            xp="all",
            session_length=Decimal("3.0"),
            frequency="weekly",
            characters="with_gm",
        )
        db.session.add(game)
    game.status = "open"
    game.players = []
    for session in list(game.sessions):
        db.session.delete(session)
    game.date = datetime.now(UTC).replace(hour=19, minute=0, second=0, microsecond=0) + timedelta(
        days=14
    )
    return game


def _reset_gm_forms(gm: User) -> None:
    """Forget what the game form scenario left: its games and the GM's preferences."""
    gm.game_defaults = None
    service = GameService()
    leftovers = db.session.query(Game).filter(
        Game.gm_id == gm.id, Game.name.startswith(FORM_GAME_PREFIX)
    )
    for game in leftovers.all():
        service.delete(game.slug)


def _reset_hints() -> None:
    """Show the guided-tour hints again to the fixture users (each run starts fresh)."""
    for user_id in (PLAYER["id"], GM["id"]):
        db.session.get(User, user_id).seen_hints = None


def _delete_admin_rows() -> None:
    """Forget what the admin scenarios created: reference data, badges, grants, site content."""
    settings = SettingsService()
    for channel in settings.get_post_channels():
        if channel["label"].startswith(ADMIN_ROW_PREFIX):
            settings.remove_post_channel(channel["channel_id"])
    db.session.query(PermissionGrant).filter_by(subject_id=GRANTEE_ID).delete(
        synchronize_session=False
    )
    badges = db.session.query(Trophy.id).filter(Trophy.name.startswith(ADMIN_ROW_PREFIX))
    db.session.query(UserTrophy).filter(UserTrophy.trophy_id.in_(badges.scalar_subquery())).delete(
        synchronize_session=False
    )
    for model in (System, Vtt, SpecialEvent, Trophy):
        db.session.query(model).filter(model.name.startswith(ADMIN_ROW_PREFIX)).delete(
            synchronize_session=False
        )
    for model in (Page, Post):
        db.session.query(model).filter(model.title.startswith(ADMIN_ROW_PREFIX)).delete(
            synchronize_session=False
        )
    db.session.query(Redirect).filter(
        Redirect.source_path.startswith(ADMIN_REDIRECT_PREFIX)
    ).delete(synchronize_session=False)
    # Through the service: the files go too. Pages and posts that used them are gone above.
    db.session.flush()
    media_service = MediaService()
    for media in db.session.query(Media).filter(Media.alt_text.startswith(ADMIN_ROW_PREFIX)).all():
        media_service.delete(media.id)


def _prime_discord_caches() -> None:
    """Make the fixture users players with a name, without asking Discord."""
    settings = SettingsService()
    player_role = settings.get("DISCORD_PLAYER_ROLE_ID")
    gm_role = settings.get("DISCORD_GM_ROLE_ID")
    admin_role = settings.get("DISCORD_ADMIN_ROLE_ID")
    roles = {
        PLAYER["id"]: [player_role],
        GM["id"]: [player_role, gm_role],
        ADMIN["id"]: [player_role, admin_role],
    }
    for data in (PLAYER, GM, ADMIN):
        cache.set(f"user_roles_{data['id']}", roles[data["id"]], timeout=CACHE_SECONDS)
        cache.set(
            f"user_profile_{data['id']}",
            {"name": data["name"], "avatar": DEFAULT_AVATAR, "username": data["username"]},
            timeout=CACHE_SECONDS,
        )


@click.command("e2e-seed")
@click.option(
    "--sessions",
    default=1,
    show_default=True,
    type=click.IntRange(1, 200),
    help="Player sessions to open (refresh tokens are single-use: one per test).",
)
@with_appcontext
def e2e_seed(sessions: int) -> None:
    """Seed the E2E data set and print browser sessions for the player and the GM.

    Printed as one ``E2E_SESSION=<json>`` line (cookie name/path, one refresh
    token per session, ``GM_SESSIONS`` more for the GM and ``ADMIN_SESSIONS``
    for the admin, fixture users, event id, the failed outbox task's id, the category, the grantee, the member), read
    by ``e2e/global-setup.ts``.

    Args:
        sessions: Number of independent player sessions to open.
    """
    _prime_discord_caches()  # first: loading a user looks its profile up
    _ensure_user(PLAYER)
    _ensure_user(GM)
    _ensure_user(ADMIN)
    _reset_member()
    db.session.flush()
    _ensure_badges()
    event, system = _ensure_event_game()
    outbox_task = _reset_outbox_task(db.session.query(Game).filter_by(slug=GAME_SLUG).one())
    _ensure_open_game(system)
    _ensure_gm_game(system)
    _reset_gm_forms(db.session.get(User, GM["id"]))
    _reset_hints()
    _delete_admin_rows()
    _reset_category()
    # Each suite starts with no declared interest (a scenario toggles one).
    db.session.query(UserSystemInterest).filter(
        UserSystemInterest.user_id.in_([PLAYER["id"], GM["id"]])
    ).delete(synchronize_session=False)
    db.session.commit()

    TrophyService.clear_leaderboard_cache()
    SpecialEventService().clear_leaderboard_cache()
    StatsService.invalidate_club()

    auth_service = ApiAuthService()
    player = db.session.get(User, PLAYER["id"])
    tokens = [auth_service.open_session_for(player).token for _ in range(sessions)]
    gm = db.session.get(User, GM["id"])
    gm_tokens = [auth_service.open_session_for(gm).token for _ in range(GM_SESSIONS)]
    admin = db.session.get(User, ADMIN["id"])
    admin_tokens = [auth_service.open_session_for(admin).token for _ in range(ADMIN_SESSIONS)]
    click.echo(
        OUTPUT_PREFIX
        + json.dumps(
            {
                "cookie": {
                    "name": refresh_cookie_name(),
                    "path": API_REFRESH_COOKIE_PATH,
                    "secure": current_app.config["API_REFRESH_COOKIE_SECURE"],
                },
                "tokens": tokens,
                "gmTokens": gm_tokens,
                "adminTokens": admin_tokens,
                "player": PLAYER,
                "gm": GM,
                "admin": ADMIN,
                "member": MEMBER,
                "event": {"id": event.id, "name": EVENT_NAME},
                "system": {"id": system.id, "name": SYSTEM_NAME},
                "game": {"slug": GAME_SLUG, "name": GAME_NAME},
                "openGame": {"slug": OPEN_GAME_SLUG, "name": OPEN_GAME_NAME},
                "gmGame": {"slug": GM_GAME_SLUG, "name": GM_GAME_NAME},
                "outboxTask": {"id": outbox_task.id},
                "category": CATEGORY,
                "grantee": {"id": GRANTEE_ID},
            }
        )
    )

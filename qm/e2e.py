"""Fixtures for the browser end-to-end suite (``e2e/``, Playwright). Never in production.

``flask e2e-seed`` is only registered when ``QM_E2E=1`` (the E2E compose
override sets it). It writes a small, idempotent data set, makes the fake
fixture users look like club members to the Discord-backed code paths (role and
profile caches primed, so no real Discord account is involved), and opens API
sessions for the fixture users (player, GM, admin, volunteer): the printed refresh
token is the cookie the browser would hold after a Discord login, which an
automated browser cannot do.

Writes go straight through the models: this is fixture tooling, like
``core.extensions._seed_test_data``, not a user action.
"""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import click
import requests
from flask import current_app
from flask.cli import with_appcontext

from config.constants import (
    API_REFRESH_COOKIE_PATH,
    BADGE_CAMPAIGN_GM_ID,
    BADGE_CAMPAIGN_ID,
    BADGE_OS_GM_ID,
    BADGE_OS_ID,
    CONTENT_STATUS_PUBLISHED,
    DEFAULT_AVATAR,
    DISCORD_CHANNEL_TYPE_CATEGORY,
    DISCORD_CHANNEL_TYPE_TEXT,
    E2E_DISCORD_URL,
    EVENT_ACTION_CREATE,
    GM_ROLE_GIVEN,
    PROJECT_ACTIVE,
    RULES_DOCUMENTS,
)
from core.extensions import cache, db
from core.models import (
    AppSetting,
    Channel,
    Decision,
    DiscordTask,
    Game,
    GameEvent,
    GameSession,
    GameViewer,
    GratitudeCampaign,
    Infraction,
    Kudos,
    Media,
    Membership,
    MembershipTier,
    Page,
    Payment,
    PermissionGrant,
    Post,
    PostTemplate,
    Project,
    ProjectKind,
    Redirect,
    RuleAcceptance,
    RuleArticle,
    RuleVersion,
    SpecialEvent,
    System,
    Todo,
    TodoReplySetting,
    Trophy,
    User,
    UserSystemInterest,
    Vtt,
)
from core.models.trophy import UserTrophy
from core.permissions import MODERATION_MANAGE, SITE_EDIT
from core.services.api_auth import ApiAuthService
from core.services.content import ContentService
from core.services.discord_outbox import GM_SETUP_RETRY_COOLDOWN
from core.services.help_rules import index_rules
from core.services.media import MediaService
from core.services.rate_limit import RateLimitService
from core.services.setting import (
    CATEGORY_AUTO_THRESHOLD_KEY,
    CATEGORY_NAME_TEMPLATES_KEY,
    SettingsService,
)
from core.services.special_event import SpecialEventService
from core.services.stats import StatsService
from core.services.trophy import TrophyService
from core.utils.timezone import now_utc
from core.web.refresh_cookie import refresh_cookie_name
from qm import scheduler

# Fake Discord ids, far from real snowflakes' current range.
PLAYER = {"id": "100000000000000001", "name": "E2E Joueuse", "username": "e2e-joueuse"}
GM = {"id": "100000000000000002", "name": "E2E Meneur", "username": "e2e-meneur"}
ADMIN = {"id": "100000000000000003", "name": "E2E Admin", "username": "e2e-admin"}
# A member the admin users scenario edits (no session, no cached profile): reset on each seed.
MEMBER = {"id": "100000000000000004", "name": "E2E Membre", "username": "e2e-membre"}
# Known to the fake Discord only: logs in for the first time, or is refused (no player role).
NEWCOMER = {"id": "100000000000000005", "name": "E2E Nouvelle", "username": "e2e-nouvelle"}
STRANGER = {"id": "100000000000000006", "name": "E2E Inconnue", "username": "e2e-inconnue"}
EVENT_NAME = "E2E Nuit des Dés"
SYSTEM_NAME = "E2E Système"
GAME_SLUG = "e2e-partie-de-l-evenement"
GAME_NAME = "E2E Partie de l'événement"
AUDIT_DESCRIPTION = "Annonce E2E créée (audit)."
OUTBOX_ERROR = "DiscordAPIError: [403] Missing Permissions (E2E)"
# A tracked Discord category (admin categories page): type and size reset on each seed.
CATEGORY = {"id": "100000000000000010", "type": "oneshot", "size": 3}
# The categories the Discord scenarios' game channels go to; their size is reset on each seed.
DISCORD_CATEGORIES = {"oneshot": "100000000000000011", "campaign": "100000000000000012"}
# The GM's drafts the Discord scenarios publish (e2e/discord.spec.ts), made again on each seed.
# The game form's length for a campaign.
CAMPAIGN_LENGTH = "3 sessions"
DISCORD_GAME_PREFIX = "E2E Discord "
DISCORD_GAMES = {"journey": "Parcours", "failure": "Panne", "direct": "Sans rôle"}
DISCORD_GAMES_DAYS = 60
# The Discord user the admin permissions scenario grants a capability to (no account):
# its grants are deleted on each seed.
GRANTEE_ID = "100000000000000020"
OPEN_GAME_SLUG = "e2e-partie-ouverte"
OPEN_GAME_NAME = "E2E Partie ouverte"
GM_GAME_SLUG = "e2e-campagne-du-meneur"
GM_GAME_NAME = "E2E Campagne du meneur"
# Games the game form scenario creates (e2e/game-form.spec.ts), deleted on each seed.
FORM_GAME_PREFIX = "E2E Annonce "
# A GM blocked from posting, with two delegated capabilities only: the narrow-rights
# scenarios (e2e/rights.spec.ts). Its grants are made again on each seed.
VOLUNTEER = {"id": "100000000000000007", "name": "E2E Bénévole", "username": "e2e-benevole"}
VOLUNTEER_GRANTS = (MODERATION_MANAGE, SITE_EDIT)
VOLUNTEER_SESSIONS = 12
# The games the roster and lifecycle scenarios change (e2e/game-life.spec.ts), reset on each
# seed: key -> (slug, name, type, days ahead). Days apart, and from the Discord scenarios'
# games (DISCORD_GAMES_DAYS ahead), so no two of the player's overlap but "sameEvening", on
# the open game's evening (OPEN_GAME_DAYS). "toArchive" was played a week ago (one session:
# archiving hands out badges only for a game with sessions).
OPEN_GAME_DAYS = 30
LIFE_GAMES = {
    "sameEvening": ("e2e-meme-soiree", "E2E Même soirée", "oneshot", OPEN_GAME_DAYS),
    "lastSeat": ("e2e-derniere-place", "E2E Dernière place", "oneshot", 45),
    "toBranch": ("e2e-campagne-a-brancher", "E2E Campagne à brancher", "campaign", 50),
    "toArchive": ("e2e-campagne-a-archiver", "E2E Campagne à archiver", "campaign", -7),
    "hiddenDraft": ("e2e-brouillon-cache", "E2E Brouillon caché", "oneshot", 90),
    "adminRoster": ("e2e-roster-admin", "E2E Liste de l'admin", "oneshot", 120),
    "adminEdit": ("e2e-edition-admin", "E2E Édition de l'admin", "oneshot", 125),
    "watched": ("e2e-partie-suivie", "E2E Partie suivie", "oneshot", 130),
    "toSchedule": ("e2e-sessions-a-planifier", "E2E Sessions à planifier", "campaign", 140),
    "flaky": ("e2e-reseau-capricieux", "E2E Réseau capricieux", "campaign", 150),
    # e2e/live-updates.spec.ts: signed up in one browser, seen in another.
    "live": ("e2e-en-direct", "E2E En direct", "oneshot", 160),
    # e2e/profile.spec.ts: played by the player and the GM, one thanks the other.
    "thanked": ("e2e-partie-remerciee", "E2E Partie remerciée", "campaign", -14),
    # e2e/game-life.spec.ts: a session to add to an agenda, ahead whatever the hour of the run.
    "agenda": ("e2e-agenda", "E2E Agenda", "oneshot", 170),
}
#: Games seeded with one session, on their date: played (past days) or ahead (``agenda``).
LIFE_GAMES_WITH_SESSION = ("toArchive", "thanked", "agenda")
# The public site's content (e2e/site/): a page in the menu with a sub-page, and a news
# article, published, back as seeded on each run.
SITE_PAGE = {"slug": "e2e-le-club", "title": "E2E Site Le club", "label": "E2E Le club"}
SITE_SUBPAGE = {
    "slug": "e2e-nos-tables",
    "title": "E2E Site Nos tables",
    "label": "E2E Nos tables",
}
SITE_POST = {"slug": "e2e-soiree-du-club", "title": "E2E Site Soirée du club"}
# The VTT of the open game: the game list filters on it, an admin may not delete it.
VTT_NAME = "E2E VTT"
# Systems, VTTs and events the admin scenarios create (e2e/admin.spec.ts), deleted on each seed.
ADMIN_ROW_PREFIX = "E2E Admin "
# Redirections the admin site scenario creates (their source path), deleted on each seed.
ADMIN_REDIRECT_PREFIX = "/e2e-admin-"
# The admins' project the projects page's guided tour walks (e2e/tours.spec.ts), reset on each seed.
TOUR_PROJECT = {"title": "E2E Projet de la visite", "kind": "E2E Type de projet"}
BADGES = (  # (user, badge, quantity): who ranks where on the global leaderboards
    (PLAYER, BADGE_OS_ID, 7),
    (GM, BADGE_OS_GM_ID, 5),
    (GM, BADGE_CAMPAIGN_GM_ID, 2),
)
# The GM's sessions (the game page scenarios logged in as the GM).
GM_SESSIONS = 58
# The admin's sessions (the admin scenarios).
ADMIN_SESSIONS = 100
# Prefix of the output line Playwright reads (app logs may share stdout).
OUTPUT_PREFIX = "E2E_SESSION="
# Long enough for a CI run; the seed is re-run before each suite anyway.
CACHE_SECONDS = 6 * 3600


def _ensure_user(data: dict) -> User:
    user = db.session.get(User, data["id"])
    if user is None:
        user = User(id=data["id"], name=data["name"], username=data["username"])
        db.session.add(user)
    user.age_bracket = user.age_bracket_set_at = user.helpline_channel_id = None
    user.gender = user.experience = None
    user.age_bracket_shown = user.gender_shown = user.experience_shown = False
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
                action=EVENT_ACTION_CREATE,
                game_id=game.id,
                description=AUDIT_DESCRIPTION,
                user_id=GM["id"],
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

    The admin scenario edits, then stops tracking, this category and changes the threshold.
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


def _reset_discord_categories() -> None:
    for game_type, category_id in DISCORD_CATEGORIES.items():
        category = db.session.get(Channel, category_id)
        if category is None:
            category = Channel(id=category_id, type=game_type)
            db.session.add(category)
        category.size = 0


def _forget_games(prefix: str) -> None:
    """Forget the games a former run made under this name prefix, whatever their state."""
    leftovers = db.session.query(Game).filter(Game.name.startswith(prefix)).all()
    for game in leftovers:
        game.players = []
        db.session.query(DiscordTask).filter_by(game_id=game.id).delete(synchronize_session=False)
        db.session.query(GameViewer).filter_by(game_id=game.id).delete(synchronize_session=False)
        for session in game.sessions:
            db.session.delete(session)
        db.session.flush()
        db.session.query(Game).filter_by(id=game.id).delete(synchronize_session=False)


def _make_discord_games(system: System) -> dict[str, dict]:
    """The GM's drafts the Discord scenarios publish: ``{key: {slug, name}}``."""
    date = datetime.now(UTC).replace(hour=19, minute=0, second=0, microsecond=0)
    seeded = {}
    for key, name in DISCORD_GAMES.items():
        game = Game(
            name=DISCORD_GAME_PREFIX + name,
            slug=f"e2e-discord-{key}",
            type="campaign",
            length=CAMPAIGN_LENGTH,
            gm_id=GM["id"],
            system_id=system.id,
            description="Partie de test (suite E2E, Discord).",
            restriction="all",
            party_size=2,
            xp="all",
            session_length=Decimal("3.0"),
            frequency="weekly",
            characters="with_gm",
            status="draft",
            date=date + timedelta(days=DISCORD_GAMES_DAYS),
        )
        db.session.add(game)
        seeded[key] = {"slug": game.slug, "name": game.name}
    return seeded


def _fake_discord_world() -> dict:
    """Members, channels, player and GM roles of the fake Discord server, as it starts."""
    settings = SettingsService()
    player, gm, admin = (
        settings.get(f"DISCORD_{role}_ROLE_ID") for role in ("PLAYER", "GM", "ADMIN")
    )
    members = (
        (PLAYER, [player]),
        (GM, [player, gm]),
        (ADMIN, [player, admin]),
        (VOLUNTEER, [player, gm]),
        (NEWCOMER, [player]),
        (STRANGER, []),
    )
    categories = [
        {"id": category_id, "type": DISCORD_CHANNEL_TYPE_CATEGORY, "name": f"E2E {game_type}"}
        for game_type, category_id in DISCORD_CATEGORIES.items()
    ]
    channels = [
        {"id": settings.get(key), "type": DISCORD_CHANNEL_TYPE_TEXT, "name": key.lower()}
        for key in (
            "POSTS_CHANNEL_ID",
            "ADMIN_CHANNEL_ID",
            "HELPLINE_CHANNEL_ID",
            "DECISIONS_CHANNEL_ID",
            "NEWS_CHANNEL_ID",
        )
    ]
    return {
        "members": [{**member, "roles": roles} for member, roles in members],
        "channels": categories + channels,
        "roles": [{"id": player, "name": "E2E Joueur"}, {"id": gm, "name": "E2E MJ"}],
    }


def _reset_gm_role_mode() -> None:
    """The GM role given by the admins only, as by default."""
    SettingsService().update(operational={"gm_role_mode": GM_ROLE_GIVEN})


def _reset_fake_discord() -> None:
    """Start the fake Discord over (the E2E stack only)."""
    if E2E_DISCORD_URL:
        requests.post(
            f"{E2E_DISCORD_URL}/__fake__/reset", json=_fake_discord_world(), timeout=5
        ).raise_for_status()


def _evening(days: int) -> datetime:
    """19:00 UTC, ``days`` from today: a date that moves forward with each seed."""
    return datetime.now(UTC).replace(hour=19, minute=0, second=0, microsecond=0) + timedelta(
        days=days
    )


def _reset_life_game(system: System, key: str) -> Game:
    """One of the roster and lifecycle scenarios' games, back as seeded.

    Open (a draft for ``hiddenDraft``), no session (one past for ``toArchive`` and
    ``thanked``, one ahead for ``agenda``), no
    spectator; the campaigns have the player (but ``toSchedule`` and ``flaky``), the one-shots
    nobody. ``sameEvening`` is open to spectators.
    """
    slug, name, game_type, days = LIFE_GAMES[key]
    game = db.session.query(Game).filter_by(slug=slug).first()
    if game is None:
        game = Game(slug=slug, gm_id=GM["id"], system_id=system.id, restriction="all", xp="all")
        db.session.add(game)
    campaign = game_type == "campaign"
    game.name, game.type, game.date = name, game_type, _evening(days)
    game.length = CAMPAIGN_LENGTH if campaign else "1 session"  # the form's values
    game.frequency = "weekly" if campaign else None
    game.characters = "with_gm" if campaign else "pregen"
    game.description = f"{name} : partie de test (suite E2E)."
    game.restriction_tags = None  # the admin edition scenario sets themes
    game.session_length = Decimal("3.0")
    game.party_size = 1 if key == "lastSeat" else 4
    game.status = "draft" if key == "hiddenDraft" else "open"
    game.open_to_viewers = key == "sameEvening"
    game.trophies_awarded = False
    with_player = campaign and key not in ("toSchedule", "flaky")
    game.players = [db.session.get(User, PLAYER["id"])] if with_player else []
    db.session.flush()
    db.session.query(GameViewer).filter_by(game_id=game.id).delete(synchronize_session=False)
    for session in game.sessions:
        db.session.delete(session)
    if key in LIFE_GAMES_WITH_SESSION:
        end = game.date + timedelta(hours=float(game.session_length))
        db.session.add(GameSession(game_id=game.id, start=game.date, end=end))
    return game


def _reset_life_games(system: System) -> dict[str, dict]:
    """The roster and lifecycle scenarios' games: ``{key: {slug, name}}``.

    Archiving awards the campaign badges: the player's is taken back (the GM's
    quantity is reset by ``BADGES``).
    """
    db.session.query(UserTrophy).filter_by(
        user_id=PLAYER["id"], trophy_id=BADGE_CAMPAIGN_ID
    ).delete(synchronize_session=False)
    # The gratitude scenario's campaigns (their letters go with them).
    db.session.query(GratitudeCampaign).filter(GratitudeCampaign.name.like("E2E %")).delete(
        synchronize_session=False
    )
    # The kudos the profile scenario leaves (and any left between the fixture users).
    fixture_ids = [PLAYER["id"], GM["id"]]
    db.session.query(Kudos).filter(
        Kudos.giver_id.in_(fixture_ids) | Kudos.receiver_id.in_(fixture_ids)
    ).delete(synchronize_session=False)
    games = {key: _reset_life_game(system, key) for key in LIFE_GAMES}
    return {key: {"slug": game.slug, "name": game.name} for key, game in games.items()}


def _reset_volunteer() -> User:
    """The blocked GM with two delegated capabilities, its grants made again."""
    volunteer = _ensure_user(VOLUNTEER)
    volunteer.can_post_games = False
    db.session.query(PermissionGrant).filter_by(subject_id=VOLUNTEER["id"]).delete(
        synchronize_session=False
    )
    for permission in VOLUNTEER_GRANTS:
        db.session.add(
            PermissionGrant(
                permission_key=permission,
                subject_type=PermissionGrant.SUBJECT_USER,
                subject_id=VOLUNTEER["id"],
            )
        )
    return volunteer


def _ensure_page(data: dict, parent: Page | None) -> Page:
    parent_id = parent.id if parent else None
    page = db.session.query(Page).filter_by(slug=data["slug"], parent_id=parent_id).first()
    if page is None:
        page = Page(slug=data["slug"], parent_id=parent_id)
        db.session.add(page)
    page.title, page.menu_label = data["title"], data["label"]
    page.body_md = f"{data['title']} : page de test (suite E2E).\n\n## Une section\n\nDu texte."
    page.status, page.show_in_menu, page.noindex = CONTENT_STATUS_PUBLISHED, True, False
    db.session.flush()
    return page


def _ensure_site_content() -> None:
    """The public site's page, sub-page and news article, published (e2e/site/)."""
    _ensure_page(SITE_SUBPAGE, _ensure_page(SITE_PAGE, None))
    post = db.session.query(Post).filter_by(slug=SITE_POST["slug"]).first()
    if post is None:
        post = Post(slug=SITE_POST["slug"])
        db.session.add(post)
    post.title, post.excerpt = SITE_POST["title"], "Une soirée de test (suite E2E)."
    post.body_md = "Le récit d'une soirée de test.\n\n## La suite\n\nDu texte."
    post.status, post.noindex = CONTENT_STATUS_PUBLISHED, False
    post.published_at = datetime.now(UTC) - timedelta(days=1)


def _ensure_rules() -> None:
    """Both rules published once, from the draft the migration imports (e2e/rules.spec.ts), and
    searched in the help centre as a publication makes them.

    The seeded members accept them, as the members there when the rules came in.
    """
    seeded = [PLAYER["id"], GM["id"], ADMIN["id"], MEMBER["id"], VOLUNTEER["id"]]
    db.session.query(RuleAcceptance).filter(RuleAcceptance.user_id.in_(seeded)).delete(
        synchronize_session=False
    )
    for document in RULES_DOCUMENTS:
        version = (
            db.session.query(RuleVersion)
            .filter_by(document=document)
            .order_by(RuleVersion.number.desc())
            .first()
        )
        if version is None:
            version = _publish_rules_draft(document)
        index_rules(version)
        db.session.add_all(
            RuleAcceptance(user_id=user_id, document=document, version_number=version.number)
            for user_id in seeded
        )


def _publish_rules_draft(document: str) -> RuleVersion:
    """Version 1 of a document, from its draft (or one article when it has none)."""
    articles = (
        db.session.query(RuleArticle)
        .filter_by(document=document)
        .order_by(RuleArticle.position)
        .all()
    )
    if not articles:
        articles = [
            RuleArticle(document=document, title="Respect", body_md="Restez courtois (suite E2E).")
        ]
        db.session.add_all(articles)
        db.session.flush()
    version = RuleVersion(document=document, number=1, articles=[a.snapshot() for a in articles])
    db.session.add(version)
    db.session.flush()
    return version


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
    game.date = _evening(OPEN_GAME_DAYS)
    vtt = db.session.query(Vtt).filter_by(name=VTT_NAME).first()
    if vtt is None:
        vtt = Vtt(name=VTT_NAME)
        db.session.add(vtt)
        db.session.flush()
    game.vtt_id = vtt.id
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
            length=CAMPAIGN_LENGTH,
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
    for session in game.sessions:
        db.session.delete(session)
    game.date = _evening(14)
    return game


def _reset_gm_forms(gm: User) -> None:
    """Forget what the game form scenarios left: their games and the GM's preferences.

    Some are published (a clone, a branched one-shot): not only drafts.
    """
    gm.game_defaults = None
    _forget_games(FORM_GAME_PREFIX)


def _reset_hints() -> None:
    """Show the guided-tour hints again, without saved searches (each run starts fresh)."""
    for user_id in (PLAYER["id"], GM["id"]):
        user = db.session.get(User, user_id)
        user.seen_hints = None
        user.saved_searches = None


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
    for model in (System, Vtt, SpecialEvent, Trophy, PostTemplate):
        db.session.query(model).filter(model.name.startswith(ADMIN_ROW_PREFIX)).delete(
            synchronize_session=False
        )
    for model in (Page, Post):
        db.session.query(model).filter(model.title.startswith(ADMIN_ROW_PREFIX)).delete(
            synchronize_session=False
        )
    db.session.query(Decision).filter_by(created_by_id=ADMIN["id"]).delete(
        synchronize_session=False
    )
    # The admins' tasks, the reports included.
    fixtures = (PLAYER["id"], GM["id"], ADMIN["id"])
    db.session.query(Todo).filter(Todo.created_by_id.in_(fixtures)).delete(
        synchronize_session=False
    )
    db.session.query(TodoReplySetting).filter_by(user_id=ADMIN["id"]).delete(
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


def _reset_tour_project() -> None:
    """Put back one open project, with a kind, a deadline and a dated task: the tour's card steps
    point at it."""
    for project in db.session.query(Project).filter_by(title=TOUR_PROJECT["title"]).all():
        db.session.query(Todo).filter_by(project_id=project.id).delete(synchronize_session=False)
        db.session.delete(project)
    db.session.flush()
    kind = db.session.query(ProjectKind).filter_by(name=TOUR_PROJECT["kind"]).one_or_none()
    if kind is None:
        kind = ProjectKind(name=TOUR_PROJECT["kind"])
        db.session.add(kind)
        db.session.flush()
    project = Project(
        title=TOUR_PROJECT["title"],
        kind_id=kind.id,
        status=PROJECT_ACTIVE,
        lead_id=ADMIN["id"],
        created_by_id=ADMIN["id"],
        due_on=_evening(20).date(),
    )
    db.session.add(project)
    db.session.flush()
    project.tasks.append(
        Todo(
            title="E2E Première tâche",
            due_on=_evening(10).date(),
            created_by_id=ADMIN["id"],
            links=[{"kind": "project", "url": f"/admin/projets/?projet={project.id}"}],
        )
    )


def _delete_memberships() -> None:
    """Forget the membership scenario's seasons: joining starts closed (e2e/membership.spec.ts)."""
    db.session.query(Payment).delete(synchronize_session=False)
    db.session.query(Membership).delete(synchronize_session=False)
    db.session.query(MembershipTier).delete(synchronize_session=False)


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
        VOLUNTEER["id"]: [player_role, gm_role],
    }
    for data in (PLAYER, GM, ADMIN, VOLUNTEER):
        cache.set(f"user_roles_{data['id']}", roles[data["id"]], timeout=CACHE_SECONDS)
        cache.set(
            f"user_profile_{data['id']}",
            {"name": data["name"], "avatar": DEFAULT_AVATAR, "username": data["username"]},
            timeout=CACHE_SECONDS,
        )


@click.command("e2e-end-retry-delays")
@with_appcontext
def e2e_end_retry_delays() -> None:
    """Let GMs retry the failed Discord setups at once (E2E: nobody waits 15 minutes)."""
    for task in db.session.query(DiscordTask).filter_by(status="failed"):
        task.completed_at = now_utc() - GM_SETUP_RETRY_COOLDOWN
    db.session.commit()


# The scheduler's jobs a scenario may run at once (the E2E stack has no scheduler).
E2E_JOBS = (
    "send_session_reminders",
    "remind_todos",
    "announce_posts",
    "refresh_discord_directory",
)
# How far ahead a session is moved by ``e2e-session-soon``: inside the reminder horizon.
SOON = timedelta(hours=2)


@click.command("e2e-session-soon")
@click.argument("slug")
@with_appcontext
def e2e_session_soon(slug: str) -> None:
    """Move a game's next unreminded session two hours ahead (nobody waits a day).

    Args:
        slug: The game's slug.
    """
    game = db.session.query(Game).filter_by(slug=slug).one()
    upcoming = sorted(
        (s for s in game.sessions if not s.reminder_sent and s.start > now_utc()),
        key=lambda s: s.start,
    )
    if not upcoming:
        raise click.ClickException(f"No upcoming session to remind for {slug}")
    session = upcoming[0]
    length = session.end - session.start
    session.start = now_utc() + SOON
    session.end = session.start + length
    db.session.commit()


@click.command("e2e-run-job")
@click.argument("name", type=click.Choice(E2E_JOBS))
@with_appcontext
def e2e_run_job(name: str) -> None:
    """Run one of the scheduler's jobs now, as the scheduler would.

    Args:
        name: The job's function in ``qm.scheduler``.
    """
    getattr(scheduler, name)(current_app._get_current_object())


def _reset_data() -> tuple[SpecialEvent, System, DiscordTask, dict, list]:
    """Put every fixture back as the suites expect it, and commit.

    Returns:
        The event, the system, the failed outbox task, the lifecycle games and the
        Discord games, which the output names.
    """
    _prime_discord_caches()  # first: loading a user looks its profile up
    _ensure_user(PLAYER)
    _ensure_user(GM)
    _ensure_user(ADMIN)
    _reset_volunteer()
    _reset_member()
    _reset_gm_role_mode()
    db.session.flush()
    _ensure_badges()
    event, system = _ensure_event_game()
    outbox_task = _reset_outbox_task(db.session.query(Game).filter_by(slug=GAME_SLUG).one())
    _ensure_open_game(system)
    _ensure_gm_game(system)
    _reset_gm_forms(db.session.get(User, GM["id"]))
    life_games = _reset_life_games(system)
    _reset_hints()
    _delete_admin_rows()
    _reset_tour_project()
    _delete_memberships()
    _ensure_site_content()
    _ensure_rules()
    _reset_category()
    _reset_discord_categories()
    _forget_games(DISCORD_GAME_PREFIX)
    discord_games = _make_discord_games(system)
    # Each suite starts with no declared interest (a scenario toggles one).
    db.session.query(UserSystemInterest).filter(
        UserSystemInterest.user_id.in_([PLAYER["id"], GM["id"]])
    ).delete(synchronize_session=False)
    db.session.commit()
    return event, system, outbox_task, life_games, discord_games


def _clear_caches() -> None:
    """Forget what the previous run left in Redis and the fake Discord."""
    _reset_fake_discord()
    RateLimitService().reset()
    ContentService.clear_cache()
    TrophyService.clear_leaderboard_cache()
    SpecialEventService().clear_leaderboard_cache()
    StatsService.invalidate_club()
    for user_id in (PLAYER["id"], GM["id"]):
        StatsService().invalidate(user_id)  # the profiles' figures follow the reset games


def _open_sessions(players: int) -> dict[str, list[str]]:
    """Open the fixture users' browser sessions.

    Args:
        players: Number of player sessions.

    Returns:
        Refresh tokens by output key: ``tokens`` (the player), ``gmTokens``,
        ``adminTokens``, ``volunteerTokens``.
    """
    auth_service = ApiAuthService()
    counts = {
        "tokens": (PLAYER, players),
        "gmTokens": (GM, GM_SESSIONS),
        "adminTokens": (ADMIN, ADMIN_SESSIONS),
        "volunteerTokens": (VOLUNTEER, VOLUNTEER_SESSIONS),
    }
    tokens = {}
    for key, (fixture, count) in counts.items():
        user = db.session.get(User, fixture["id"])
        tokens[key] = [auth_service.open_session_for(user).token for _ in range(count)]
    return tokens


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
    """Seed the E2E data set and print browser sessions for the fixture users.

    Printed as one ``E2E_SESSION=<json>`` line (cookie name/path, one refresh
    token per session, ``GM_SESSIONS`` more for the GM and ``ADMIN_SESSIONS``
    for the admin, ``VOLUNTEER_SESSIONS`` for the volunteer, fixture users, event id,
    the failed outbox task's id, the category, the grantee, the member, the
    lifecycle games), read by ``e2e/global-setup.ts``.

    Args:
        sessions: Number of independent player sessions to open.
    """
    event, system, outbox_task, life_games, discord_games = _reset_data()
    _clear_caches()
    tokens = _open_sessions(sessions)
    click.echo(
        OUTPUT_PREFIX
        + json.dumps(
            {
                "cookie": {
                    "name": refresh_cookie_name(),
                    "path": API_REFRESH_COOKIE_PATH,
                    "secure": current_app.config["API_REFRESH_COOKIE_SECURE"],
                },
                **tokens,
                "player": PLAYER,
                "gm": GM,
                "admin": ADMIN,
                "member": MEMBER,
                "volunteer": VOLUNTEER,
                "lifeGames": life_games,
                "event": {"id": event.id, "name": EVENT_NAME},
                "system": {"id": system.id, "name": SYSTEM_NAME},
                "game": {"slug": GAME_SLUG, "name": GAME_NAME},
                "openGame": {"slug": OPEN_GAME_SLUG, "name": OPEN_GAME_NAME},
                "gmGame": {"slug": GM_GAME_SLUG, "name": GM_GAME_NAME},
                "outboxTask": {"id": outbox_task.id},
                "category": CATEGORY,
                "grantee": {"id": GRANTEE_ID},
                "newcomer": NEWCOMER,
                "stranger": STRANGER,
                "discordGames": discord_games,
                "discordCategories": DISCORD_CATEGORIES,
                "discordChannels": {
                    "posts": SettingsService().get("POSTS_CHANNEL_ID"),
                    "helpline": SettingsService().get("HELPLINE_CHANNEL_ID"),
                    "admin": SettingsService().get("ADMIN_CHANNEL_ID"),
                    "decisions": SettingsService().get("DECISIONS_CHANNEL_ID"),
                    "news": SettingsService().get("NEWS_CHANNEL_ID"),
                },
            }
        )
    )

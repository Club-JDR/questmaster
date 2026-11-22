"""QuestMaster application factory and configuration."""

import os
import sys

from flask import Request

from core.bot import set_bot
from core.client.discord import Discord
from core.client.profile_refresh_queue import ProfileRefreshQueue
from core.extensions import db, migrate, oauth, seed_trophies, setup_test_db
from core.models.user import ProfileLookup
from core.utils import get_app_version
from core.web.app import create_base_app, set_request_profile_lookup
from qm.cli import (
    clear_cache,
    drain_discord_outbox_command,
    reconcile_game_access_command,
    sync_discord_commands,
)
from qm.scheduler import start_scheduler
from qm.views import register_blueprints, register_filters

# Admin routes receiving media files: the only ones allowed bodies above
# MAX_CONTENT_LENGTH (see ``create_base_app``).
UPLOAD_ENDPOINTS = frozenset({"admin.upload_media", "api.api_media.upload_media"})


def _is_one_off_cli_command() -> bool:
    """Whether this process is running a one-off ``flask`` CLI command.

    True for maintenance commands like ``flask db upgrade`` or
    ``flask seed-trophies`` (run once per deploy from ``entrypoint.sh``), so
    they never start a background scheduler of their own even if
    ``QM_RUN_SCHEDULER`` leaks into their environment. False for the
    long-running ``flask run`` dev server, so local development keeps working
    as before.

    Returns:
        True if the app was loaded for a one-off `flask` CLI command.
    """
    return os.environ.get("FLASK_RUN_FROM_CLI") == "true" and "run" not in sys.argv[1:]


def _profile_lookup_for(request: Request) -> ProfileLookup:
    """How users loaded during a request resolve their Discord profile.

    Never Discord inside a request: one page can load hundreds of users, and
    the scheduler keeps Redis and the stored names fresh. Admin pages list many
    users and show stored names only.

    Args:
        request: The incoming request.

    Returns:
        ``OFF`` for the admin pages, ``CACHED`` (Redis only) elsewhere.
    """
    if request.path.startswith("/admin"):
        return ProfileLookup.OFF
    return ProfileLookup.CACHED


def create_app():
    """Create and configure the Flask application.

    Returns:
        Configured Flask application instance.
    """
    app = create_base_app(__name__, upload_endpoints=UPLOAD_ENDPOINTS)

    # Users missing from Redis during a request get refreshed first by the scheduler.
    app.extensions["profile_refresh_queue"] = ProfileRefreshQueue.from_config(app.config)
    set_request_profile_lookup(app, _profile_lookup_for)

    @app.context_processor
    def inject_payload():
        """Inject user session payload into template context."""
        from flask import session

        from core.services import SpecialEventService

        special_event_service = SpecialEventService()
        active_events = special_event_service.get_active()
        payload = {
            "user_id": session.get("user_id"),
            "username": session.get("username"),
            "avatar": session.get("avatar"),
            "is_gm": session.get("is_gm"),
            "is_admin": session.get("is_admin"),
            "is_player": session.get("is_player"),
            # base.j2 disables "Poster une annonce" for GMs an admin barred from posting.
            "can_post_games": session.get("can_post_games", True),
            "permissions": session.get("permissions", []),
            "active_events": active_events,
        }
        return {"payload": payload}

    @app.context_processor
    def inject_guild_id():
        """Inject Discord guild ID into template context (DB override aware)."""
        from core.services import SettingsService

        return {"DISCORD_GUILD_ID": SettingsService().get("DISCORD_GUILD_ID")}

    @app.context_processor
    def inject_version():
        """Inject application version into template context."""
        return {"app_version": get_app_version()}

    @app.context_processor
    def inject_site_url():
        """Inject the public site URL (navbar link back to club-jdr.fr)."""
        return {"site_url": app.config["SITE_BASE_URL"]}

    # Extensions (db, cache and CSRF come with the base app)
    migrate.init_app(app, db)
    oauth.init_app(app)
    oauth.register(
        name="discord",
        authorize_url="https://discord.com/api/oauth2/authorize",
        access_token_url="https://discord.com/api/oauth2/token",
        api_base_url="https://discord.com/api/",
        client_kwargs={"scope": "identify"},
    )
    app.cli.add_command(seed_trophies)
    app.cli.add_command(setup_test_db)
    app.cli.add_command(sync_discord_commands)
    app.cli.add_command(clear_cache)
    app.cli.add_command(drain_discord_outbox_command)
    app.cli.add_command(reconcile_game_access_command)
    if app.config["E2E_MODE"]:
        from qm.e2e import e2e_seed

        app.cli.add_command(e2e_seed)

    # Create bot instance and store it
    bot_instance = Discord(app.config["DISCORD_GUILD_ID"], app.config["DISCORD_BOT_TOKEN"])
    set_bot(bot_instance)

    register_blueprints(app)
    register_filters(app)

    # Scheduled jobs — only the dedicated `scheduler` service (QM_RUN_SCHEDULER=1)
    # runs background jobs; the web workers never do, and one-off `flask` CLI
    # invocations (migrations, seeding) are skipped even if the flag leaks into
    # their environment.
    if app.config["RUN_SCHEDULER"] and not _is_one_off_cli_command():
        with app.app_context():
            start_scheduler(app)

    return app

"""QuestMaster application factory: REST API, Discord interactions, scheduler, CLI.

No page is served here: the Vue front (``front/qm/``) is a static container.
"""

import os
import sys

from flask import Flask

from core.bot import set_bot
from core.client.discord import Discord
from core.client.profile_refresh_queue import ProfileRefreshQueue
from core.extensions import db, migrate, seed_trophies, setup_test_db
from core.models.user import ProfileLookup
from core.web.app import create_base_app, set_request_profile_lookup
from qm.api import create_api_blueprint
from qm.api.errors import register_error_handlers
from qm.cli import (
    clear_cache,
    delete_member_command,
    drain_discord_outbox_command,
    purge_inactive_members_command,
    reconcile_game_access_command,
    sync_discord_commands,
    sync_help_guide,
)
from qm.discord_interactions import discord_bp
from qm.scheduler import start_scheduler

# Admin routes receiving media files: the only ones allowed bodies above
# MAX_CONTENT_LENGTH (see ``create_base_app``).
UPLOAD_ENDPOINTS = frozenset({"api.api_media.upload_media"})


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


def register_blueprints(app: Flask) -> None:
    """Register the REST API, Discord's interactions endpoint and the JSON error handlers.

    Args:
        app: The application to configure.
    """
    app.register_blueprint(create_api_blueprint())
    app.register_blueprint(discord_bp)
    register_error_handlers(app)


def create_app():
    """Create and configure the Flask application.

    Returns:
        Configured Flask application instance.
    """
    app = create_base_app(__name__, upload_endpoints=UPLOAD_ENDPOINTS)

    # Users missing from Redis during a request get refreshed first by the scheduler.
    app.extensions["profile_refresh_queue"] = ProfileRefreshQueue.from_config(app.config)
    # Never Discord inside a request: one page can load hundreds of users, and
    # the scheduler keeps Redis and the stored names fresh.
    set_request_profile_lookup(app, lambda _request: ProfileLookup.CACHED)

    # Extensions (db and cache come with the base app)
    migrate.init_app(app, db)
    app.cli.add_command(seed_trophies)
    app.cli.add_command(setup_test_db)
    app.cli.add_command(sync_discord_commands)
    app.cli.add_command(sync_help_guide)
    app.cli.add_command(clear_cache)
    app.cli.add_command(drain_discord_outbox_command)
    app.cli.add_command(reconcile_game_access_command)
    app.cli.add_command(purge_inactive_members_command)
    app.cli.add_command(delete_member_command)
    if app.config["E2E_MODE"]:
        from qm.e2e import e2e_end_retry_delays, e2e_run_job, e2e_seed, e2e_session_soon

        app.cli.add_command(e2e_seed)
        app.cli.add_command(e2e_end_retry_delays)
        app.cli.add_command(e2e_session_soon)
        app.cli.add_command(e2e_run_job)

    # Create bot instance and store it
    bot_instance = Discord(app.config["DISCORD_GUILD_ID"], app.config["DISCORD_BOT_TOKEN"])
    set_bot(bot_instance)

    register_blueprints(app)

    # Scheduled jobs — only the dedicated `scheduler` service (QM_RUN_SCHEDULER=1)
    # runs background jobs; the web workers never do, and one-off `flask` CLI
    # invocations (migrations, seeding) are skipped even if the flag leaks into
    # their environment.
    if app.config["RUN_SCHEDULER"] and not _is_one_off_cli_command():
        with app.app_context():
            start_scheduler(app)

    return app

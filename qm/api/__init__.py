"""QuestMaster REST API blueprint factory.

Creates the ``/api/v1/`` blueprint and registers its sub-blueprints. No CSRF
token: requests carry a Bearer token, never a session cookie; the
cookie-authenticated auth endpoints check ``Origin`` instead (see
``qm.api.auth``). JSON error handling (``qm.api.errors``) is app-wide.
"""

from flask import Blueprint

from qm.api.admin_games import admin_games_bp
from qm.api.admin_waiting import admin_waiting_bp
from qm.api.age_brackets import age_brackets_bp
from qm.api.audit import audit_bp
from qm.api.auth import auth_bp
from qm.api.dashboard import dashboard_bp
from qm.api.decisions import decisions_bp
from qm.api.discord_admin import discord_admin_bp
from qm.api.discord_messages import discord_messages_bp
from qm.api.game_page import game_page_bp
from qm.api.games import games_bp
from qm.api.gratitude import gratitude_bp
from qm.api.health import health_bp
from qm.api.help import help_bp
from qm.api.leaderboards import leaderboards_bp
from qm.api.lifecycle import lifecycle_bp
from qm.api.media import media_bp
from qm.api.memberships import memberships_bp
from qm.api.moderation import moderation_bp
from qm.api.permissions import permissions_bp
from qm.api.profiles import profiles_bp
from qm.api.projects import projects_bp
from qm.api.public_site import public_site_bp
from qm.api.reference_data import reference_data_bp
from qm.api.registrations import registrations_bp
from qm.api.rules import rules_bp
from qm.api.search import search_bp
from qm.api.sessions import sessions_bp
from qm.api.settings import settings_bp
from qm.api.site import site_bp
from qm.api.stats import stats_bp
from qm.api.todo_templates import todo_templates_bp
from qm.api.todos import todos_bp
from qm.api.trophies import trophies_bp
from qm.api.users import users_bp

SUB_BLUEPRINTS = (
    health_bp,
    auth_bp,
    games_bp,
    game_page_bp,
    dashboard_bp,
    admin_waiting_bp,
    lifecycle_bp,
    registrations_bp,
    sessions_bp,
    users_bp,
    profiles_bp,
    age_brackets_bp,
    gratitude_bp,
    stats_bp,
    leaderboards_bp,
    reference_data_bp,
    trophies_bp,
    moderation_bp,
    discord_messages_bp,
    settings_bp,
    permissions_bp,
    discord_admin_bp,
    audit_bp,
    admin_games_bp,
    site_bp,
    media_bp,
    public_site_bp,
    search_bp,
    memberships_bp,
    todos_bp,
    decisions_bp,
    projects_bp,
    todo_templates_bp,
    help_bp,
    rules_bp,
)


def create_api_blueprint() -> Blueprint:
    """Create and configure the top-level API blueprint.

    Returns:
        Configured Flask Blueprint mounted at ``/api/v1``.
    """
    api_bp = Blueprint("api", __name__, url_prefix="/api/v1")

    for sub_blueprint in SUB_BLUEPRINTS:
        api_bp.register_blueprint(sub_blueprint)

    return api_bp

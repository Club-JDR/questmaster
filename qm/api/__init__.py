"""QuestMaster REST API blueprint factory.

Creates the ``/api/v1/`` blueprint, registers sub-blueprints, and
exempts the API from CSRF protection (Bearer tokens are used instead
of cookies; the cookie-authenticated refresh/logout endpoints check
``Origin`` instead, see ``qm.api.auth``).

JSON error handling lives in ``qm.api.errors``, registered on this
blueprint: ``qm/api`` never imports ``qm.views`` (and vice versa, except the
registration in ``qm/views/__init__.py``).
"""

from flask import Blueprint

from core.extensions import csrf
from qm.api.admin_games import admin_games_bp
from qm.api.audit import audit_bp
from qm.api.auth import auth_bp
from qm.api.dashboard import dashboard_bp
from qm.api.discord_admin import discord_admin_bp
from qm.api.discord_messages import discord_messages_bp
from qm.api.errors import register_error_handlers
from qm.api.game_page import game_page_bp
from qm.api.games import games_bp
from qm.api.health import health_bp
from qm.api.leaderboards import leaderboards_bp
from qm.api.lifecycle import lifecycle_bp
from qm.api.media import media_bp
from qm.api.moderation import moderation_bp
from qm.api.permissions import permissions_bp
from qm.api.public_site import public_site_bp
from qm.api.reference_data import reference_data_bp
from qm.api.registrations import registrations_bp
from qm.api.sessions import sessions_bp
from qm.api.settings import settings_bp
from qm.api.site import site_bp
from qm.api.stats import stats_bp
from qm.api.trophies import trophies_bp
from qm.api.users import users_bp

SUB_BLUEPRINTS = (
    health_bp,
    auth_bp,
    games_bp,
    game_page_bp,
    dashboard_bp,
    lifecycle_bp,
    registrations_bp,
    sessions_bp,
    users_bp,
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
)


def create_api_blueprint() -> Blueprint:
    """Create and configure the top-level API blueprint.

    Returns:
        Configured Flask Blueprint mounted at ``/api/v1``.
    """
    api_bp = Blueprint("api", __name__, url_prefix="/api/v1")
    register_error_handlers(api_bp)

    for sub_blueprint in SUB_BLUEPRINTS:
        api_bp.register_blueprint(sub_blueprint)
        # The API is JWT-only (``_authenticate_request`` never reads the session
        # cookie), so it needs no CSRF token. Exempting the parent blueprint does
        # not cover its nested ones (Flask-WTF matches ``request.blueprint``, the
        # nested blueprint's dotted name), so each sub-blueprint is exempted.
        csrf.exempt(sub_blueprint)

    return api_bp

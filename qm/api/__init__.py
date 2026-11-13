"""QuestMaster REST API blueprint factory.

Creates the ``/api/v1/`` blueprint, registers sub-blueprints, and
exempts the API from CSRF protection (Bearer tokens are used instead
of cookies).

JSON error handling is centralized in ``qm.views.errors`` and
automatically returns JSON for any request whose path starts with
``/api/``.
"""

from flask import Blueprint

from core.extensions import csrf
from qm.api.auth import auth_bp, exchange_token, refresh_token
from qm.api.games import create_game, delete_game, games_bp, update_game
from qm.api.health import health_bp
from qm.api.leaderboards import leaderboards_bp
from qm.api.reference_data import reference_data_bp, toggle_system_interest
from qm.api.stats import stats_bp
from qm.api.users import users_bp


def create_api_blueprint() -> Blueprint:
    """Create and configure the top-level API blueprint.

    Returns:
        Configured Flask Blueprint mounted at ``/api/v1``.
    """
    api_bp = Blueprint("api", __name__, url_prefix="/api/v1")

    # Sub-blueprints
    api_bp.register_blueprint(health_bp)
    api_bp.register_blueprint(auth_bp)
    api_bp.register_blueprint(games_bp)
    api_bp.register_blueprint(users_bp)
    api_bp.register_blueprint(stats_bp)
    api_bp.register_blueprint(leaderboards_bp)
    api_bp.register_blueprint(reference_data_bp)

    # The API is JWT-only (``_authenticate_request`` never reads the session
    # cookie), so it needs no CSRF token — exempt POST views from CSRF.
    # Blueprint-level csrf.exempt() does not propagate to nested blueprints,
    # so we exempt each view function individually.
    csrf.exempt(exchange_token)
    csrf.exempt(refresh_token)
    csrf.exempt(create_game)
    csrf.exempt(update_game)
    csrf.exempt(delete_game)
    csrf.exempt(toggle_system_interest)

    return api_bp

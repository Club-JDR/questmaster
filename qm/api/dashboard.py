"""Dashboard endpoints for the QuestMaster API (the landing page, ``/``).

Two reads, so the period switch reloads only the member's figures: the open
games' preview (public, like the Jinja dashboard's) and the member's agenda and
statistics.
"""

from flask import Blueprint, g, jsonify, request

from core.services.game import GameService
from core.services.setting import SettingsService
from core.services.stats import StatsService
from qm.api.auth import api_login_optional, api_login_required
from qm.api.games import game_card

dashboard_bp = Blueprint("api_dashboard", __name__)

# Service instances
game_service = GameService()
settings_service = SettingsService()
stats_service = StatsService()


@dashboard_bp.route("/dashboard/open-games/", methods=["GET"])
@api_login_optional
def get_open_games():
    """Get the dashboard's open games: the latest ones, as many as the setting allows.

    Public: anonymous visitors see the same open games as members.

    Returns:
        JSON object with ``items`` (game cards, at most the
        ``dashboard_open_limit`` setting) and ``hidden`` (open games beyond
        them, for the "see all" link).
    """
    user_payload = (
        {"user_id": g.current_user["sub"], "is_admin": g.current_user.get("is_admin", False)}
        if g.current_user
        else None
    )
    preview = game_service.get_open_preview(user_payload)
    return jsonify(
        {
            "items": [game_card(game) for game in preview["open_games"]],
            "hidden": preview["open_hidden"],
        }
    )


@dashboard_bp.route("/users/me/dashboard/", methods=["GET"])
@api_login_required
def get_my_dashboard():
    """Get the caller's agenda and statistics for a period.

    Query parameters:
        period: ``month``, ``year`` or ``all`` (default). Badges and the
            "Réseau" figures are always all-time.

    Returns:
        JSON object with ``agenda`` (``past``: the latest sessions,
        ``upcoming``: the next ones, at most the ``dashboard_agenda_limit``
        setting) and ``stats``.

    Raises:
        ValidationError: If the period is unknown (400).
    """
    data = stats_service.get_dashboard_stats(
        g.current_user["sub"],
        settings_service.get_dashboard_agenda_limit(),
        request.args.get("period"),
    )
    return jsonify(data)

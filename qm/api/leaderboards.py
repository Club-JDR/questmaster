"""Read-only leaderboard endpoints for the QuestMaster API.

Public, like the leaderboard page: anonymous callers are served too, and users
appear by public fields only (``User.to_public_dict``).
"""

from flask import Blueprint, jsonify

from core.services.special_event import SpecialEventService
from core.services.trophy import TrophyService
from qm.api.auth import api_login_optional

leaderboards_bp = Blueprint("api_leaderboards", __name__)

# Service instances
trophy_service = TrophyService()
special_event_service = SpecialEventService()


@leaderboards_bp.route("/leaderboards/", methods=["GET"])
@api_login_optional
def get_leaderboards():
    """Get all trophy leaderboards.

    Returns:
        JSON object with four leaderboard categories, each containing
        a list of user/count entries.
    """
    return jsonify(trophy_service.get_badge_leaderboards())


@leaderboards_bp.route("/special-events/<int:id>/leaderboard/", methods=["GET"])
@api_login_optional
def get_event_leaderboard(id):
    """Get a special event's player and GM leaderboards (games played/run in it).

    Args:
        id: Special event ID.

    Returns:
        JSON object with ``event``, ``players`` and ``gms``.

    Raises:
        NotFoundError: If special event does not exist.
    """
    return jsonify(special_event_service.get_leaderboard_data(id))

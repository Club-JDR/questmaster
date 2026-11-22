"""Miscellaneous views: the user typeahead of the server-rendered pages.

The VTT list, the badges, the badge leaderboard and the Discord commands help
moved to the Vue front (``qm.views.front``).
"""

from flask import Blueprint, jsonify, request

from core.services.user import UserService
from qm.views.auth import login_required

misc_bp = Blueprint("misc", __name__)

# Service instances
user_service = UserService()


@misc_bp.route("/utilisateurs/recherche/", methods=["GET"])
@login_required
def search_users():
    """JSON user suggestions for the server-rendered pages' typeahead widget.

    Sibling of ``GET /api/v1/users/search/`` over the same service method, on the
    session cookie: the API itself is JWT-only.

    Query parameters:
        q: Search term (matched case-insensitively on id, name or username).

    Returns:
        JSON array of minimal user objects (id, name, username, avatar).
    """
    users = user_service.search(request.args.get("q", ""), limit=10)
    return jsonify(
        [{"id": u.id, "name": u.name, "username": u.username, "avatar": u.avatar} for u in users]
    )

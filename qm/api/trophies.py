"""Trophy (badge) administration endpoints (``trophy.manage``).

Badge definitions and the badges each user holds, over the same
``TrophyService`` the admin pages call. Public badge reads stay where they
were (``/users/<id>/badges/``, ``/leaderboards/``); awarding a game's badges
after the fact is on the game (``qm.api.lifecycle``).
"""

from flask import Blueprint, jsonify

from core.models.trophy import UserTrophy
from core.permissions import TROPHY_MANAGE
from core.services.trophy import TrophyService
from core.services.user import UserService
from qm.api.auth import api_permission_required
from qm.api.schemas import load_json_body, trophy_schema, user_trophy_schema

trophies_bp = Blueprint("api_trophies", __name__)

trophy_service = TrophyService()
user_service = UserService()


def _user_trophy_dict(user_trophy: UserTrophy) -> dict:
    return {"trophy": user_trophy.trophy.to_dict(), "quantity": user_trophy.quantity}


@trophies_bp.route("/trophies/", methods=["GET"])
@api_permission_required(TROPHY_MANAGE)
def list_trophies():
    """List every badge definition, by name.

    Returns:
        JSON array of trophies.
    """
    return jsonify([trophy.to_dict() for trophy in trophy_service.get_all()])


@trophies_bp.route("/trophies/", methods=["POST"])
@api_permission_required(TROPHY_MANAGE)
def create_trophy():
    """Create a badge definition.

    Returns:
        Tuple of (JSON trophy, 201).

    Raises:
        ValidationError: If the body is invalid or the name is taken.
    """
    data = load_json_body(trophy_schema)
    return jsonify(trophy_service.create_trophy(**data).to_dict()), 201


@trophies_bp.route("/trophies/<int:trophy_id>/", methods=["GET"])
@api_permission_required(TROPHY_MANAGE)
def get_trophy(trophy_id):
    """Get a badge definition (the admin edit form's starting values).

    Args:
        trophy_id: Trophy ID.

    Returns:
        JSON trophy.

    Raises:
        NotFoundError: If the trophy does not exist.
    """
    return jsonify(trophy_service.get_by_id(trophy_id).to_dict())


@trophies_bp.route("/trophies/<int:trophy_id>/", methods=["PATCH"])
@api_permission_required(TROPHY_MANAGE)
def update_trophy(trophy_id):
    """Update some fields of a badge definition.

    Args:
        trophy_id: Trophy ID.

    Returns:
        JSON updated trophy.

    Raises:
        ValidationError: If the body is invalid or the new name is taken.
    """
    data = load_json_body(trophy_schema, partial=True)
    return jsonify(trophy_service.update_trophy(trophy_id, data).to_dict())


@trophies_bp.route("/trophies/<int:trophy_id>/", methods=["DELETE"])
@api_permission_required(TROPHY_MANAGE)
def delete_trophy(trophy_id):
    """Delete a badge definition nobody holds.

    Args:
        trophy_id: Trophy ID.

    Returns:
        Empty 204 response.

    Raises:
        ResourceInUseError: If a user still holds the badge.
    """
    trophy_service.delete_trophy(trophy_id)
    return "", 204


@trophies_bp.route("/users/<user_id>/trophies/", methods=["GET"])
@api_permission_required(TROPHY_MANAGE)
def list_user_trophies(user_id):
    """List the badges a user holds, with their definitions.

    Args:
        user_id: Discord user ID.

    Returns:
        JSON array of ``{"trophy": Trophy, "quantity": int}``.

    Raises:
        NotFoundError: If the user does not exist.
    """
    user_service.get_by_id(user_id)
    return jsonify([_user_trophy_dict(ut) for ut in trophy_service.list_for_user(user_id)])


@trophies_bp.route("/users/<user_id>/trophies/<int:trophy_id>/", methods=["PUT"])
@api_permission_required(TROPHY_MANAGE)
def set_user_trophy(user_id, trophy_id):
    """Set how many of a badge a user holds, awarding it if needed.

    Body: ``{"quantity": n}`` (n ≥ 1, forced to 1 for a unique badge).

    Args:
        user_id: Discord user ID.
        trophy_id: Trophy ID.

    Returns:
        JSON ``{"trophy": Trophy, "quantity": int}``.

    Raises:
        NotFoundError: If the user or the trophy does not exist.
        ValidationError: If the body is invalid.
    """
    data = load_json_body(user_trophy_schema)
    user_trophy = trophy_service.set_user_trophy(user_id, trophy_id, data["quantity"])
    return jsonify(_user_trophy_dict(user_trophy))


@trophies_bp.route("/users/<user_id>/trophies/<int:trophy_id>/", methods=["DELETE"])
@api_permission_required(TROPHY_MANAGE)
def delete_user_trophy(user_id, trophy_id):
    """Take a badge away from a user (whatever its quantity).

    Args:
        user_id: Discord user ID.
        trophy_id: Trophy ID.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If the user does not hold the badge.
    """
    trophy_service.delete_user_trophy(user_id, trophy_id)
    return "", 204

"""Members' age brackets: one's own, and the staff's (``member.welcome``).

Read and written only here, and shown on a profile (``qm.api.profiles``): a bracket is in
no other answer.
"""

from flask import Blueprint, g, jsonify

from core.permissions import MEMBER_WELCOME
from core.services.age_bracket import AgeBracketService, SeenAgeBracket
from core.services.user import UserService
from qm.api.auth import api_login_required, api_permission_required, not_while_viewing_as
from qm.api.schemas import age_bracket_schema, load_json_body, own_age_bracket_schema

age_brackets_bp = Blueprint("api_age_brackets", __name__)

# Service instances
age_service = AgeBracketService()
user_service = UserService()


def age_bracket_json(seen: SeenAgeBracket) -> dict:
    """Serialize a bracket (the ``AgeBracket`` schema).

    Args:
        seen: The bracket, as the caller may see it.

    Returns:
        ``bracket``, ``shown``, ``set_at`` and ``pending``.
    """
    return {
        "bracket": seen.bracket,
        "shown": seen.shown,
        "set_at": seen.set_at.isoformat() if seen.set_at else None,
        "pending": seen.pending,
    }


@age_brackets_bp.route("/users/me/age-bracket/", methods=["GET"])
@api_login_required
def get_my_age_bracket():
    """Get the caller's age bracket.

    Returns:
        JSON ``AgeBracket``.
    """
    return jsonify(age_bracket_json(age_service.get(g.current_user["sub"])))


@age_brackets_bp.route("/users/me/age-bracket/", methods=["PUT"])
@api_login_required
@not_while_viewing_as
def update_my_age_bracket():
    """Change the caller's age bracket, and whether their profile shows it.

    Entering or leaving 15-17 is not recorded: the admins get a task, and the answer is
    ``pending``.
    Body: ``{"bracket": ..., "shown": ...}``.

    Returns:
        JSON ``AgeBracket`` as saved.

    Raises:
        UnauthorizedError: The caller waits for the admins (``AGE_BRACKET_PENDING``), or is
            seen by an admin (``VIEWING_AS``).
        ValidationError: If it is not a bracket they may give.
    """
    data = load_json_body(own_age_bracket_schema)
    seen = age_service.update_own(g.current_user["sub"], data["bracket"], data["shown"])
    return jsonify(age_bracket_json(seen))


@age_brackets_bp.route("/users/<user_id>/age-bracket/", methods=["GET"])
@api_permission_required(MEMBER_WELCOME)
def get_age_bracket(user_id):
    """Get a member's age bracket (``member.welcome``): 15-17 or 18+, in full for an admin.

    Args:
        user_id: Discord user ID.

    Returns:
        JSON ``AgeBracket``.

    Raises:
        NotFoundError: If the member does not exist.
    """
    user = user_service.get_by_id(user_id)
    return jsonify(age_bracket_json(age_service.seen_by(user, g.api_user)))


@age_brackets_bp.route("/users/<user_id>/age-bracket/", methods=["PUT"])
@api_permission_required(MEMBER_WELCOME)
@not_while_viewing_as
def set_age_bracket(user_id):
    """Record or confirm a member's age bracket (``member.welcome``).

    15-17 opens the « téléphone rouge » to them on Discord, 18+ closes it.
    Body: ``{"bracket": "15-17" | "18+"}``.

    Args:
        user_id: Discord user ID.

    Returns:
        JSON ``AgeBracket`` as saved.

    Raises:
        NotFoundError: If the member does not exist.
        UnauthorizedError: Their own (``OWN_AGE_BRACKET``), or while viewing the site as a
            member (``VIEWING_AS``).
        ValidationError: If the bracket is neither of the two.
    """
    data = load_json_body(age_bracket_schema)
    age_service.set_by_staff(user_id, data["bracket"], g.api_user.id)
    user = user_service.get_by_id(user_id)
    return jsonify(age_bracket_json(age_service.seen_by(user, g.api_user)))

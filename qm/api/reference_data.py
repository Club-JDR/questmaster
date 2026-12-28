"""Endpoints for reference data (systems, VTTs, special events).

The reads the public pages make (system and VTT lists, a system's page and its
matchmaking lists, special events) are open to anonymous callers, as those
pages are; the other reads need a logged-in player. Writes are
the admin's: each is gated by the same capability as its admin page
(``system.manage``, ``vtt.manage``, ``special_event.manage``) and goes through
the same service, which owns validation, icons and cache invalidation.

Systems also expose a small self-service write — declaring/withdrawing interest
in playing or running a system — reusing the same ``SystemService`` the
server-rendered system page calls.
"""

from flask import Blueprint, g, jsonify, request

from core.exceptions import UnauthorizedError
from core.permissions import SPECIAL_EVENT_MANAGE, SYSTEM_MANAGE, VTT_MANAGE
from core.services.game import GameService
from core.services.special_event import SpecialEventService
from core.services.system import SystemService
from core.services.vtt import VttService
from core.web.markdown import render_markdown
from qm.api.auth import api_login_optional, api_login_required, api_permission_required
from qm.api.schemas import load_json_body, special_event_schema, system_schema, vtt_schema

reference_data_bp = Blueprint("api_reference_data", __name__)

# Service instances
system_service = SystemService()
vtt_service = VttService()
special_event_service = SpecialEventService()
game_service = GameService()


# ---------------------------------------------------------------------------
# Systems
# ---------------------------------------------------------------------------


@reference_data_bp.route("/systems/", methods=["GET"])
@api_login_optional
def list_systems():
    """List all game systems.

    Returns:
        JSON array of system objects.
    """
    return jsonify(system_service.get_all_data())


@reference_data_bp.route("/systems/<int:id>/", methods=["GET"])
@api_login_optional
def get_system(id):
    """Get a game system by ID.

    Args:
        id: System ID.

    Returns:
        JSON system object, with its Markdown description also rendered to
        sanitized HTML (``description_html``).

    Raises:
        NotFoundError: If system does not exist.
    """
    system = system_service.get_by_id(id)
    return jsonify({**system.to_dict(), "description_html": _html(system.description)})


def _html(markdown: str | None) -> str | None:
    """Member-authored Markdown as sanitized HTML, or None when empty."""
    return str(render_markdown(markdown)) if markdown else None


@reference_data_bp.route("/systems/<int:id>/matchmaking/", methods=["GET"])
@api_login_optional
def get_system_matchmaking(id):
    """Who ran a system and who wants to play or run it (the system page's lists).

    Users are serialised with their public fields only: the page is public.

    Args:
        id: System ID.

    Returns:
        JSON object: ``gm_history``, ``gms_interested``, ``players_interested``
        (arrays of public users), ``my_interests`` (the caller's declared
        interests per role, all false when anonymous) and ``activity`` (how
        much the club plays the system: counts only, no names).

    Raises:
        NotFoundError: If system does not exist.
    """
    user_id = g.current_user["sub"] if g.current_user else None
    page = system_service.get_public_page(id, user_id)
    mine = page["my_interests"]
    activity = page["activity"]
    last_session = activity["last_session"]
    return jsonify(
        {
            "gm_history": [u.to_public_dict() for u in page["gm_history"]],
            "gms_interested": [i.user.to_public_dict() for i in page["gms_interested"]],
            "players_interested": [i.user.to_public_dict() for i in page["players_interested"]],
            "my_interests": {"player": mine.get("player", False), "gm": mine.get("gm", False)},
            "activity": {
                "windows": activity["windows"],
                "last_session": last_session.isoformat() if last_session else None,
            },
        }
    )


@reference_data_bp.route("/systems/<int:id>/run-history/", methods=["GET"])
@api_login_required
def get_system_run_history(id):
    """List GMs who have actually run this system, from game history.

    Args:
        id: System ID.

    Returns:
        JSON array of public users.

    Raises:
        NotFoundError: If system does not exist.
    """
    users = system_service.get_run_history(id)
    return jsonify([u.to_public_dict() for u in users])


@reference_data_bp.route("/systems/<int:id>/interests/", methods=["GET"])
@api_login_required
def list_system_interests(id):
    """List users who declared interest in a system for a given role.

    Query parameters:
        role: "player" or "gm" (required).

    Returns:
        JSON array of public users.

    Raises:
        NotFoundError: If system does not exist.
        ValidationError: If role is missing or unrecognized.
    """
    role = request.args.get("role", "")
    interests = system_service.get_interested(id, role)
    return jsonify([i.user.to_public_dict() for i in interests])


@reference_data_bp.route("/systems/<int:id>/interests/", methods=["POST"])
@api_login_required
def toggle_system_interest(id):
    """Add or remove the current user's declared interest in a system.

    Declaring GM interest requires the caller to be GM-flagged, mirroring
    the session-based gate used by the server-rendered system page.

    Request body:
        role: "player" or "gm" (required).
        note: Optional free text, used only when adding a new interest.

    Returns:
        JSON ``{"added": bool}``.

    Raises:
        NotFoundError: If system does not exist.
        ValidationError: If role is missing or unrecognized.
        UnauthorizedError: If declaring GM interest without GM access.
    """
    payload = request.get_json(silent=True) or {}
    role = payload.get("role", "")
    if role == "gm" and not g.current_user.get("is_gm", False):
        raise UnauthorizedError("GM access required.", action="gm")

    added = system_service.toggle_interest(
        id, g.current_user["sub"], role, note=payload.get("note") or None
    )
    return jsonify({"added": added})


@reference_data_bp.route("/systems/", methods=["POST"])
@api_permission_required(SYSTEM_MANAGE)
def create_system():
    """Create a system (``system.manage``).

    Returns:
        Tuple of (JSON system, 201).

    Raises:
        ValidationError: If the body is invalid or the name is taken.
    """
    data = load_json_body(system_schema)
    item = system_service.create(**data)
    return jsonify(item.to_dict()), 201


@reference_data_bp.route("/systems/<int:id>/", methods=["PATCH"])
@api_permission_required(SYSTEM_MANAGE)
def update_system(id):
    """Update some fields of a system (``system.manage``).

    Args:
        id: System ID.

    Returns:
        JSON updated system.

    Raises:
        ValidationError: If the body is invalid or the new name is taken.
    """
    data = load_json_body(system_schema, partial=True)
    return jsonify(system_service.update(id, data).to_dict())


@reference_data_bp.route("/systems/<int:id>/", methods=["DELETE"])
@api_permission_required(SYSTEM_MANAGE)
def delete_system(id):
    """Delete a system (``system.manage``).

    Args:
        id: System ID.

    Returns:
        Empty 204 response.
    """
    system_service.delete(id)
    return "", 204


# ---------------------------------------------------------------------------
# VTTs
# ---------------------------------------------------------------------------


@reference_data_bp.route("/vtts/", methods=["GET"])
@api_login_optional
def list_vtts():
    """List all virtual tabletops.

    Returns:
        JSON array of VTT objects.
    """
    return jsonify(vtt_service.get_all_data())


@reference_data_bp.route("/vtts/<int:id>/", methods=["GET"])
@api_login_required
def get_vtt(id):
    """Get a VTT by ID.

    Args:
        id: VTT ID.

    Returns:
        JSON VTT object.

    Raises:
        NotFoundError: If VTT does not exist.
    """
    vtt = vtt_service.get_by_id(id)
    return jsonify(vtt.to_dict())


@reference_data_bp.route("/vtts/", methods=["POST"])
@api_permission_required(VTT_MANAGE)
def create_vtt():
    """Create a VTT (``vtt.manage``).

    Returns:
        Tuple of (JSON VTT, 201).

    Raises:
        ValidationError: If the body is invalid or the name is taken.
    """
    data = load_json_body(vtt_schema)
    item = vtt_service.create(**data)
    return jsonify(item.to_dict()), 201


@reference_data_bp.route("/vtts/<int:id>/", methods=["PATCH"])
@api_permission_required(VTT_MANAGE)
def update_vtt(id):
    """Update some fields of a VTT (``vtt.manage``).

    Args:
        id: Vtt ID.

    Returns:
        JSON updated VTT.

    Raises:
        ValidationError: If the body is invalid or the new name is taken.
    """
    data = load_json_body(vtt_schema, partial=True)
    return jsonify(vtt_service.update(id, data).to_dict())


@reference_data_bp.route("/vtts/<int:id>/", methods=["DELETE"])
@api_permission_required(VTT_MANAGE)
def delete_vtt(id):
    """Delete a VTT (``vtt.manage``).

    Args:
        id: Vtt ID.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If the VTT does not exist.
        ResourceInUseError: If a game still uses it.
    """
    vtt_service.delete(id)
    return "", 204


# ---------------------------------------------------------------------------
# Special Events
# ---------------------------------------------------------------------------


@reference_data_bp.route("/special-events/", methods=["GET"])
@api_login_optional
def list_special_events():
    """List special events, optionally filtered by active status.

    Public: the navigation lists active events to anonymous visitors too, and the
    leaderboard's event picker is on a public page.

    Query parameters:
        active: If ``true``, only return active events.

    Returns:
        JSON array of special event objects.
    """
    active_only = request.args.get("active", "").lower() == "true"
    events = special_event_service.get_all(active_only=active_only)
    return jsonify([e.to_dict() for e in events])


@reference_data_bp.route("/special-events/<int:id>/", methods=["GET"])
@api_login_optional
def get_special_event(id):
    """Get a special event by ID.

    Public, like the event's game list (``/annonces/?event=<id>``).

    Args:
        id: Special event ID.

    Returns:
        JSON special event object.

    Raises:
        NotFoundError: If special event does not exist.
    """
    event = special_event_service.get_by_id(id)
    return jsonify(event.to_dict())


@reference_data_bp.route("/special-events/<int:id>/games/", methods=["GET"])
@api_permission_required(SPECIAL_EVENT_MANAGE)
def list_special_event_games(id):
    """List every game of a special event, drafts included (``special_event.manage``).

    The admin's view of an event (its public list, ``GET /games/?special_event=``,
    leaves the drafts out).

    Args:
        id: Special event ID.

    Returns:
        JSON array of ``EventGame`` (the game's columns and its GM, public fields).

    Raises:
        NotFoundError: If special event does not exist.
    """
    special_event_service.get_by_id(id)
    return jsonify(
        [
            {**game.to_dict(), "gm": game.gm.to_public_dict() if game.gm else None}
            for game in game_service.list_by_special_event(id)
        ]
    )


@reference_data_bp.route("/special-events/", methods=["POST"])
@api_permission_required(SPECIAL_EVENT_MANAGE)
def create_special_event():
    """Create a special event (``special_event.manage``).

    Returns:
        Tuple of (JSON special event, 201).

    Raises:
        ValidationError: If the body is invalid or the name is taken.
    """
    data = load_json_body(special_event_schema)
    item = special_event_service.create(**data)
    return jsonify(item.to_dict()), 201


@reference_data_bp.route("/special-events/<int:id>/", methods=["PATCH"])
@api_permission_required(SPECIAL_EVENT_MANAGE)
def update_special_event(id):
    """Update some fields of a special event (``special_event.manage``).

    Args:
        id: Special event ID.

    Returns:
        JSON updated special event.

    Raises:
        ValidationError: If the body is invalid or the new name is taken.
    """
    data = load_json_body(special_event_schema, partial=True)
    return jsonify(special_event_service.update(id, data).to_dict())


@reference_data_bp.route("/special-events/<int:id>/", methods=["DELETE"])
@api_permission_required(SPECIAL_EVENT_MANAGE)
def delete_special_event(id):
    """Delete a special event (``special_event.manage``).

    Args:
        id: Special event ID.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If the event does not exist.
        ResourceInUseError: If a game belongs to it.
    """
    special_event_service.delete(id)
    return "", 204

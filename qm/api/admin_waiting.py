"""What waits for an admin (``/admin/waiting/``): the admin dashboard's counts and the menus' badges."""

from dataclasses import asdict

from flask import Blueprint, jsonify

from core.services.admin_waiting import AdminWaitingService
from qm.api.auth import api_login_required, load_current_user

admin_waiting_bp = Blueprint("api_admin_waiting", __name__)

admin_waiting_service = AdminWaitingService()


@admin_waiting_bp.route("/admin/waiting/", methods=["GET"])
@api_login_required
def get_admin_waiting():
    """Count what waits for the caller in the admin sections they may open.

    Roles and capabilities are read live; a member without any admin section
    gets every count as null.

    Returns:
        JSON ``AdminWaiting``: one count per kind, null where the caller may not open its section.
    """
    return jsonify(asdict(admin_waiting_service.waiting(load_current_user())))

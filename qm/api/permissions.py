"""RBAC grant endpoints (``permissions.manage``).

The capability catalog is fixed in code (``core.permissions``); grants (which
Discord role or user holds what) go through ``PermissionService``, which
validates them and drops the affected users' cached permission sets.
"""

from flask import Blueprint, g, jsonify

from core.models import PermissionGrant
from core.services.permission import PermissionService
from qm.api.auth import api_permission_required
from qm.api.schemas import load_json_body, permission_grant_schema

permissions_bp = Blueprint("api_permissions", __name__, url_prefix="/permissions")

permission_service = PermissionService()

_PERMISSION = "permissions.manage"


def _grant_dict(grant: PermissionGrant, label: str | None) -> dict:
    return {
        "id": grant.id,
        "permission_key": grant.permission_key,
        "subject_type": grant.subject_type,
        "subject_id": grant.subject_id,
        "subject_label": label or grant.subject_id,
        "granted_by_id": grant.granted_by_id,
        "created_at": grant.created_at.isoformat() if grant.created_at else None,
    }


@permissions_bp.route("/", methods=["GET"])
@api_permission_required(_PERMISSION)
def list_permissions():
    """List the capability catalog and the current grants.

    Subject labels are role names (one Discord call when a role grant exists)
    and user names, falling back to the raw id.

    Returns:
        JSON ``{"catalog": [...], "grants": [...]}``.
    """
    grants = permission_service.list_grants()
    labels = permission_service.subject_labels(grants)
    return jsonify(
        {
            "catalog": [{"key": p.key, "label": p.label} for p in permission_service.catalog()],
            "grants": [_grant_dict(grant, labels.get(grant.id)) for grant in grants],
        }
    )


@permissions_bp.route("/grants/", methods=["POST"])
@api_permission_required(_PERMISSION)
def grant_permission():
    """Grant a capability to a Discord role or a user (idempotent).

    Returns:
        Tuple of (JSON grant, 201).

    Raises:
        ValidationError: If the body is invalid or the capability is unknown.
    """
    body = load_json_body(permission_grant_schema)
    grant = permission_service.grant(
        key=body["permission_key"],
        subject_type=body["subject_type"],
        subject_id=body["subject_id"],
        granted_by_id=g.api_user.id,
    )
    return jsonify(
        _grant_dict(grant, permission_service.subject_labels([grant]).get(grant.id))
    ), 201


@permissions_bp.route("/grants/<int:grant_id>/", methods=["DELETE"])
@api_permission_required(_PERMISSION)
def revoke_permission(grant_id):
    """Revoke a grant (no-op for an unknown id).

    Args:
        grant_id: PermissionGrant ID.

    Returns:
        Empty 204 response.
    """
    permission_service.revoke(grant_id)
    return "", 204

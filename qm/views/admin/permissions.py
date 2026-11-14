"""Admin routes for managing granular permissions (RBAC grants)."""

# Third-party imports
from flask import flash, redirect, render_template, request, session, url_for

# Local imports
from core.exceptions import ValidationError
from core.models import PermissionGrant
from core.services.permission import PermissionService
from qm.views.admin import admin_bp
from qm.views.auth import require_permission

permission_service = PermissionService()


@admin_bp.route("/permissions/", methods=["GET"])
@require_permission("permissions.manage")
def list_permissions():
    """Render the capability catalog with each capability's current grants."""
    grants = permission_service.list_grants()
    return render_template(
        "admin/permissions/list.html",
        catalog=permission_service.catalog(),
        grants_by_key=permission_service.grants_by_key(),
        subject_labels=permission_service.subject_labels(grants),
        subject_role=PermissionGrant.SUBJECT_ROLE,
        subject_user=PermissionGrant.SUBJECT_USER,
    )


@admin_bp.route("/permissions/grant", methods=["POST"])
@require_permission("permissions.manage")
def grant_permission():
    """Grant a capability to a Discord role or an individual user."""
    try:
        permission_service.grant(
            key=request.form.get("permission_key", ""),
            subject_type=request.form.get("subject_type", ""),
            subject_id=request.form.get("subject_id", ""),
            granted_by_id=session.get("user_id"),
        )
        flash("Permission accordée.", "success")
    except ValidationError:
        flash("Permission invalide ; vérifiez les champs saisis.", "danger")
    return redirect(url_for("admin.list_permissions"))


@admin_bp.route("/permissions/<int:grant_id>/revoke", methods=["POST"])
@require_permission("permissions.manage")
def revoke_permission(grant_id):
    """Revoke an existing grant."""
    permission_service.revoke(grant_id)
    flash("Permission révoquée.", "success")
    return redirect(url_for("admin.list_permissions"))

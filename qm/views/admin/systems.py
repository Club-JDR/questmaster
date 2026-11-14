"""Admin routes for managing game systems."""

# Third-party imports
from flask import flash, redirect, render_template, request, url_for

# Local imports
from config.constants import ADMIN_PAGE_SIZE
from core.exceptions import NotFoundError, ResourceInUseError, ValidationError
from core.services.media import MediaService
from core.services.system import SystemService
from qm.views.admin import admin_bp, get_list_params
from qm.views.auth import require_permission

system_service = SystemService()
media_service = MediaService()

_VALIDATION_MESSAGES_BY_FIELD = {
    "name": "Ce nom de système existe déjà.",
    "reference_url": "Le lien de référence doit être une URL http(s) absolue.",
    "icon_media_id": "L'icône doit être une image de la médiathèque.",
}


def _flash_validation_error(error: ValidationError) -> None:
    """Flash a French message for a ``SystemService`` validation failure.

    Args:
        error: The English domain exception raised by the service.
    """
    message = _VALIDATION_MESSAGES_BY_FIELD.get(
        error.field, "Les informations saisies sont invalides."
    )
    flash(message, "danger")


@admin_bp.route("/systems/", methods=["GET"])
@require_permission("system.manage")
def list_systems():
    """List game systems with search and pagination."""
    page, search = get_list_params()
    pagination = system_service.list_paginated(page=page, per_page=ADMIN_PAGE_SIZE, search=search)
    return render_template("admin/systems/list.html", pagination=pagination, search=search)


@admin_bp.route("/systems/new", methods=["GET", "POST"])
@require_permission("system.manage")
def create_system():
    """Create a new game system."""
    if request.method == "POST":
        try:
            system_service.create(
                name=request.form.get("name", "").strip(),
                icon=request.form.get("icon", "").strip() or None,
                description=request.form.get("description", "").strip() or None,
                reference_url=request.form.get("reference_url", "").strip() or None,
                icon_media_id=request.form.get("icon_media_id") or None,
            )
            flash("Système créé.", "success")
            return redirect(url_for("admin.list_systems"))
        except ValidationError as e:
            _flash_validation_error(e)

    return render_template(
        "admin/systems/form.html", system=None, images=media_service.list_images()
    )


@admin_bp.route("/systems/<int:system_id>/edit", methods=["GET", "POST"])
@require_permission("system.manage")
def edit_system(system_id):
    """Edit an existing game system."""
    try:
        system = system_service.get_by_id(system_id)
    except NotFoundError:
        flash("Système introuvable.", "danger")
        return redirect(url_for("admin.list_systems"))

    if request.method == "POST":
        try:
            system_service.update(
                system_id,
                {
                    "name": request.form.get("name", "").strip(),
                    "icon": request.form.get("icon", "").strip() or None,
                    "description": request.form.get("description", "").strip() or None,
                    "reference_url": request.form.get("reference_url", "").strip() or None,
                    "icon_media_id": request.form.get("icon_media_id") or None,
                },
            )
            flash("Système mis à jour.", "success")
            return redirect(url_for("admin.list_systems"))
        except ValidationError as e:
            _flash_validation_error(e)

    return render_template(
        "admin/systems/form.html", system=system, images=media_service.list_images()
    )


@admin_bp.route("/systems/<int:system_id>/delete", methods=["POST"])
@require_permission("system.manage")
def delete_system(system_id):
    """Delete a game system."""
    try:
        system_service.delete(system_id)
    except ResourceInUseError:
        flash("Ce système est utilisé par des annonces : il ne peut pas être supprimé.", "danger")
        return redirect(url_for("admin.list_systems"))
    flash("Système supprimé.", "success")
    return redirect(url_for("admin.list_systems"))

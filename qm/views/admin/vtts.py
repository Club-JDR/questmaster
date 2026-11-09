"""Admin routes for managing virtual tabletops (VTTs)."""

# Third-party imports
from flask import flash, redirect, render_template, request, url_for

# Local imports
from config.constants import ADMIN_PAGE_SIZE
from core.exceptions import NotFoundError, ValidationError
from core.services.media import MediaService
from core.services.vtt import VttService
from qm.views.admin import admin_bp, get_list_params
from qm.views.auth import require_permission

vtt_service = VttService()
media_service = MediaService()

_VALIDATION_MESSAGES_BY_FIELD = {
    "name": "Ce nom de VTT existe déjà.",
    "icon_media_id": "L'icône doit être une image de la médiathèque.",
}


def _flash_validation_error(error: ValidationError) -> None:
    """Flash a French message for a ``VttService`` validation failure.

    Args:
        error: The English domain exception raised by the service.
    """
    message = _VALIDATION_MESSAGES_BY_FIELD.get(
        error.field, "Les informations saisies sont invalides."
    )
    flash(message, "danger")


@admin_bp.route("/vtts/", methods=["GET"])
@require_permission("vtt.manage")
def list_vtts():
    """List VTTs with search and pagination."""
    page, search = get_list_params()
    pagination = vtt_service.list_paginated(page=page, per_page=ADMIN_PAGE_SIZE, search=search)
    return render_template("admin/vtts/list.html", pagination=pagination, search=search)


@admin_bp.route("/vtts/new", methods=["GET", "POST"])
@require_permission("vtt.manage")
def create_vtt():
    """Create a new VTT."""
    if request.method == "POST":
        try:
            vtt_service.create(
                name=request.form.get("name", "").strip(),
                icon=request.form.get("icon", "").strip() or None,
                icon_media_id=request.form.get("icon_media_id") or None,
            )
            flash("VTT créé.", "success")
            return redirect(url_for("admin.list_vtts"))
        except ValidationError as e:
            _flash_validation_error(e)

    return render_template("admin/vtts/form.html", vtt=None, images=media_service.list_images())


@admin_bp.route("/vtts/<int:vtt_id>/edit", methods=["GET", "POST"])
@require_permission("vtt.manage")
def edit_vtt(vtt_id):
    """Edit an existing VTT."""
    try:
        vtt = vtt_service.get_by_id(vtt_id)
    except NotFoundError:
        flash("VTT introuvable.", "danger")
        return redirect(url_for("admin.list_vtts"))

    if request.method == "POST":
        try:
            vtt_service.update(
                vtt_id,
                {
                    "name": request.form.get("name", "").strip(),
                    "icon": request.form.get("icon", "").strip() or None,
                    "icon_media_id": request.form.get("icon_media_id") or None,
                },
            )
            flash("VTT mis à jour.", "success")
            return redirect(url_for("admin.list_vtts"))
        except ValidationError as e:
            _flash_validation_error(e)

    return render_template("admin/vtts/form.html", vtt=vtt, images=media_service.list_images())


@admin_bp.route("/vtts/<int:vtt_id>/delete", methods=["POST"])
@require_permission("vtt.manage")
def delete_vtt(vtt_id):
    """Delete a VTT."""
    vtt_service.delete(vtt_id)
    flash("VTT supprimé.", "success")
    return redirect(url_for("admin.list_vtts"))

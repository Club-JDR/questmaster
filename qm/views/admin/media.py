"""Admin routes for the media library (images and PDF documents).

Uploads are admin-only (``media.upload``): members never upload files to
QuestMaster. Files are checked and converted by ``MediaService``.
"""

# Third-party imports
from flask import current_app, flash, redirect, render_template, request, session, url_for

# Local imports
from config.constants import ADMIN_PAGE_SIZE
from core.exceptions import NotFoundError, ResourceInUseError, ValidationError
from core.services.media import MediaService
from qm.views.admin import admin_bp, get_list_params
from qm.views.auth import require_permission

media_service = MediaService()

_FIELD_MESSAGES = {
    "file": "Le fichier n'est pas une image (JPEG, PNG, WebP, GIF, AVIF) ou un PDF valide.",
    "alt_text": "Décrivez l'image (texte alternatif) ou cochez « image décorative ».",
}
_CODE_MESSAGES = {
    "TOO_LARGE": "Le fichier est trop volumineux.",
    "PIXELS": "L'image est trop grande (40 mégapixels maximum).",
    "IN_USE": "Ce média est utilisé (page, actualité, système ou VTT) : retirez-le d'abord.",
}


def _flash_validation_error(error: ValidationError) -> None:
    """Flash a French message for a media validation failure.

    Args:
        error: The English domain exception raised by the service.
    """
    message = _CODE_MESSAGES.get(error.code) or _FIELD_MESSAGES.get(
        error.field, "Les informations saisies sont invalides."
    )
    flash(message, "danger")


def _description_form() -> dict:
    """Read the alt text fields of the media forms."""
    return {
        "alt_text": request.form.get("alt_text", ""),
        "is_decorative": request.form.get("is_decorative") == "on",
    }


@admin_bp.route("/media/", methods=["GET"])
@require_permission("media.upload")
def list_media():
    """List the media library with search and pagination, plus the upload form."""
    page, search = get_list_params()
    pagination = media_service.list_paginated(page=page, per_page=ADMIN_PAGE_SIZE, search=search)
    return render_template(
        "admin/media/list.html",
        pagination=pagination,
        search=search,
        max_upload_mb=current_app.config["MEDIA_MAX_UPLOAD_BYTES"] // (1024 * 1024),
    )


@admin_bp.route("/media/upload", methods=["POST"])
@require_permission("media.upload")
def upload_media():
    """Upload a file to the media library."""
    file = request.files.get("file")
    if file is None or not file.filename:
        flash("Choisissez un fichier à téléverser.", "danger")
        return redirect(url_for("admin.list_media"))
    try:
        media = media_service.upload(
            file.read(), file.filename, _description_form(), session.get("user_id")
        )
        flash("Fichier ajouté à la médiathèque.", "success")
        return redirect(url_for("admin.edit_media", media_id=media.id))
    except ValidationError as e:
        _flash_validation_error(e)
    return redirect(url_for("admin.list_media"))


@admin_bp.route("/media/<int:media_id>/edit", methods=["GET", "POST"])
@require_permission("media.upload")
def edit_media(media_id: int):
    """Show a media (URL, usage) and edit its text alternative.

    Args:
        media_id: Media ID.
    """
    try:
        media = media_service.get(media_id)
    except NotFoundError:
        flash("Média introuvable.", "danger")
        return redirect(url_for("admin.list_media"))

    if request.method == "POST":
        try:
            media_service.update_description(media_id, _description_form())
            flash("Description enregistrée.", "success")
            return redirect(url_for("admin.edit_media", media_id=media_id))
        except ValidationError as e:
            _flash_validation_error(e)
    return render_template(
        "admin/media/edit.html",
        media=media,
        references=media_service.count_references(media_id),
    )


@admin_bp.route("/media/<int:media_id>/delete", methods=["POST"])
@require_permission("media.upload")
def delete_media(media_id: int):
    """Delete a media, unless something still uses it.

    Args:
        media_id: Media ID.
    """
    try:
        media_service.delete(media_id)
        flash("Média supprimé.", "success")
    except NotFoundError:
        flash("Média introuvable.", "danger")
    except ResourceInUseError:
        flash(_CODE_MESSAGES["IN_USE"], "danger")
        return redirect(url_for("admin.edit_media", media_id=media_id))
    return redirect(url_for("admin.list_media"))

"""Media library endpoints (``media.upload``): images and PDF documents.

Thin controllers over ``MediaService``, which checks and converts uploads
(images re-encoded to WebP with width variants) and refuses deleting a media
something still uses. The upload is the API's only ``multipart/form-data``
endpoint, and the only one allowed bodies up to ``MEDIA_MAX_UPLOAD_BYTES``
(``UPLOAD_ENDPOINTS`` in ``qm/__init__.py``).
"""

from flask import Blueprint, current_app, g, jsonify, request

from config.constants import MEDIA_KIND_IMAGE
from core.exceptions import ValidationError
from core.models import Media
from core.permissions import MEDIA_UPLOAD, SITE_EDIT, SYSTEM_MANAGE, VTT_MANAGE
from core.services.media import MediaService
from core.utils.media import media_srcset, media_url
from qm.api.auth import api_any_permission_required, api_permission_required
from qm.api.pagination import paginated_response, parse_pagination_args
from qm.api.schemas import load_json_body, media_description_schema

media_bp = Blueprint("api_media", __name__, url_prefix="/media")

media_service = MediaService()

# The sections whose forms pick an image of the library (``GET /media/images/``).
_PICKER_PERMISSIONS = (MEDIA_UPLOAD, SYSTEM_MANAGE, VTT_MANAGE, SITE_EDIT)


def _media_dict(media: Media) -> dict:
    """Serialise a media (the ``Media`` schema).

    Args:
        media: Media instance.

    Returns:
        Its columns with its public ``url`` and, for an image, its ``srcset``.
    """
    return {
        **media.to_dict(),
        "url": media_url(media),
        "srcset": media_srcset(media) if media.kind == MEDIA_KIND_IMAGE else None,
    }


@media_bp.route("/", methods=["GET"])
@api_permission_required(MEDIA_UPLOAD)
def list_media():
    """List the media library, most recent first, paginated.

    Query parameters:
        page, per_page: Pagination.
        search: Matched against the file name and the alt text.

    Returns:
        Paginated JSON envelope of media, plus ``max_upload_bytes``.
    """
    page, per_page = parse_pagination_args()
    pagination = media_service.list_paginated(
        page=page, per_page=per_page, search=(request.args.get("search") or "").strip() or None
    )
    return paginated_response(
        [_media_dict(m) for m in pagination.items],
        pagination.total,
        page,
        per_page,
        max_upload_bytes=current_app.config["MEDIA_MAX_UPLOAD_BYTES"],
    )


@media_bp.route("/images/", methods=["GET"])
@api_any_permission_required(*_PICKER_PERMISSIONS)
def list_image_choices():
    """List every image, most recent first, for the media picker of the admin forms.

    Open to the sections whose forms pick an image (systems, VTTs, site
    contents), not only to the media library's managers: the forms list
    the same images to them.

    Returns:
        JSON array of ``MediaChoice`` (id, names and a 320 px thumbnail URL).
    """
    return jsonify(
        [
            {
                "id": image.id,
                "original_name": image.original_name,
                "alt_text": image.alt_text,
                "thumbnail_url": media_url(image, 320),
            }
            for image in media_service.list_images()
        ]
    )


@media_bp.route("/", methods=["POST"])
@api_permission_required(MEDIA_UPLOAD)
def upload_media():
    """Upload a file (``multipart/form-data``: ``file``, ``alt_text``, ``is_decorative``).

    Returns:
        Tuple of (JSON media, 201).

    Raises:
        ValidationError: If no file is sent, or it is empty, too large
            (``TOO_LARGE``), of an unsupported type, or an informative image
            lacks alt text.
    """
    file = request.files.get("file")
    if file is None or not file.filename:
        raise ValidationError("A file is required.", field="file")
    data = {
        "alt_text": request.form.get("alt_text", ""),
        "is_decorative": request.form.get("is_decorative", "").lower() in ("1", "true", "on"),
    }
    media = media_service.upload(file.read(), file.filename, data, g.api_user.id)
    return jsonify(_media_dict(media)), 201


@media_bp.route("/<int:media_id>/", methods=["GET"])
@api_permission_required(MEDIA_UPLOAD)
def get_media(media_id):
    """Get a media and how many contents use it.

    Args:
        media_id: Media ID.

    Returns:
        JSON media with ``references`` and who uploaded it (``uploaded_by``).

    Raises:
        NotFoundError: If the media does not exist.
    """
    media = media_service.get(media_id)
    uploader = media.uploaded_by
    return jsonify(
        {
            **_media_dict(media),
            "references": media_service.count_references(media_id),
            "uploaded_by": uploader.to_public_dict() if uploader is not None else None,
        }
    )


@media_bp.route("/<int:media_id>/", methods=["PATCH"])
@api_permission_required(MEDIA_UPLOAD)
def update_media(media_id):
    """Change a media's text alternative.

    Args:
        media_id: Media ID.

    Returns:
        JSON media.

    Raises:
        NotFoundError: If the media does not exist.
        ValidationError: If an informative image is left without alt text.
    """
    data = load_json_body(media_description_schema)
    return jsonify(_media_dict(media_service.update_description(media_id, data)))


@media_bp.route("/<int:media_id>/", methods=["DELETE"])
@api_permission_required(MEDIA_UPLOAD)
def delete_media(media_id):
    """Delete a media and its files, unless something still uses it.

    Args:
        media_id: Media ID.

    Returns:
        Empty 204 response.

    Raises:
        NotFoundError: If the media does not exist.
        ResourceInUseError: If a page, article, system or VTT uses it.
    """
    media_service.delete(media_id)
    return "", 204

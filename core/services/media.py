"""Media service: admin-only media library (images and PDF documents).

Members never upload files; only admins (``media.upload``) can, from the
QuestMaster admin. Every file is checked on its *content* and images are
re-encoded, so stored files never carry the uploaded bytes as is.
"""

import logging
import uuid
import warnings
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from config.constants import MEDIA_IMAGE_WIDTHS, MEDIA_KIND_DOCUMENT, MEDIA_KIND_IMAGE
from config.settings import Settings
from core.exceptions import NotFoundError, ResourceInUseError, ValidationError
from core.extensions import db
from core.models import Media
from core.repositories.base import Pagination
from core.repositories.media import MediaRepository
from core.utils.logger import sanitize_log_value
from core.utils.media import media_url, variant_path, variant_widths
from core.utils.timezone import now_utc

logger = logging.getLogger(__name__)

# Formats Pillow must recognise for an upload to be accepted as an image.
# No SVG: it is a script vector (XSS); brand SVGs are versioned in assets/.
ACCEPTED_IMAGE_FORMATS = frozenset({"JPEG", "PNG", "WEBP", "GIF", "AVIF"})
# Decompression bomb guard: refuse images above 40 megapixels.
MAX_IMAGE_PIXELS = 40_000_000
WEBP_QUALITY = 82
PDF_SIGNATURE = b"%PDF-"
ORIGINAL_NAME_MAX_LENGTH = 255


class MediaService:
    """Store, describe and delete files of the admin media library."""

    def __init__(
        self,
        repository: MediaRepository | None = None,
        root: str | Path | None = None,
        max_bytes: int | None = None,
    ):
        self.repo = repository or MediaRepository()
        self.root = Path(root or Settings.MEDIA_ROOT)
        self.max_bytes = max_bytes or Settings.MEDIA_MAX_UPLOAD_BYTES

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def list_paginated(
        self, page: int = 1, per_page: int = 25, search: str | None = None
    ) -> Pagination:
        """Get a paginated, optionally searched, list of media.

        Args:
            page: Page number (1-based).
            per_page: Items per page.
            search: Optional term matched against file name and alt text.

        Returns:
            Pagination result of Media instances, most recent first.
        """
        return self.repo.paginate(page=page, per_page=per_page, search=search)

    def list_images(self) -> list[Media]:
        """List every image, most recent first (media picker).

        Returns:
            Image media.
        """
        return self.repo.list_images()

    def get(self, media_id: int) -> Media:
        """Get a media by ID.

        Args:
            media_id: Media ID.

        Returns:
            The media.

        Raises:
            NotFoundError: If the media does not exist.
        """
        media = self.repo.get_by_id(media_id)
        if media is None:
            raise NotFoundError(
                f"Media with id {media_id} not found", resource_type="media", resource_id=media_id
            )
        return media

    def count_references(self, media_id: int) -> int:
        """Count the contents and settings using a media.

        Args:
            media_id: Media ID.

        Returns:
            Number of references (pages and posts, their text included, systems, VTTs).
        """
        return self.repo.count_references(media_id)

    def resolve_image(
        self, media_id: int | str | None, field: str = "icon_media_id"
    ) -> tuple[int | None, str | None]:
        """Validate an optional image reference and return its public URL.

        Used by every form that picks an image from the library (system and
        VTT icons, site sharing and cover images).

        Args:
            media_id: Media ID (int or numeric string), or None/empty.
            field: Form field reported by the ``ValidationError``.

        Returns:
            ``(media_id, url)``, or ``(None, None)`` when no image is chosen.

        Raises:
            ValidationError: If the media does not exist or is not an image.
        """
        if media_id in (None, ""):
            return None, None
        try:
            media = self.repo.get_by_id(int(media_id))
        except (TypeError, ValueError) as e:
            raise ValidationError("Invalid media.", field=field) from e
        if media is None or media.kind != MEDIA_KIND_IMAGE:
            raise ValidationError("Media must be an existing image.", field=field)
        return media.id, media_url(media)

    def apply_icon_choice(self, data: dict) -> None:
        """Turn an ``icon_media_id`` choice into the stored icon URL (in place).

        When an image of the media library is picked, ``icon`` is set to its
        public URL so templates and Discord embeds keep reading ``icon``.
        Shared by the system and VTT forms.

        Args:
            data: Field values, possibly holding ``icon_media_id``.
        """
        if "icon_media_id" not in data:
            return
        media_id, url = self.resolve_image(data["icon_media_id"])
        data["icon_media_id"] = media_id
        if url:
            data["icon"] = url

    # ------------------------------------------------------------------
    # Upload
    # ------------------------------------------------------------------

    @staticmethod
    def _clean_description(data: dict[str, Any], kind: str) -> tuple[str | None, bool]:
        """Validate the text alternative of a media.

        Args:
            data: ``alt_text`` and ``is_decorative`` values.
            kind: Media kind.

        Returns:
            ``(alt_text, is_decorative)``.

        Raises:
            ValidationError: If an informative image has no text alternative.
        """
        alt_text = (data.get("alt_text") or "").strip() or None
        is_decorative = bool(data.get("is_decorative")) and kind == MEDIA_KIND_IMAGE
        if kind == MEDIA_KIND_IMAGE and not is_decorative and not alt_text:
            raise ValidationError("Images need a text alternative.", field="alt_text")
        return (None if is_decorative else alt_text), is_decorative

    @staticmethod
    def _open_image(content: bytes) -> Image.Image:
        """Decode an upload as an accepted raster image.

        Args:
            content: Uploaded bytes.

        Returns:
            The decoded image, EXIF orientation applied, in RGB or RGBA.

        Raises:
            ValidationError: If the content is not an accepted image, is
                corrupted or exceeds the pixel limit.
        """
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            try:
                with Image.open(BytesIO(content)) as probe:
                    if probe.format not in ACCEPTED_IMAGE_FORMATS:
                        raise ValidationError("Unsupported image format.", field="file")
                    if probe.width * probe.height > MAX_IMAGE_PIXELS:
                        raise ValidationError("Image is too large.", field="file", code="PIXELS")
                    probe.verify()
                image = Image.open(BytesIO(content))
                image.load()
            except (
                Image.DecompressionBombError,
                Image.DecompressionBombWarning,
                OSError,  # also PIL's UnidentifiedImageError
                SyntaxError,
                ValueError,
            ) as e:
                raise ValidationError("File is not a valid image.", field="file") from e
        image = ImageOps.exif_transpose(image)
        has_alpha = image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info
        return image.convert("RGBA" if has_alpha else "RGB")

    def thumbnail(self, content: bytes, width: int) -> bytes:
        """Make a small WebP copy of an image, without storing it.

        Args:
            content: The image's bytes.
            width: Its width at most.

        Returns:
            The copy's bytes.

        Raises:
            ValidationError: If it is not an accepted image.
        """
        image = self._open_image(content)
        image.thumbnail((width, width * 2), Image.Resampling.LANCZOS)
        copy = BytesIO()
        image.save(copy, "WEBP", quality=WEBP_QUALITY)
        return copy.getvalue()

    def _write_webp(self, image: Image.Image, width: int, path: str) -> int:
        """Write a WebP copy of an image scaled down to ``width``.

        Args:
            image: Decoded image.
            width: Target width (never upscaled).
            path: Storage path relative to the media root.

        Returns:
            Written file size in bytes.
        """
        copy = image.copy()
        copy.thumbnail((width, image.height), Image.Resampling.LANCZOS)
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        # Re-encoding drops EXIF/GPS metadata and neutralises polyglot files.
        copy.save(target, "WEBP", quality=WEBP_QUALITY, method=4)
        return target.stat().st_size

    def _store_image(self, content: bytes, stem: str) -> dict:
        """Re-encode an image to WebP with its resized variants.

        Args:
            content: Uploaded bytes.
            stem: Storage path without extension (``2026/11/<uuid>``).

        Returns:
            Media fields (path, mime, size, width, height).
        """
        image = self._open_image(content)
        width = min(image.width, MEDIA_IMAGE_WIDTHS[-1])
        height = max(1, round(image.height * width / image.width))
        path = f"{stem}.webp"
        size = self._write_webp(image, width, path)
        for variant in variant_widths(width):
            self._write_webp(image, variant, variant_path(path, variant))
        return {"path": path, "mime": "image/webp", "size": size, "width": width, "height": height}

    def _store_document(self, content: bytes, stem: str) -> dict:
        """Store a PDF document as is.

        Args:
            content: Uploaded bytes (already checked to start like a PDF).
            stem: Storage path without extension.

        Returns:
            Media fields (path, mime, size).
        """
        path = f"{stem}.pdf"
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return {"path": path, "mime": "application/pdf", "size": len(content)}

    def _remove_files(self, media: Media) -> None:
        """Delete a media's main file and image variants from disk."""
        paths = [media.path]
        if media.kind == MEDIA_KIND_IMAGE:
            paths += [variant_path(media.path, w) for w in variant_widths(media.width)]
        for path in paths:
            (self.root / path).unlink(missing_ok=True)

    def _remove_partial_files(self, stem: str) -> None:
        """Delete whatever a failed upload wrote.

        Args:
            stem: Storage path without extension (``2026/11/<uuid>``).
        """
        target = self.root / stem
        for file in target.parent.glob(f"{target.name}*"):
            file.unlink(missing_ok=True)

    def upload(
        self, content: bytes, original_name: str, data: dict, uploader_id: str | None
    ) -> Media:
        """Check, convert and store an uploaded file.

        PDFs are recognised by their signature; anything else must decode as
        a JPEG, PNG, WebP, GIF or AVIF image and is re-encoded to WebP (max
        1920 px wide) with 320/640/1280 px variants. Files are named after a
        random UUID; the original name is only kept in the database.

        Args:
            content: Uploaded bytes.
            original_name: File name sent by the browser (display only).
            data: ``alt_text`` and ``is_decorative`` values.
            uploader_id: Discord ID of the admin uploading the file.

        Returns:
            The created Media.

        Raises:
            ValidationError: If the file is empty, too large, of an unsupported
                type, corrupted, or an informative image lacks alt text.
        """
        if not content:
            raise ValidationError("File is empty.", field="file")
        if len(content) > self.max_bytes:
            raise ValidationError("File is too large.", field="file", code="TOO_LARGE")
        kind = MEDIA_KIND_DOCUMENT if content.startswith(PDF_SIGNATURE) else MEDIA_KIND_IMAGE
        alt_text, is_decorative = self._clean_description(data, kind)

        media_uuid = uuid.uuid4()
        now = now_utc()
        stem = f"{now:%Y}/{now:%m}/{media_uuid}"
        store = self._store_image if kind == MEDIA_KIND_IMAGE else self._store_document
        try:
            media = Media(
                uuid=media_uuid,
                original_name=Path(original_name or "fichier").name[:ORIGINAL_NAME_MAX_LENGTH],
                kind=kind,
                alt_text=alt_text,
                is_decorative=is_decorative,
                uploaded_by_id=uploader_id,
                **store(content, stem),
            )
            self.repo.add(media)
            db.session.commit()
        except Exception:
            db.session.rollback()
            self._remove_partial_files(stem)
            raise
        logger.info(
            f"Media {media.id} uploaded ({kind}, {media.size} bytes): "
            f"{sanitize_log_value(media.original_name)}"
        )
        return media

    # ------------------------------------------------------------------
    # Update / delete
    # ------------------------------------------------------------------

    def update_description(self, media_id: int, data: dict) -> Media:
        """Change a media's text alternative.

        Args:
            media_id: Media ID.
            data: ``alt_text`` and ``is_decorative`` values.

        Returns:
            The updated media.
        """
        media = self.get(media_id)
        media.alt_text, media.is_decorative = self._clean_description(data, media.kind)
        db.session.commit()
        logger.info(f"Media {media_id} description updated")
        return media

    def delete(self, media_id: int) -> None:
        """Delete a media and its files, unless something still uses it.

        Args:
            media_id: Media ID.

        Raises:
            ResourceInUseError: If a page, post, system or VTT references the media.
        """
        media = self.get(media_id)
        if self.repo.count_references(media_id):
            raise ResourceInUseError(
                "Media is in use.", resource_type="Media", resource_id=media_id
            )
        self.repo.delete(media)
        db.session.commit()
        self._remove_files(media)
        logger.info(f"Media {media_id} deleted")

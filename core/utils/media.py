"""Public URLs of media library files (Flask-free, shared by both apps)."""

from pathlib import PurePosixPath

from config.constants import MEDIA_IMAGE_WIDTHS, MEDIA_KIND_IMAGE
from config.settings import Settings


def variant_path(path: str, width: int) -> str:
    """Storage path of a resized variant of an image.

    Args:
        path: Storage path of the main file (``2026/11/<uuid>.webp``).
        width: Variant width in pixels.

    Returns:
        Variant storage path (``2026/11/<uuid>-<width>.webp``).
    """
    p = PurePosixPath(path)
    return str(p.with_name(f"{p.stem}-{width}{p.suffix}"))


def variant_widths(width: int | None) -> list[int]:
    """Widths of the resized variants generated for an image.

    Args:
        width: Width of the main (stored) image.

    Returns:
        Variant widths strictly smaller than the main image, ascending.
    """
    if not width:
        return []
    return [w for w in MEDIA_IMAGE_WIDTHS[:-1] if w < width]


def media_url(media, width: int | None = None, base_url: str | None = None) -> str:
    """Absolute public URL of a media file, or of one of its variants.

    Args:
        media: A ``Media`` instance.
        width: Wanted width; the smallest generated variant at least this wide
            is used, the main file otherwise.
        base_url: Media origin (defaults to ``MEDIA_BASE_URL``).

    Returns:
        Absolute URL.
    """
    base = (base_url or Settings.MEDIA_BASE_URL).rstrip("/")
    path = media.path
    if width and media.kind == MEDIA_KIND_IMAGE:
        candidates = [w for w in variant_widths(media.width) if w >= width]
        if candidates:
            path = variant_path(media.path, candidates[0])
    return f"{base}/{path}"


def media_srcset(media, base_url: str | None = None) -> str:
    """``srcset`` attribute listing an image's variants and main file.

    Args:
        media: A ``Media`` image.
        base_url: Media origin (defaults to ``MEDIA_BASE_URL``).

    Returns:
        Comma-separated ``<url> <width>w`` candidates.
    """
    base = (base_url or Settings.MEDIA_BASE_URL).rstrip("/")
    candidates = [
        f"{base}/{variant_path(media.path, w)} {w}w" for w in variant_widths(media.width)
    ]
    candidates.append(f"{base}/{media.path} {media.width}w")
    return ", ".join(candidates)

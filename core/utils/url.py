"""Check the addresses people type, and build the site's."""

import re
from urllib.parse import urlsplit


def post_path(slug: str) -> str:
    """Public path of a news article.

    Args:
        slug: Post slug.

    Returns:
        Site-relative path (``/actualites/<slug>/``).
    """
    return f"/actualites/{slug}/"


def is_https(url: str) -> bool:
    """Whether a text is an https address, and nothing else.

    Args:
        url: The text.

    Returns:
        True for an address safe to open as a link.
    """
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme == "https" and bool(parts.netloc) and not re.search(r"[\s<>]", url)

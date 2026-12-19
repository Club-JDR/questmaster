"""Download of a picture an admin chose by its address, to upload it to Discord."""

import logging
import time
from dataclasses import dataclass

import requests

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 5
#: The whole download: a server may send it drop by drop.
MAX_SECONDS = 20
#: What a bot may attach to a message.
MAX_BYTES = 10 * 1024 * 1024
_CHUNK_BYTES = 64 * 1024
_EXTENSIONS = {
    "image/gif": "gif",
    "image/webp": "webp",
    "image/png": "png",
    "image/jpeg": "jpg",
}


@dataclass(frozen=True)
class Picture:
    """A picture's file.

    Attributes:
        name: File name, its extension matching the content type.
        content: The bytes.
        content_type: ``image/gif``…
    """

    name: str
    content: bytes
    content_type: str


def download_picture(url: str) -> Picture | None:
    """Download a picture; redirections are not followed.

    Args:
        url: Its address.

    Returns:
        The picture, or None if it can't be had (unreachable, not a picture, too large).
    """
    deadline = time.monotonic() + MAX_SECONDS
    try:
        with requests.get(
            url, timeout=TIMEOUT_SECONDS, stream=True, allow_redirects=False
        ) as response:
            kind = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
            if response.status_code != 200 or kind not in _EXTENSIONS:
                logger.warning(f"No picture at {url}: {response.status_code} {kind!r}")
                return None
            content = b""
            for chunk in response.iter_content(_CHUNK_BYTES):
                content += chunk
                if len(content) > MAX_BYTES or time.monotonic() > deadline:
                    logger.warning(f"Picture too large or too slow: {url}")
                    return None
    except requests.RequestException as exc:
        logger.warning(f"Picture {url} not downloaded: {exc}")
        return None
    return Picture(f"reponse.{_EXTENSIONS[kind]}", content, kind)

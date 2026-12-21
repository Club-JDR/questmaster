"""Download of a picture an admin chose by its address, to upload it to Discord."""

import ipaddress
import logging
import socket
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

import requests

from config.constants import E2E_DISCORD_URL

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


def _public_host(url: str) -> bool:
    """Whether an address leads to the internet only: https, its host resolving to public IPs.

    Keeps an admin's address from reaching the server's own network (loopback, private,
    link-local such as a cloud's metadata service). The E2E stack's fake Discord, set only
    when ``QM_E2E=1``, is let through.

    Args:
        url: The address.

    Returns:
        True if every address its host resolves to is public.
    """
    if E2E_DISCORD_URL and url.startswith(f"{E2E_DISCORD_URL}/"):
        return True
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        return False
    try:
        found = socket.getaddrinfo(parts.hostname, parts.port or 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror, UnicodeError:
        return False
    return bool(found) and all(
        ipaddress.ip_address(info[4][0].split("%")[0]).is_global for info in found
    )


def download_picture(url: str) -> Picture | None:
    """Download a picture; redirections are not followed, nor addresses off the internet.

    Args:
        url: Its address.

    Returns:
        The picture, or None if it can't be had (unreachable, not a picture, too large).
    """
    if not _public_host(url):
        logger.warning(f"Picture {url} refused: not a public https address")
        return None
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

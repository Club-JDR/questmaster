"""Download of a picture an admin chose by its address, to upload it to Discord."""

import ipaddress
import logging
import socket
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import requests
from requests.adapters import HTTPAdapter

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


def _public_ip(url: str) -> str | None:
    """The address to connect to for an https URL whose host resolves to public IPs only.

    Keeps an admin's address from reaching the server's own network (loopback, private,
    link-local such as a cloud's metadata service).

    Args:
        url: The address.

    Returns:
        One of the IPs its host resolves to, all of them public; None if refused.
    """
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        return None
    try:
        found = socket.getaddrinfo(parts.hostname, parts.port or 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror, UnicodeError:
        return None
    ips = [ipaddress.ip_address(info[4][0].split("%")[0]) for info in found]
    if not ips or not all(ip.is_global for ip in ips):
        return None
    return str(ips[0])


class _PinnedAdapter(HTTPAdapter):
    """Connects to the URL's IP while TLS (SNI and certificate) checks the host's name."""

    def __init__(self, hostname: str) -> None:
        """Keep the host's name for the TLS handshake.

        Args:
            hostname: The name the certificate must be for.
        """
        self._hostname = hostname
        super().__init__()

    def init_poolmanager(self, *args: Any, **kwargs: Any) -> None:
        """Hand the host's name to every connection as its SNI and certificate name.

        Args:
            *args: ``HTTPAdapter.init_poolmanager``'s.
            **kwargs: Its pool keywords.
        """
        kwargs["server_hostname"] = self._hostname
        kwargs["assert_hostname"] = self._hostname
        super().init_poolmanager(*args, **kwargs)


def _get(url: str) -> requests.Response | None:
    """Start the download, connecting to the IP that was checked, never resolving again.

    Resolving twice would let the name change in between (DNS rebinding) and reach a
    private address. The E2E stack's fake Discord, set only when ``QM_E2E=1``, is
    fetched as it is.

    Args:
        url: The picture's address.

    Returns:
        The streamed answer, or None when the address is refused.
    """
    options = {"timeout": TIMEOUT_SECONDS, "stream": True, "allow_redirects": False}
    if E2E_DISCORD_URL and url.startswith(f"{E2E_DISCORD_URL}/"):
        return requests.get(url, **options)
    ip = _public_ip(url)
    if ip is None:
        return None
    parts = urlsplit(url)
    host = f"[{ip}]" if ":" in ip else ip
    port = f":{parts.port}" if parts.port else ""
    session = requests.Session()
    session.mount("https://", _PinnedAdapter(parts.hostname))
    pinned = urlunsplit(parts._replace(netloc=f"{host}{port}"))
    return session.get(pinned, headers={"Host": f"{parts.hostname}{port}"}, **options)


def download_picture(url: str) -> Picture | None:
    """Download a picture; redirections are not followed, nor addresses off the internet.

    Args:
        url: Its address.

    Returns:
        The picture, or None if it can't be had (unreachable, not a picture, too large).
    """
    deadline = time.monotonic() + MAX_SECONDS
    try:
        response = _get(url)
        if response is None:
            logger.warning(f"Picture {url} refused: not a public https address")
            return None
        with response:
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

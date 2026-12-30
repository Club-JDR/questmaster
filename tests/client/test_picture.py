"""Download of an admin's picture: what is kept, what is refused."""

from unittest.mock import MagicMock, patch

import pytest
import requests

from core.client import picture
from core.client.picture import Picture, download_picture

URL = "https://exemple.org/dragon.gif"


def _resolving(*ips):
    return [(2, 1, 6, "", (ip, 443)) for ip in ips]


@pytest.fixture(autouse=True)
def public_dns(monkeypatch):
    monkeypatch.setattr(picture.socket, "getaddrinfo", lambda *a, **k: _resolving("93.184.215.14"))


def _response(status=200, kind="image/gif", chunks=(b"GIF", b"89a")):
    response = MagicMock(status_code=status, headers={"Content-Type": kind})
    response.__enter__.return_value = response
    response.iter_content.return_value = chunks
    return response


def _download(status=200, kind="image/gif", chunks=(b"GIF", b"89a"), error=None, url=URL):
    with patch.object(picture.requests, "Session") as session_cls:
        get = session_cls.return_value.get
        get.return_value = _response(status, kind, chunks)
        get.side_effect = error
        found = download_picture(url)
    assert get.call_args.kwargs["allow_redirects"] is False
    return found, session_cls.return_value


def test_a_picture_is_named_after_its_type():
    assert _download()[0] == Picture("reponse.gif", b"GIF89a", "image/gif")
    assert _download(kind="image/JPEG; charset=x")[0].name == "reponse.jpg"


@pytest.mark.parametrize(
    "answer",
    [
        {"status": 404},
        {"status": 302},
        {"kind": "text/html"},
        {"kind": "image/svg+xml"},
        {"error": requests.ConnectionError("down")},
    ],
)
def test_anything_else_is_not_a_picture(answer):
    assert _download(**answer)[0] is None


def test_too_large_or_too_slow_is_given_up(monkeypatch):
    monkeypatch.setattr(picture, "MAX_BYTES", 5)
    assert _download()[0] is None
    monkeypatch.setattr(picture, "MAX_BYTES", 100)
    monkeypatch.setattr(picture, "MAX_SECONDS", -1)
    assert _download()[0] is None


@pytest.mark.parametrize(
    ("url", "ip", "pinned", "host"),
    [
        (URL, "93.184.215.14", "https://93.184.215.14/dragon.gif", "exemple.org"),
        (
            "https://exemple.org:8443/dragon.gif?v=2",
            "2606:2800:21f:cb07::1",
            "https://[2606:2800:21f:cb07::1]:8443/dragon.gif?v=2",
            "exemple.org:8443",
        ),
    ],
)
def test_the_checked_ip_is_the_one_connected_to(monkeypatch, url, ip, pinned, host):
    """Resolving the name again could reach a private address (DNS rebinding)."""
    monkeypatch.setattr(picture.socket, "getaddrinfo", lambda *a, **k: _resolving(ip))

    _, session = _download(url=url)

    assert session.get.call_args.args == (pinned,)
    assert session.get.call_args.kwargs["headers"] == {"Host": host}
    scheme, adapter = session.mount.call_args.args
    assert scheme == "https://"
    assert adapter._hostname == "exemple.org"


def test_tls_checks_the_host_name_not_the_ip():
    adapter = picture._PinnedAdapter("exemple.org")

    pool_kw = adapter.poolmanager.connection_pool_kw
    assert pool_kw["server_hostname"] == "exemple.org"
    assert pool_kw["assert_hostname"] == "exemple.org"


@pytest.mark.parametrize(
    "ips",
    [
        ("127.0.0.1",),
        ("10.0.0.5",),
        ("169.254.169.254",),
        ("::1",),
        ("fe80::1%eth0",),
        ("93.184.215.14", "192.168.1.1"),
    ],
)
def test_an_address_off_the_internet_is_refused(monkeypatch, ips):
    monkeypatch.setattr(picture.socket, "getaddrinfo", lambda *a, **k: _resolving(*ips))
    with patch.object(picture.requests, "Session") as session_cls:
        assert download_picture(URL) is None
    session_cls.assert_not_called()


@pytest.mark.parametrize("url", ["http://exemple.org/dragon.gif", "https:///dragon.gif"])
def test_only_https_with_a_host_is_fetched(url):
    with patch.object(picture.requests, "Session") as session_cls:
        assert download_picture(url) is None
    session_cls.assert_not_called()


def test_an_unknown_host_is_refused(monkeypatch):
    def unknown(*args, **kwargs):
        raise picture.socket.gaierror("unknown")

    monkeypatch.setattr(picture.socket, "getaddrinfo", unknown)
    assert download_picture(URL) is None


def test_the_e2e_fake_discord_is_let_through(monkeypatch):
    monkeypatch.setattr(picture, "E2E_DISCORD_URL", "http://discord:8200")
    with (
        patch.object(picture.requests, "get", return_value=_response()) as get,
        patch.object(picture.requests, "Session") as session_cls,
    ):
        assert download_picture("http://discord:8200/cdn/picture.png") is not None
        assert download_picture("http://discord:8200.evil.org/cdn/picture.png") is None
        assert download_picture("http://10.0.0.5/cdn/picture.png") is None
    get.assert_called_once()
    session_cls.assert_not_called()

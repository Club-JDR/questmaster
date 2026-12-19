"""Download of an admin's picture: what is kept, what is refused."""

from unittest.mock import MagicMock, patch

import pytest
import requests

from core.client import picture
from core.client.picture import Picture, download_picture

URL = "https://exemple.org/dragon.gif"


def _download(status=200, kind="image/gif", chunks=(b"GIF", b"89a"), error=None):
    response = MagicMock(status_code=status, headers={"Content-Type": kind})
    response.__enter__.return_value = response
    response.iter_content.return_value = chunks
    with patch.object(picture.requests, "get", return_value=response, side_effect=error) as get:
        found = download_picture(URL)
    assert get.call_args.kwargs["allow_redirects"] is False
    return found


def test_a_picture_is_named_after_its_type():
    assert _download() == Picture("reponse.gif", b"GIF89a", "image/gif")
    assert _download(kind="image/JPEG; charset=x").name == "reponse.jpg"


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
    assert _download(**answer) is None


def test_too_large_or_too_slow_is_given_up(monkeypatch):
    monkeypatch.setattr(picture, "MAX_BYTES", 5)
    assert _download() is None
    monkeypatch.setattr(picture, "MAX_BYTES", 100)
    monkeypatch.setattr(picture, "MAX_SECONDS", -1)
    assert _download() is None

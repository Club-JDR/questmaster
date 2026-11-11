"""Unit tests for core.web.brand (design tokens loader)."""

import json
from pathlib import Path

import pytest
from flask import Flask

from core.web.brand import TOKENS_PATH, load_design_tokens


@pytest.fixture
def static_app(tmp_path):
    """Minimal Flask app whose static folder is a temporary directory."""
    return Flask(__name__, static_folder=str(tmp_path))


def _write_tokens(app, content: str) -> None:
    target = Path(app.static_folder) / TOKENS_PATH
    target.parent.mkdir(parents=True)
    target.write_text(content, encoding="utf-8")


def test_loads_built_tokens(static_app):
    _write_tokens(static_app, json.dumps({"brand": [{"id": "nuit"}]}))
    with static_app.app_context():
        assert load_design_tokens() == {"brand": [{"id": "nuit"}]}


def test_returns_none_when_assets_not_built(static_app):
    with static_app.app_context():
        assert load_design_tokens() is None


def test_returns_none_on_corrupt_file(static_app):
    _write_tokens(static_app, "{not json")
    with static_app.app_context():
        assert load_design_tokens() is None

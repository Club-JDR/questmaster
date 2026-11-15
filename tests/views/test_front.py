"""Tests for the pages served by the Vue front (``qm.views.front``)."""

import json
import re
from pathlib import Path

import pytest

from qm.views import front

ROOT = Path(__file__).resolve().parents[2]
SHELL = (
    "<!doctype html><html><head><!--qm-front-config--></head>"
    '<body><div id="app"></div><script type="module" src="/static/front/x.js"></script></body>'
    "</html>"
)


@pytest.fixture
def built_front(tmp_path, monkeypatch):
    """A fake front build (the real one is produced by ``npm run build``)."""
    index = tmp_path / "index.html"
    index.write_text(SHELL, encoding="utf-8")
    monkeypatch.setattr(front, "FRONT_INDEX", index)
    return index


def _config(body: str) -> dict:
    match = re.search(r'<script id="qm-front-config" type="application/json">(.*?)</script>', body)
    assert match, "runtime config not injected"
    return json.loads(match.group(1))


def _example(rule: str) -> str:
    """A concrete URL for a Flask rule (``<int:id>`` → ``1``)."""
    return re.sub(r"<int:\w+>", "1", rule)


class TestServeFront:
    @pytest.mark.parametrize("rule", front.FRONT_PATHS)
    def test_migrated_path_serves_the_shell(self, client, built_front, rule):
        response = client.get(_example(rule))

        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-cache"
        body = response.get_data(as_text=True)
        assert '<div id="app"></div>' in body
        assert set(_config(body)) == {"version", "siteUrl", "flashes"}

    def test_anonymous_and_no_session_needed(self, client, built_front):
        """The shell carries no user data: the front reads it from the API."""
        body = client.get(front.FRONT_PATHS[0]).get_data(as_text=True)
        assert "user_id" not in body

    def test_flashed_messages_reach_the_page_once(self, client, built_front):
        """A Jinja route's flash before redirecting to a front page is shown there, once."""
        with client.session_transaction() as session:
            session["_flashes"] = [("success", "Annonce supprimée.")]

        body = client.get("/annonces/").get_data(as_text=True)
        assert _config(body)["flashes"] == [
            {"category": "success", "message": "Annonce supprimée."}
        ]
        assert _config(client.get("/annonces/").get_data(as_text=True))["flashes"] == []

    def test_config_cannot_close_the_script_element(self, test_app, built_front):
        with test_app.test_request_context():
            test_app.config["SITE_BASE_URL"], saved = (
                "https://x/</script><script>alert(1)",
                test_app.config["SITE_BASE_URL"],
            )
            try:
                html = front.render_front_index(SHELL)
            finally:
                test_app.config["SITE_BASE_URL"] = saved
        assert "</script><script>alert(1)" not in html
        assert _config(html)["siteUrl"] == "https://x/</script><script>alert(1)"

    def test_missing_build_is_a_503(self, client, tmp_path, monkeypatch):
        monkeypatch.setattr(front, "FRONT_INDEX", tmp_path / "missing.html")
        response = client.get(front.FRONT_PATHS[0])
        assert response.status_code == 503


def test_front_paths_match_the_front_router():
    """Flask serves the shell for exactly the paths the Vue router handles."""
    routes = (ROOT / "front" / "qm" / "routes.ts").read_text(encoding="utf-8")
    # Vue's digits-only `:id(...)` is Flask's `<int:id>`, a plain `:slug` its `<slug>`.
    router_paths = {
        re.sub(r":(\w+)(?=/)", r"<\1>", re.sub(r":(\w+)\([^)]*\)", r"<int:\1>", path))
        for path in re.findall(r'path:\s*"([^"]+)"', routes)
    }
    assert router_paths == set(front.FRONT_PATHS)


def test_non_numeric_id_is_not_a_front_page(client, built_front):
    """``<int:id>`` rules match digits only, like the router: other paths stay 404."""
    assert client.get("/systemes/abc/").status_code == 404

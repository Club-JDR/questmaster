"""Tests for the base Flask app shared by QuestMaster and the public site."""

from unittest.mock import MagicMock

import pytest
from flask import request
from werkzeug.middleware.proxy_fix import ProxyFix

from core.models import user as user_module
from core.models.user import ProfileLookup
from core.web.app import create_base_app, set_request_profile_lookup


def test_base_app_shared_configuration():
    app = create_base_app(__name__)

    assert app.url_map.strict_slashes is False
    assert app.jinja_env.autoescape is True
    assert app.config["SITE_BASE_URL"]
    assert isinstance(app.wsgi_app, ProxyFix)
    # Shared club macros are on the template search path.
    assert app.jinja_env.get_template("club/_header.j2")
    # Database, cache and CSRF protection come with every app.
    assert {"sqlalchemy", "cache", "csrf"} <= set(app.extensions)


def test_base_app_tags_responses_with_a_trace_id():
    app = create_base_app(__name__)

    @app.route("/ping")
    def ping():
        return "pong"

    response = app.test_client().get("/ping")
    other = app.test_client().get("/ping")

    assert response.headers["X-Trace-ID"]
    assert response.headers["X-Trace-ID"] != other.headers["X-Trace-ID"]


@pytest.mark.parametrize(("path", "status"), [("/upload", 200), ("/other", 413)])
def test_only_upload_endpoints_accept_large_bodies(path, status):
    app = create_base_app(__name__, upload_endpoints=frozenset({"upload"}))
    app.config.update(MAX_CONTENT_LENGTH=1_000, MEDIA_MAX_UPLOAD_BYTES=100_000)
    app.config["WTF_CSRF_ENABLED"] = False

    @app.route("/upload", methods=["POST"])
    def upload():
        return str(len(request.form["blob"]))

    @app.route("/other", methods=["POST"])
    def other():
        return str(len(request.form["blob"]))

    response = app.test_client().post(path, data={"blob": "x" * 5_000})

    assert response.status_code == status


@pytest.mark.parametrize(
    ("path", "lookups"), [("/admin/x", ProfileLookup.OFF), ("/public", ProfileLookup.LIVE)]
)
def test_request_profile_lookup_applies_to_matching_requests(path, lookups):
    app = create_base_app(__name__)
    set_request_profile_lookup(
        app,
        lambda req: ProfileLookup.OFF if req.path.startswith("/admin") else ProfileLookup.LIVE,
    )
    seen = []

    @app.route("/<path:anything>")
    def page(anything):
        seen.append(user_module._profile_lookup.get())
        return "ok"

    app.test_client().get(path)

    assert seen == [lookups]
    assert user_module._profile_lookup.get() is ProfileLookup.LIVE


def test_cached_requests_queue_the_users_missing_from_redis_once():
    app = create_base_app(__name__)
    queue = MagicMock()
    app.extensions["profile_refresh_queue"] = queue
    set_request_profile_lookup(app, lambda _req: ProfileLookup.CACHED)

    @app.route("/page")
    def page():
        missing = user_module._missing_profiles.get()
        missing.update({"1", "2"})
        return "ok"

    app.test_client().get("/page")

    queue.push.assert_called_once_with({"1", "2"})
    assert user_module._missing_profiles.get() is None


def test_cached_requests_with_nothing_missing_skip_the_queue():
    app = create_base_app(__name__)
    queue = MagicMock()
    app.extensions["profile_refresh_queue"] = queue
    set_request_profile_lookup(app, lambda _req: ProfileLookup.CACHED)

    @app.route("/page")
    def page():
        return "ok"

    app.test_client().get("/page")

    queue.push.assert_not_called()

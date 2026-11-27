"""Base Flask application of the club apps.

Each app factory starts from :func:`create_base_app`, then adds its own
extensions and blueprints.
"""

import os
import uuid
from collections.abc import Callable

from flask import Flask, Request, g, request
from werkzeug.middleware.proxy_fix import ProxyFix

from config.settings import check_required_env_vars
from core.extensions import cache, db
from core.logging_config import configure_logging
from core.models.user import (
    ProfileLookup,
    collect_missing_profiles,
    restore_profile_lookups,
    set_profile_lookup,
    take_missing_profiles,
)
from core.services.live_updates import register_live_updates

# Extra room above MEDIA_MAX_UPLOAD_BYTES on upload routes for the multipart
# framing and the other form fields.
UPLOAD_FORM_OVERHEAD_BYTES = 64 * 1024


def create_base_app(import_name: str, upload_endpoints: frozenset[str] = frozenset()) -> Flask:
    """Create a Flask app with the configuration every club app shares.

    Fails fast on missing environment variables, loads ``Settings``,
    configures logging, tags every request with an ``X-Trace-ID``, sets up the
    database, the cache and the live updates, and trusts the TLS-terminating reverse proxy's
    headers. No static files nor templates: the fronts serve their own.

    Args:
        import_name: The app package's ``__name__``.
        upload_endpoints: Endpoints receiving media files, the only ones
            allowed bodies above ``MAX_CONTENT_LENGTH`` (up to
            ``MEDIA_MAX_UPLOAD_BYTES``).

    Returns:
        The configured Flask application, without app-specific extensions or
        blueprints.
    """
    # Fail fast on missing config instead of a confusing failure deep inside
    # Flask/SQLAlchemy later.
    check_required_env_vars()

    app = Flask(import_name, static_folder=None, template_folder=None)
    app.url_map.strict_slashes = False

    app.config.from_object("config.settings.Settings")
    app.secret_key = os.environ.get("FLASK_AUTH_SECRET")

    configure_logging(app)

    @app.before_request
    def assign_trace_id():
        """Assign a unique trace ID to each request."""
        g.trace_id = str(uuid.uuid4())

    @app.after_request
    def add_trace_id_to_response(response):
        """Add the trace ID to the response headers."""
        response.headers["X-Trace-ID"] = g.trace_id
        return response

    @app.before_request
    def raise_upload_limit():
        """Accept large bodies on the upload endpoints only.

        The global ``MAX_CONTENT_LENGTH`` keeps capping every other route.
        """
        if request.endpoint in upload_endpoints:
            request.max_content_length = (
                app.config["MEDIA_MAX_UPLOAD_BYTES"] + UPLOAD_FORM_OVERHEAD_BYTES
            )

    db.init_app(app)
    cache.init_app(app)
    # Committed game changes reach the open pages (asgi_events.py).
    register_live_updates(db.session)

    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=app.config["PROXY_HOPS"], x_proto=1, x_host=1)
    return app


def set_request_profile_lookup(app: Flask, mode_for: Callable[[Request], ProfileLookup]) -> None:
    """Choose, per request, how loaded users resolve their Discord profile.

    A web request should never wait on Discord: ``ProfileLookup.CACHED`` reads
    Redis only, ``ProfileLookup.OFF`` keeps the stored profiles (see
    ``set_profile_lookup``). The default ``LIVE`` mode is back once the
    request ends. When the app has a ``profile_refresh_queue`` extension, the
    users a CACHED request found missing from Redis are queued for an early
    refresh, in one write at the end of the request.

    Args:
        app: The application to configure.
        mode_for: Returns the lookup mode of a request.
    """

    @app.before_request
    def limit_lookups():
        """Apply the request's profile lookup mode."""
        mode = mode_for(request)
        if mode is not ProfileLookup.LIVE:
            g.profile_lookups_token = set_profile_lookup(mode)
        if mode is ProfileLookup.CACHED:
            g.missing_profiles_token = collect_missing_profiles()

    @app.teardown_request
    def restore_lookups(_exc):
        """Queue the missing profiles, then restore the default lookup mode."""
        missing_token = g.pop("missing_profiles_token", None)
        if missing_token is not None:
            missing = take_missing_profiles(missing_token)
            queue = app.extensions.get("profile_refresh_queue")
            if missing and queue is not None:
                queue.push(missing)
        token = g.pop("profile_lookups_token", None)
        if token is not None:
            restore_profile_lookups(token)

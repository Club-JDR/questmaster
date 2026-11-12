"""Club JDR public site (club-jdr.fr) application factory.

A second Flask app next to QuestMaster (``qm``), sharing the ``core`` domain
package, the database and Redis. It is read-only on QuestMaster data, has no
admin, API, slash commands or scheduler, and never runs migrations: QuestMaster
owns the schema. Its Discord REST client only reads role member counts.
"""

import os
import uuid
from datetime import datetime

from flask import Flask, g
from werkzeug.middleware.proxy_fix import ProxyFix

from config.settings import check_required_env_vars
from core.bot import set_bot
from core.client.discord import Discord
from core.extensions import cache, csrf, db
from core.logging_config import configure_logging
from core.utils.media import media_srcset, media_url
from core.web.assets import asset, asset_css
from core.web.markdown import (
    render_content_markdown,
    render_content_with_toc,
    render_markdown,
)
from core.web.templates import register_shared_templates
from vitrine.filters import date_fr, jour_court, mois_court, numero_jour
from vitrine.views import site_bp


def create_app() -> Flask:
    """Create and configure the public site application.

    Returns:
        Configured Flask application instance.
    """
    check_required_env_vars()

    app = Flask(__name__)
    app.url_map.strict_slashes = False
    # Flask only autoescapes .html/.xml/.svg by default, never .j2 templates.
    app.jinja_options = {"autoescape": True}
    # Shared club macros (header…) from core/web/templates.
    register_shared_templates(app)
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

    @app.context_processor
    def inject_site_links():
        """Expose cross-site links and the current year to every template."""
        return {
            "questmaster_url": app.config["QUESTMASTER_BASE_URL"],
            "site_url": app.config["SITE_BASE_URL"],
            "annee": datetime.now().year,
        }

    db.init_app(app)
    cache.init_app(app)
    csrf.init_app(app)

    # Read-only use: player/GM counts on the home page (degrades if unset).
    if app.config["DISCORD_BOT_TOKEN"] and app.config["DISCORD_GUILD_ID"]:
        set_bot(Discord(app.config["DISCORD_GUILD_ID"], app.config["DISCORD_BOT_TOKEN"]))

    app.register_blueprint(site_bp)

    app.add_template_filter(render_markdown, name="markdown")
    app.add_template_filter(render_content_markdown, name="content_markdown")
    app.add_template_filter(render_content_with_toc, name="content_toc")
    app.add_template_filter(date_fr, name="date_fr")
    app.add_template_filter(jour_court, name="jour_court")
    app.add_template_filter(mois_court, name="mois_court")
    app.add_template_filter(numero_jour, name="numero_jour")
    app.jinja_env.globals.update(
        asset=asset, asset_css=asset_css, media_url=media_url, media_srcset=media_srcset
    )

    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
    return app

"""Club JDR public site (club-jdr.fr) application factory.

A second Flask app next to QuestMaster (``qm``), sharing the ``core`` domain
package, the database and Redis. It is read-only on QuestMaster data, has no
admin, API, slash commands or scheduler, and never runs migrations: QuestMaster
owns the schema. Its Discord REST client only reads role member counts and the
server widget's invite, never member profiles.
"""

from datetime import datetime

from flask import Flask

from core.bot import set_bot
from core.client.discord import Discord
from core.models.user import ProfileLookup
from core.utils.media import media_srcset, media_url
from core.web.app import create_base_app, set_request_profile_lookup
from core.web.assets import asset, asset_css
from core.web.markdown import (
    render_content_markdown,
    render_content_with_toc,
    render_markdown,
)
from vitrine.filters import date_fr, jour_court, mois_court, numero_jour
from vitrine.views import site_bp


def create_app() -> Flask:
    """Create and configure the public site application.

    Returns:
        Configured Flask application instance.
    """
    app = create_base_app(__name__)
    # The site shows stored names (e.g. game masters): its Discord client only
    # reads role counts and the widget invite, never member profiles.
    set_request_profile_lookup(app, lambda _request: ProfileLookup.OFF)

    @app.context_processor
    def inject_site_links():
        """Expose cross-site links and the current year to every template."""
        return {
            "questmaster_url": app.config["QUESTMASTER_BASE_URL"],
            "site_url": app.config["SITE_BASE_URL"],
            "annee": datetime.now().year,
        }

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
    return app

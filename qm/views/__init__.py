from datetime import datetime

from core.utils.media import media_srcset, media_url
from core.web.assets import asset, asset_css
from core.web.markdown import render_markdown
from qm.api import create_api_blueprint

from .admin import admin_bp
from .auth import auth_bp, has_permission
from .demo import demo_bp
from .discord_interactions import discord_bp
from .errors import error_bp
from .filters import duration_hours, format_datetime, hex_color, text_color
from .front import front_bp
from .games import game_bp
from .misc import misc_bp
from .profile import profile_bp
from .stats import stats_bp
from .systems import systems_bp
from .view_as import view_as_bp


def register_blueprints(app):
    app.register_blueprint(game_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(misc_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(error_bp)
    app.register_blueprint(stats_bp)
    app.register_blueprint(systems_bp)
    app.register_blueprint(demo_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(view_as_bp)
    app.register_blueprint(discord_bp)
    app.register_blueprint(front_bp)
    app.register_blueprint(create_api_blueprint())


def register_filters(app):
    app.add_template_filter(format_datetime, name="format_datetime")
    app.add_template_filter(duration_hours, name="duration_hours")
    app.add_template_filter(render_markdown, name="markdown")
    app.jinja_env.globals.update(
        has_permission=has_permission,
        hex_color=hex_color,
        text_color=text_color,
        asset=asset,
        asset_css=asset_css,
        media_url=media_url,
        media_srcset=media_srcset,
        now=lambda: datetime.now().isoformat(),
    )

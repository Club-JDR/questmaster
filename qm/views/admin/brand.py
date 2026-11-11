"""Admin route for the Club JDR design system reference ("Charte graphique").

Renders the resolved design tokens (``assets/brand/tokens.json``, built by
``assets/brand/build-tokens.mjs``) with live samples of the theme components.
Open to site editors: they are the ones producing club-branded content.
"""

# Third-party imports
from flask import render_template

# Local imports
from core.web.brand import load_design_tokens
from qm.views.admin import admin_bp
from qm.views.auth import require_permission


@admin_bp.route("/charte/", methods=["GET"])
@require_permission("site.edit")
def design_system():
    """Render the design system reference page."""
    return render_template("admin/brand/charte.html", tokens=load_design_tokens())

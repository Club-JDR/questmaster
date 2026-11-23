"""Pages served by the Vue front (``front/qm/``), migrated from Jinja one at a time.

Same origin, no CORS (see ``improvements/CONSOLIDATED_PLAN.md``, "Direction"):
Flask returns the front's built ``index.html`` for an explicit list of migrated
paths, and the front reads everything else from ``/api/v1/``. The rest of the
site, and ``/api/v1/``, are unchanged. At the cut-over a static container
behind the proxy takes over and this module goes.

The shell carries the few values Jinja pages get from context processors
(version, public site URL, the messages flashed by a Jinja route that redirected
here) in a JSON ``<script>``: no user data, which the front only ever reads from
the API with its JWT.
"""

import json
import logging
import re
from pathlib import Path

from flask import Blueprint, current_app, get_flashed_messages, make_response

from core.utils import get_app_version

logger = logging.getLogger(__name__)

front_bp = Blueprint("front", __name__)

# Paths whose page is now the Vue front's (the Jinja route is gone), as Flask
# rules. Mirrors the routes of front/qm/routes.ts (tests/views/test_front.py
# keeps both lists equal); an unknown id is the front's "not found" message.
FRONT_PATHS = (
    "/",
    "/annonces/",
    "/annonces/evenement/<int:id>/",
    "/annonce/",
    "/annonces/<slug>/",
    "/annonces/<slug>/editer/",
    "/annonces/<slug>/cloner/",
    "/annonces/<slug>/brancher/",
    "/mes_annonces/",
    "/mes_parties/",
    "/preferences/",
    "/badges/",
    "/badges/classement/",
    "/calendrier/",
    "/stats/",
    "/systemes/",
    "/systemes/<int:id>/",
    "/vtts/",
    "/aide/commandes-discord/",
    "/admin/",
    "/admin/systems/",
    "/admin/systems/new",
    "/admin/systems/<int:id>/edit",
    "/admin/vtts/",
    "/admin/vtts/new",
    "/admin/vtts/<int:id>/edit",
    "/admin/special-events/",
    "/admin/special-events/new",
    "/admin/special-events/<int:id>/edit",
    "/admin/special-events/<int:id>/games",
    "/admin/trophies/",
    "/admin/trophies/new",
    "/admin/trophies/<int:id>/edit",
    "/admin/users/<int:id>/trophies",
    "/admin/game-events/",
    "/admin/app-logs/",
    "/admin/discord/tasks/",
    "/admin/channels/",
    "/admin/channels/new",
    "/admin/channels/<int:id>/edit",
    "/admin/permissions/",
    "/admin/settings/",
    "/admin/users/",
    "/admin/users/<int:id>/edit",
    "/admin/users/<int:id>/games",
    "/admin/infractions/",
    "/admin/infractions/user/<int:id>",
    "/admin/infractions/<int:id>/edit",
    "/admin/discord/",
    "/admin/discord/compose",
    "/admin/discord/<int:id>/edit",
    "/admin/discord/channels/new",
    "/admin/games/",
    "/admin/games/<int:id>/edit",
    "/admin/site/pages/",
    "/admin/site/pages/new",
    "/admin/site/pages/<int:id>/edit",
    "/admin/site/posts/",
    "/admin/site/posts/new",
    "/admin/site/posts/<int:id>/edit",
    "/admin/site/redirects/",
    "/admin/media/",
    "/admin/media/<int:id>/edit",
    "/admin/charte/",
)

FRONT_INDEX = Path(__file__).resolve().parent.parent / "static" / "front" / "index.html"

# Placeholder in front/qm/index.html replaced by the runtime config.
CONFIG_PLACEHOLDER = "<!--qm-front-config-->"

_NOT_BUILT = (
    "<!doctype html><html lang='fr'><meta charset='utf-8'><title>QuestMaster</title>"
    "<p>Le front n'est pas construit : lancer <code>npm run build</code>.</p></html>"
)


def front_config() -> dict:
    """Runtime values the front shell needs and cannot get from the API.

    Returns:
        JSON-serialisable dict (``version``, ``siteUrl``, and ``flashes``: the
        messages a Jinja route flashed before redirecting to a front page, e.g.
        "Annonce supprimée" before ``/annonces/``; consumed, like a Jinja page
        would). Goes with the Jinja views at the cut-over.
    """
    return {
        "version": get_app_version(),
        "siteUrl": current_app.config["SITE_BASE_URL"],
        "flashes": [
            {"category": category, "message": message}
            for category, message in get_flashed_messages(with_categories=True)
        ],
    }


def render_front_index(index_html: str) -> str:
    """Inject the runtime config into the built ``index.html``.

    Args:
        index_html: Contents of the built ``index.html``.

    Returns:
        The page, with the placeholder replaced by a JSON ``<script>``.
    """
    # Escape "<" so a value can never close the <script> element.
    payload = json.dumps(front_config()).replace("<", "\\u003c")
    script = f'<script id="qm-front-config" type="application/json">{payload}</script>'
    return index_html.replace(CONFIG_PLACEHOLDER, script, 1)


def serve_front(**_path_params):
    """Serve the front's shell; the client-side router picks the page.

    Args:
        **_path_params: The rule's parameters (e.g. ``id``): the front reads
            them from the URL.

    Returns:
        The HTML shell (``no-cache``: it names the hashed bundles of the
        current build), or a 503 page when the front has not been built.
    """
    try:
        index_html = FRONT_INDEX.read_text(encoding="utf-8")
    except FileNotFoundError:
        logger.error("Front not built: %s is missing", FRONT_INDEX)
        return _NOT_BUILT, 503
    response = make_response(render_front_index(index_html))
    response.headers["Cache-Control"] = "no-cache"
    return response


for _path in FRONT_PATHS:
    front_bp.add_url_rule(_path, f"page{re.sub(r'\W', '_', _path)}", serve_front, methods=["GET"])

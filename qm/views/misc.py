"""Miscellaneous views for VTTs, badges, the Discord commands help and the user typeahead.

The badge leaderboard (``/badges/classement/``) moved to the Vue front
(``qm.views.front``).
"""

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from markupsafe import Markup

from core.exceptions import NotFoundError
from core.services.user import UserService
from core.services.vtt import VttService
from qm.views.auth import login_required, who

misc_bp = Blueprint("misc", __name__)

# Service instances
vtt_service = VttService()
user_service = UserService()


@misc_bp.route("/aide/commandes-discord/", methods=["GET"])
def discord_commands_help():
    """Render the help page for the Discord slash commands."""
    return render_template("discord_commands.j2")


@misc_bp.route("/utilisateurs/recherche/", methods=["GET"])
@login_required
def search_users():
    """JSON user suggestions for the server-rendered pages' typeahead widget.

    Sibling of ``GET /api/v1/users/search/`` over the same service method, on the
    session cookie: the API itself is JWT-only.

    Query parameters:
        q: Search term (matched case-insensitively on id, name or username).

    Returns:
        JSON array of minimal user objects (id, name, username, avatar).
    """
    users = user_service.search(request.args.get("q", ""), limit=10)
    return jsonify(
        [{"id": u.id, "name": u.name, "username": u.username, "avatar": u.avatar} for u in users]
    )


@misc_bp.route("/vtts/", methods=["GET"])
def list_vtts():
    """List all VTTs."""
    vtts = [v.to_dict() for v in vtt_service.get_all()]
    return render_template("list.j2", items=vtts, title="Virtual TableTops", icon="ph-desktop")


@misc_bp.route("/badges/", methods=["GET"])
@login_required
def list_user_badges():
    """List all badges for the current user or for a specific user by ID."""
    user_id = request.args.get("user_id")

    if not user_id:
        payload = who()
        user_id = payload["user_id"]

    try:
        user = user_service.get_by_id(user_id)
    except NotFoundError:
        # Markup: static, developer-authored HTML — flash messages are
        # autoescaped like everything else.
        flash(
            Markup(
                "Utilisateur introuvable. Veuillez entrer un ID valide.<br>"
                "Si vous ne savez pas comment le trouver, vous pouvez consulter "
                '<a href="https://support.discord.com/hc/fr/articles/'
                "206346498-O%C3%B9-trouver-l-ID-de-mon-compte-utilisateur-"
                'serveur-message" target="_blank" rel="noopener noreferrer">'
                "cet article.</a>"
            ),
            "danger",
        )
        return redirect(url_for("misc.list_user_badges"))

    return render_template(
        "trophies.j2",
        trophies=user.trophy_summary,
        user_id=user.id,
        user=user.to_dict(),
    )

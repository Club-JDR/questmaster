"""Custom admin blueprint (DaisyUI) replacing the legacy Flask-Admin panel.

The blueprint is mounted at ``/admin`` and exposes one sub-section per model,
each implemented as plain Flask routes that delegate to the existing service
layer. Access is gated to authenticated admins via a ``before_request`` guard.
"""

# Standard library imports

# Third-party imports
from flask import Blueprint, render_template, request, session

# Local imports
from config.constants import MSG_ADMIN_ACCESS_REQUIRED
from core.exceptions import UnauthorizedError

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

# Admin sub-sections, grouped by domain, used to render the navbar dropdown,
# the sidebar inside the admin layout and the dashboard.
# Each section's ``permission`` is the capability that unlocks it for a
# delegated (non-admin) user. ``None`` means admin-only (no capability grants it).
# ``active_on`` lists extra endpoints that highlight the section in the sidebar
# (pages reachable from the section but not listed in the menu).
ADMIN_GROUPS = [
    {
        "label": "Parties",
        "icon": "ph-dice-five",
        "sections": [
            {
                "endpoint": "admin.list_games",
                "label": "Annonces",
                "icon": "ph-scroll",
                "permission": None,
            },
            {
                "endpoint": "admin.list_special_events",
                "label": "Événements",
                "icon": "ph-sparkle",
                "permission": "special_event.manage",
            },
            {
                "endpoint": "admin.list_systems",
                "label": "Systèmes",
                "icon": "ph-cube",
                "permission": "system.manage",
            },
            {
                "endpoint": "admin.list_vtts",
                "label": "VTTs",
                "icon": "ph-desktop",
                "permission": "vtt.manage",
            },
        ],
    },
    {
        "label": "Communauté",
        "icon": "ph-users-three",
        "sections": [
            {
                "endpoint": "admin.list_users",
                "label": "Utilisateurs",
                "icon": "ph-users",
                "permission": "users.view",
            },
            {
                "endpoint": "admin.list_infractions",
                "label": "Modération",
                "icon": "ph-warning-octagon",
                "permission": "moderation.manage",
            },
            {
                "endpoint": "admin.list_trophies",
                "label": "Badges",
                "icon": "ph-trophy",
                "permission": "trophy.manage",
            },
        ],
    },
    {
        "label": "Discord",
        "icon": "ph-discord-logo",
        "sections": [
            {
                "endpoint": "admin.list_channels",
                "label": "Catégories (salons)",
                "icon": "ph-hash",
                "permission": "channel.manage",
            },
            {
                "endpoint": "admin.list_discord_messages",
                "label": "Messages Discord",
                "icon": "ph-paper-plane-tilt",
                "permission": "discord.send",
            },
            {
                "endpoint": "admin.list_discord_tasks",
                "label": "Tâches Discord",
                "icon": "ph-queue",
                "permission": "discord_task.manage",
            },
        ],
    },
    {
        "label": "Site",
        "icon": "ph-globe",
        "sections": [
            {
                "endpoint": "admin.list_pages",
                "label": "Pages",
                "icon": "ph-file-text",
                "permission": "site.edit",
                # Redirections are reached from the pages/posts lists.
                "active_on": ("admin.list_redirects",),
            },
            {
                "endpoint": "admin.list_posts",
                "label": "Actualités",
                "icon": "ph-newspaper",
                "permission": "site.edit",
            },
            {
                "endpoint": "admin.list_media",
                "label": "Médiathèque",
                "icon": "ph-images",
                "permission": "media.upload",
            },
            {
                "endpoint": "admin.design_system",
                "label": "Charte graphique",
                "icon": "ph-palette",
                "permission": "site.edit",
            },
        ],
    },
    {
        "label": "Système",
        "icon": "ph-gear-six",
        "sections": [
            {
                "endpoint": "admin.list_permissions",
                "label": "Permissions",
                "icon": "ph-shield-check",
                "permission": "permissions.manage",
            },
            {
                "endpoint": "admin.edit_settings",
                "label": "Paramètres",
                "icon": "ph-sliders",
                "permission": None,
            },
            {
                "endpoint": "admin.list_game_events",
                "label": "Audit des annonces",
                "icon": "ph-scroll",
                "permission": "game_event.view",
            },
            {
                "endpoint": "admin.list_app_logs",
                "label": "Journaux applicatifs",
                "icon": "ph-terminal-window",
                "permission": "app_log.view",
            },
        ],
    },
]


def visible_admin_groups(is_admin: bool, granted: list[str]) -> list[dict]:
    """Filter the admin groups down to the sections a user may reach.

    Args:
        is_admin: Whether the user is an admin (sees every section).
        granted: Capability keys granted to a delegated user.

    Returns:
        Groups holding at least one visible section, each with its
        ``sections`` list filtered; empty groups are dropped.
    """
    groups = []
    for group in ADMIN_GROUPS:
        sections = [
            section
            for section in group["sections"]
            if is_admin or (section["permission"] and section["permission"] in granted)
        ]
        if sections:
            groups.append({**group, "sections": sections})
    return groups


def get_list_params() -> tuple[int, str | None]:
    """Parse common ``page`` and ``q`` query-string params for list views.

    Returns:
        Tuple of (page, search) where page is a 1-based int and search is the
        trimmed query string, or None when absent/empty.
    """
    page = request.args.get("page", 1, type=int)
    search = (request.args.get("q") or "").strip() or None
    return page, search


def is_admin_authenticated() -> bool:
    """Check whether the current session may reach the admin panel.

    Admins always pass; a delegated user holding at least one granted
    capability may reach the panel (per-route ``require_permission`` then
    enforces the specific capability).

    Returns:
        True if the session is an admin or holds ≥1 permission.
    """
    if "user_id" not in session:
        return False
    return bool(session.get("is_admin") or session.get("permissions"))


@admin_bp.before_request
def require_admin():
    """Reject any request to the admin panel without admin access.

    Raises:
        UnauthorizedError: If the current session is neither an admin nor holds
            any granted capability.
    """
    if not is_admin_authenticated():
        raise UnauthorizedError(MSG_ADMIN_ACCESS_REQUIRED, action="admin")


@admin_bp.app_context_processor
def inject_admin_groups():
    """Expose the (permission-filtered) admin section groups to templates.

    Admins see every section; a delegated user sees only the sections their
    granted capabilities unlock, in groups that keep at least one section.

    Returns:
        Dict with the ``admin_groups`` template variable.
    """
    return {
        "admin_groups": visible_admin_groups(
            session.get("is_admin", False), session.get("permissions", [])
        )
    }


@admin_bp.route("/", methods=["GET"])
def index():
    """Render the admin dashboard."""
    return render_template("admin/index.html")


# Import route modules so their routes register on ``admin_bp``.
from qm.views.admin import (  # noqa: E402,F401
    app_logs,
    brand,
    channels,
    discord_messages,
    discord_tasks,
    game_events,
    games,
    infractions,
    media,
    permissions,
    settings,
    site,
    special_events,
    systems,
    trophies,
    users,
    vtts,
)

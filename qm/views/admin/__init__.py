"""Custom admin blueprint (DaisyUI) replacing the legacy Flask-Admin panel.

The blueprint is mounted at ``/admin`` and exposes one sub-section per model,
each implemented as plain Flask routes that delegate to the existing service
layer. Access is gated to authenticated admins via a ``before_request`` guard.
"""

# Standard library imports

# Third-party imports
from flask import Blueprint, has_request_context, request, session

# Local imports
from config.constants import MSG_ADMIN_ACCESS_REQUIRED
from core.exceptions import UnauthorizedError

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

# Admin sub-sections, grouped by domain, used to render the navbar dropdown and
# the sidebar inside the admin layout. Mirrored by the Vue front's admin shell
# (front/qm/admin/sections.json, kept equal by tests/views/test_admin_sections_parity.py).
# ``href`` is a path, not an endpoint: migrated sections are front pages.
# Each section's ``permission`` is the capability that unlocks it for a
# delegated (non-admin) user. ``None`` means admin-only (no capability grants it).
# A section is highlighted on its path and below it; ``active_on`` lists extra
# path prefixes that highlight it (pages reachable from the section but not
# listed in the menu).
ADMIN_GROUPS = [
    {
        "label": "Parties",
        "icon": "ph-dice-five",
        "sections": [
            {
                "href": "/admin/games/",
                "label": "Annonces",
                "icon": "ph-scroll",
                "permission": None,
            },
            {
                "href": "/admin/special-events/",
                "label": "Événements",
                "icon": "ph-sparkle",
                "permission": "special_event.manage",
            },
            {
                "href": "/admin/systems/",
                "label": "Systèmes",
                "icon": "ph-cube",
                "permission": "system.manage",
            },
            {
                "href": "/admin/vtts/",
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
                "href": "/admin/users/",
                "label": "Utilisateurs",
                "icon": "ph-users",
                "permission": "users.view",
            },
            {
                "href": "/admin/infractions/",
                "label": "Modération",
                "icon": "ph-warning-octagon",
                "permission": "moderation.manage",
            },
            {
                "href": "/admin/trophies/",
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
                "href": "/admin/channels/",
                "label": "Catégories (salons)",
                "icon": "ph-hash",
                "permission": "channel.manage",
            },
            {
                "href": "/admin/discord/",
                "label": "Messages Discord",
                "icon": "ph-paper-plane-tilt",
                "permission": "discord.send",
            },
            {
                "href": "/admin/discord/tasks/",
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
                "href": "/admin/site/pages/",
                "label": "Pages",
                "icon": "ph-file-text",
                "permission": "site.edit",
                # Redirections are reached from the pages/posts lists.
                "active_on": ("/admin/site/redirects/",),
            },
            {
                "href": "/admin/site/posts/",
                "label": "Actualités",
                "icon": "ph-newspaper",
                "permission": "site.edit",
            },
            {
                "href": "/admin/media/",
                "label": "Médiathèque",
                "icon": "ph-images",
                "permission": "media.upload",
            },
            {
                "href": "/admin/charte/",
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
                "href": "/admin/permissions/",
                "label": "Permissions",
                "icon": "ph-shield-check",
                "permission": "permissions.manage",
            },
            {
                "href": "/admin/settings/",
                "label": "Paramètres",
                "icon": "ph-sliders",
                "permission": None,
            },
            {
                "href": "/admin/game-events/",
                "label": "Audit des annonces",
                "icon": "ph-scroll",
                "permission": "game_event.view",
            },
            {
                "href": "/admin/app-logs/",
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


def active_admin_href(path: str) -> str | None:
    """The admin section a page belongs to, for the sidebar's highlight.

    Args:
        path: The request path (e.g. ``/admin/discord/tasks/3/``).

    Returns:
        The ``href`` of the section whose path (or ``active_on`` prefix) is the
        longest prefix of ``path`` (``/admin/discord/tasks/`` beats
        ``/admin/discord/``), or None when no section matches.
    """
    best, best_length = None, 0
    for group in ADMIN_GROUPS:
        for section in group["sections"]:
            for prefix in (section["href"], *section.get("active_on", ())):
                if path.startswith(prefix) and len(prefix) > best_length:
                    best, best_length = section["href"], len(prefix)
    return best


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
        Dict with the ``admin_groups`` template variable and ``admin_active_href``
        (the sidebar section of the current page).
    """
    return {
        "admin_groups": visible_admin_groups(
            session.get("is_admin", False), session.get("permissions", [])
        ),
        "admin_active_href": active_admin_href(request.path) if has_request_context() else None,
    }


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
    trophies,
    users,
)

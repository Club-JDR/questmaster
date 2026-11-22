"""Runtime settings and cache endpoints (admins only, as the admin settings page).

Thin controllers over ``SettingsService``: the environment overrides
(Discord ids), the operational settings (direct permissions, dashboard sizes,
page sizes) and the cache panel (``qm.cli.clear_cache_target``, the dispatch
``flask clear-cache`` uses).
"""

import logging

from flask import Blueprint, g, jsonify

from config.constants import (
    CACHE_TARGET_LABELS,
    DASHBOARD_LIMIT_MAX,
    DISCORD_ROLE_LIMIT,
    GAMES_PER_PAGE_MAX,
    PROFILE_REFRESH_BATCH_SIZE_MAX,
)
from core.exceptions import DiscordAPIError
from core.services.discord import DiscordService
from core.services.setting import SettingsService
from qm.api.auth import api_admin_required
from qm.api.schemas import cache_clear_schema, load_json_body, settings_schema
from qm.cli import clear_cache_target

settings_bp = Blueprint("api_settings", __name__)

logger = logging.getLogger(__name__)

settings_service = SettingsService()
discord_service = DiscordService()

# Operational setting → name of its SettingsService setter (looked up at call
# time, so tests can patch the module's ``settings_service``).
_OPERATIONAL_SETTERS = {
    "direct_permissions": "set_direct_permissions",
    "role_auto_threshold": "set_role_auto_threshold",
    "dashboard_agenda_limit": "set_dashboard_agenda_limit",
    "dashboard_open_limit": "set_dashboard_open_limit",
    "games_per_page": "set_games_per_page",
    "profile_refresh_batch_size": "set_profile_refresh_batch_size",
}


def _role_count() -> int | None:
    """Guild role count (cached an hour by ``DiscordService``), or None if Discord fails."""
    try:
        return discord_service.count_roles_cached()
    except (DiscordAPIError, RuntimeError) as exc:
        logger.warning(f"Could not fetch guild role count: {exc}")
        return None


def _settings_payload() -> dict:
    """Build the ``Settings`` response.

    Returns:
        The overrides, the operational values with their bounds, the cache
        targets with their labels (``all`` is implied) and the current guild
        role count (null when Discord fails).
    """
    return {
        "overrides": settings_service.get_effective(),
        "operational": {
            "direct_permissions": settings_service.is_direct_permissions_enabled(),
            "role_auto_threshold": settings_service.get_role_auto_threshold(),
            "dashboard_agenda_limit": settings_service.get_dashboard_agenda_limit(),
            "dashboard_open_limit": settings_service.get_dashboard_open_limit(),
            "games_per_page": settings_service.get_games_per_page(),
            "profile_refresh_batch_size": settings_service.get_profile_refresh_batch_size(),
        },
        "limits": {
            "discord_role_limit": DISCORD_ROLE_LIMIT,
            "dashboard_limit_max": DASHBOARD_LIMIT_MAX,
            "games_per_page_max": GAMES_PER_PAGE_MAX,
            "profile_refresh_batch_size_max": PROFILE_REFRESH_BATCH_SIZE_MAX,
        },
        "cache_targets": [
            {"target": target, "label": label} for target, label in CACHE_TARGET_LABELS.items()
        ],
        "role_count": _role_count(),
    }


@settings_bp.route("/settings/", methods=["GET"])
@api_admin_required
def get_settings():
    """Get the runtime settings.

    Returns:
        JSON settings.
    """
    return jsonify(_settings_payload())


@settings_bp.route("/settings/", methods=["PATCH"])
@api_admin_required
def update_settings():
    """Update some settings.

    Body: ``{"overrides": {KEY: value | null}, "operational": {...}}``, both
    optional; only the keys sent change. A blank or null override falls back
    to the environment value.

    Returns:
        JSON settings after the change.

    Raises:
        ValidationError: If the body is invalid, a key cannot be overridden or a
            value is out of bounds (applied up to the failing one).
    """
    body = load_json_body(settings_schema)
    updated_by = g.api_user.id
    if body.get("overrides"):
        settings_service.set_many(body["overrides"], updated_by_id=updated_by)
    for name, value in (body.get("operational") or {}).items():
        getattr(settings_service, _OPERATIONAL_SETTERS[name])(value, updated_by_id=updated_by)
    return jsonify(_settings_payload())


@settings_bp.route("/settings/cache/clear/", methods=["POST"])
@api_admin_required
def clear_cache():
    """Clear one cached surface, or the whole cache (``"all"``).

    Returns:
        JSON ``{"target": target}``.

    Raises:
        ValidationError: If the target is unknown.
    """
    target = load_json_body(cache_clear_schema)["target"]
    clear_cache_target(target)
    return jsonify({"target": target})

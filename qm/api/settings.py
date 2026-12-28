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
    DECISION_MIN_VOTES_MAX,
    DISCORD_ROLE_LIMIT,
    GAMES_PER_PAGE_MAX,
    MEMBERSHIP_INFRACTION_WINDOW_MONTHS_MAX,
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
            "membership_blocking_severity": settings_service.get_membership_blocking_severity(),
            "membership_infraction_window_months": (
                settings_service.get_membership_infraction_window_months()
            ),
            "gm_role_mode": settings_service.get_gm_role_mode(),
            "decision_majority": settings_service.get_decision_majority(),
            "decision_min_votes": settings_service.get_decision_min_votes(),
            "decision_closes_early": settings_service.is_decision_closed_early(),
            "project_reminder_hour": settings_service.get_project_reminder_hour(),
        },
        "limits": {
            "discord_role_limit": DISCORD_ROLE_LIMIT,
            "dashboard_limit_max": DASHBOARD_LIMIT_MAX,
            "games_per_page_max": GAMES_PER_PAGE_MAX,
            "profile_refresh_batch_size_max": PROFILE_REFRESH_BATCH_SIZE_MAX,
            "membership_infraction_window_months_max": MEMBERSHIP_INFRACTION_WINDOW_MONTHS_MAX,
            "decision_min_votes_max": DECISION_MIN_VOTES_MAX,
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
            value is out of bounds (nothing is then changed).
    """
    body = load_json_body(settings_schema)
    settings_service.update(
        body.get("overrides"), body.get("operational"), updated_by_id=g.api_user.id
    )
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

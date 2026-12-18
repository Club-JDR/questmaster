"""Settings service resolving configuration from the database, then the env.

Operational Discord identifiers (guild, role and channel IDs, invite) may be
overridden at runtime by an admin and stored in the ``app_setting`` table. Any key that is
not overridden falls back to the environment-backed ``app.config`` value loaded
at startup. Secrets (bot token, client secret, JWT key, database URI) are never
overridable and always come from the environment.
"""

from __future__ import annotations

import json
import logging
import re
import string
from typing import Any
from urllib.parse import urlsplit

from flask import current_app, g, has_app_context
from sqlalchemy.exc import SQLAlchemyError

from config.constants import (
    CATEGORY_NAME_TEMPLATES,
    DASHBOARD_AGENDA_LIMIT_DEFAULT,
    DASHBOARD_LIMIT_MAX,
    DASHBOARD_OPEN_LIMIT_DEFAULT,
    DISCORD_CATEGORY_AUTO_THRESHOLD_DEFAULT,
    DISCORD_CATEGORY_CHANNEL_LIMIT,
    DISCORD_ROLE_AUTO_THRESHOLD_DEFAULT,
    GAMES_PER_PAGE,
    GAMES_PER_PAGE_MAX,
    INFRACTION_SEVERITY_LABELS,
    MEMBERSHIP_BLOCKING_SEVERITY_DEFAULT,
    MEMBERSHIP_INFRACTION_WINDOW_MONTHS_DEFAULT,
    MEMBERSHIP_INFRACTION_WINDOW_MONTHS_MAX,
    PROFILE_REFRESH_BATCH_SIZE_DEFAULT,
    PROFILE_REFRESH_BATCH_SIZE_MAX,
)
from core.exceptions import ValidationError
from core.extensions import db
from core.models.user import get_user_roles
from core.repositories.setting import SettingRepository
from core.utils.discord_invite import parse_invite_code
from core.utils.logger import sanitize_log_value

logger = logging.getLogger(__name__)

# Key under which the admin-managed list of postable Discord channels is stored.
# Distinct from OVERRIDABLE_SETTINGS (env-backed overrides): this is a fully
# DB-managed JSON list of ``{"label": ..., "id": ...}`` entries.
POST_CHANNELS_KEY = "discord_post_channels"

# Fully DB-managed operational settings (not env-backed). When direct permissions
# are enabled, new games grant players access via per-channel permission overwrites
# instead of a dedicated role. The auto-threshold is the guild role count at which
# the scheduler turns the toggle on automatically.
DIRECT_PERMISSIONS_KEY = "discord_use_direct_permissions"
ROLE_AUTO_THRESHOLD_KEY = "discord_role_auto_threshold"

# Fully DB-managed dashboard sizes.
DASHBOARD_AGENDA_LIMIT_KEY = "dashboard_agenda_limit"
DASHBOARD_OPEN_LIMIT_KEY = "dashboard_open_limit"

# Fully DB-managed: number of game cards shown per page on the public card grid.
GAMES_PER_PAGE_KEY = "games_per_page"

# Fully DB-managed: number of active users the scheduler refreshes from Discord
# per run. Kept low to avoid bursting past Discord's rate limits.
PROFILE_REFRESH_BATCH_SIZE_KEY = "profile_refresh_batch_size"

# Fully DB-managed Discord category settings: the fill level at which a fresh
# category is auto-provisioned, and the per-type category name templates.
CATEGORY_AUTO_THRESHOLD_KEY = "discord_category_auto_threshold"
CATEGORY_NAME_TEMPLATES_KEY = "discord_category_name_templates"

# Fully DB-managed membership rules: joining is refused to a member who received an
# infraction at least this severe within the last N months.
MEMBERSHIP_BLOCKING_SEVERITY_KEY = "membership_blocking_severity"
MEMBERSHIP_INFRACTION_WINDOW_KEY = "membership_infraction_window_months"

# Fully DB-managed: the donation form (HelloAsso's hosted one) the public site links to.
# Unset, the site shows no donation link.
DONATION_URL_KEY = "donation_url"

# Fully DB-managed: the public site's home page text about the association (Markdown).
# Unset, the default below, its call for donations left out without a donation link.
ASSOCIATION_TEXT_KEY = "association_text"
ASSOCIATION_TEXT_MAX = 5000
ASSOCIATION_TEXT_DEFAULT = (
    "Le Club JDR est une association loi 1901, créée en décembre 2022 et animée par des bénévoles."
)
ASSOCIATION_TEXT_DEFAULT_DONATION = (
    f"{ASSOCIATION_TEXT_DEFAULT}\n\n"
    "Envie de nous donner un coup de pouce ? Un don, même petit, nous aide à faire vivre le "
    "club, ses outils en ligne et ses événements."
)

# Operational settings the public site's pages show.
_SITE_SETTINGS = frozenset({"donation_url", "association_text"})

# Bounded integers of the settings page: stored key and inclusive maximum.
_BOUNDED_SETTINGS: dict[str, tuple[str, int]] = {
    "dashboard_agenda_limit": (DASHBOARD_AGENDA_LIMIT_KEY, DASHBOARD_LIMIT_MAX),
    "dashboard_open_limit": (DASHBOARD_OPEN_LIMIT_KEY, DASHBOARD_LIMIT_MAX),
    "games_per_page": (GAMES_PER_PAGE_KEY, GAMES_PER_PAGE_MAX),
    "profile_refresh_batch_size": (PROFILE_REFRESH_BATCH_SIZE_KEY, PROFILE_REFRESH_BATCH_SIZE_MAX),
    "membership_infraction_window_months": (
        MEMBERSHIP_INFRACTION_WINDOW_KEY,
        MEMBERSHIP_INFRACTION_WINDOW_MONTHS_MAX,
    ),
}

# Setting groups, used only to organise the admin settings page.
_GROUP_SERVER = "Serveur Discord"
_GROUP_ROLES = "Rôles Discord"
_GROUP_CHANNELS = "Salons Discord"
_GROUP_SITE = "Site public"

# Stored as an invite code, whether a code or a link was typed.
DISCORD_INVITE_KEY = "DISCORD_INVITE"

# Keys an admin may override from the database, with display metadata for the
# admin UI. The ``group`` field is only used to organise the settings page.
OVERRIDABLE_SETTINGS: list[dict[str, str]] = [
    {"key": "DISCORD_GUILD_ID", "label": "ID du serveur", "group": _GROUP_SERVER},
    {"key": "DISCORD_GUILD_NAME", "label": "Nom du serveur", "group": _GROUP_SERVER},
    {"key": "DISCORD_GM_ROLE_ID", "label": "ID du rôle MJ", "group": _GROUP_ROLES},
    {"key": "DISCORD_ADMIN_ROLE_ID", "label": "ID du rôle Admin", "group": _GROUP_ROLES},
    {"key": "DISCORD_PLAYER_ROLE_ID", "label": "ID du rôle Joueur", "group": _GROUP_ROLES},
    {"key": "POSTS_CHANNEL_ID", "label": "ID du salon des annonces", "group": _GROUP_CHANNELS},
    {"key": "ADMIN_CHANNEL_ID", "label": "ID du salon admin", "group": _GROUP_CHANNELS},
    {
        "key": "MEMBERS_CHANNEL_ID",
        "label": "ID du salon des adhérent·es",
        "group": _GROUP_CHANNELS,
    },
    {
        "key": DISCORD_INVITE_KEY,
        "label": "Invitation Discord (code ou lien)",
        "group": _GROUP_SITE,
    },
]

OVERRIDABLE_KEYS: frozenset[str] = frozenset(item["key"] for item in OVERRIDABLE_SETTINGS)

ADMIN_ROLE_KEY = "DISCORD_ADMIN_ROLE_ID"

# Overrides holding a Discord id.
_DISCORD_ID_KEYS: frozenset[str] = frozenset(
    key for key in OVERRIDABLE_KEYS if key.endswith("_ID")
)
_DISCORD_ID = re.compile(r"\d{1,32}", re.ASCII)

# Key under which the per-request overrides map is memoised on ``flask.g``.
_G_CACHE_KEY = "_app_setting_overrides"


def _is_valid_template(template: str) -> bool:
    """Whether a category name template formats with a plain ``n`` alone."""
    try:
        parts = list(string.Formatter().parse(template))
    except ValueError:  # unbalanced brace
        return False
    names = [name for _text, name, spec, conversion in parts if name is not None]
    plain = all(not spec and not conversion for _text, _name, spec, conversion in parts)
    return plain and set(names) == {"n"}


class SettingsService:
    """Resolve and manage database-backed configuration overrides."""

    def __init__(self, repository: SettingRepository | None = None):
        self.repo = repository or SettingRepository()

    def _overrides(self) -> dict[str, str | None]:
        """Return the override map, memoised on the request context.

        Reading every overridable key during a request (guild id + role ids in
        templates and auth) collapses to a single query. If the overrides table
        is unreachable, an empty map is returned so callers fall back to the
        environment-backed configuration rather than failing.

        Returns:
            Mapping of stored keys to their (possibly None) override values.
        """
        in_context = has_app_context()
        if in_context:
            cached = g.get(_G_CACHE_KEY)
            if cached is not None:
                return cached

        try:
            overrides = self.repo.get_map()
        except (SQLAlchemyError, RuntimeError) as exc:
            logger.warning(f"Could not load setting overrides, using env values: {exc}")
            overrides = {}

        if in_context:
            setattr(g, _G_CACHE_KEY, overrides)
        return overrides

    def _invalidate(self) -> None:
        """Drop the request-scoped overrides cache after a write."""
        if has_app_context():
            g.pop(_G_CACHE_KEY, None)

    def get(self, key: str, default: Any = None) -> Any:
        """Resolve a configuration value: database override, then environment.

        Args:
            key: Configuration key.
            default: Value returned when neither an override nor an env value exists.

        Returns:
            The override value if set to a non-empty string, otherwise the
            ``app.config`` value, otherwise ``default``.
        """
        if key in OVERRIDABLE_KEYS:
            override = self._overrides().get(key)
            if override:
                return override
        return current_app.config.get(key, default)

    def get_effective(self) -> list[dict]:
        """Describe every overridable setting for the admin UI.

        Returns:
            List of dicts with ``key``, ``label``, ``group``, ``env_value``
            (the environment fallback), ``override`` (the stored value or None)
            and ``effective`` (the value currently in use).
        """
        overrides = self._overrides()
        result = []
        for item in OVERRIDABLE_SETTINGS:
            key = item["key"]
            env_value = current_app.config.get(key)
            override = overrides.get(key)
            result.append(
                {
                    "key": key,
                    "label": item["label"],
                    "group": item["group"],
                    "env_value": env_value,
                    "override": override,
                    "effective": override or env_value,
                }
            )
        return result

    @staticmethod
    def _clean_override(key: str, value: str | None) -> str:
        """Normalise the value of an override before storing it.

        Args:
            key: Overridable configuration key.
            value: Value typed by the admin.

        Returns:
            The value to store, empty to clear the override.

        Raises:
            ValidationError: If a Discord id is not digits only, or the Discord
                invite is neither a code nor a link.
        """
        cleaned = (value or "").strip()
        if cleaned and key in _DISCORD_ID_KEYS and not _DISCORD_ID.fullmatch(cleaned):
            raise ValidationError("A Discord id is digits only.", field=key)
        if key != DISCORD_INVITE_KEY or not cleaned:
            return cleaned
        code = parse_invite_code(cleaned)
        if code is None:
            raise ValidationError("Invalid Discord invite.", field=DISCORD_INVITE_KEY)
        return code

    def _check_admin_role(self, cleaned: str, updated_by_id: str | None) -> None:
        """Refuse an admin role that would lock its author out of the settings.

        Args:
            cleaned: Override to store, empty to go back to the environment's role.
            updated_by_id: Discord ID of the admin performing the change, if any.

        Raises:
            ValidationError: If the role changes to one the author does not hold.
        """
        role_id = cleaned or current_app.config.get(ADMIN_ROLE_KEY)
        if updated_by_id is None or role_id == self.get(ADMIN_ROLE_KEY):
            return
        if role_id not in get_user_roles(updated_by_id):
            raise ValidationError(
                "The author does not hold this admin role.", field=ADMIN_ROLE_KEY
            )

    def set(self, key: str, value: str | None, updated_by_id: str | None = None) -> None:
        """Create, update or clear a single override.

        An empty or whitespace-only value clears the override so the key falls
        back to the environment value.

        Args:
            key: Configuration key to override.
            value: New override value, or empty/None to clear it.
            updated_by_id: Discord ID of the admin performing the change.

        Raises:
            ValidationError: If the key is not in the overridable allowlist, the
                value is invalid or the author does not hold the new admin role.
        """
        if key not in OVERRIDABLE_KEYS:
            raise ValidationError(f"Setting '{key}' cannot be overridden.", field="key")

        cleaned = self._clean_override(key, value)
        if key == ADMIN_ROLE_KEY:
            self._check_admin_role(cleaned, updated_by_id)
        if cleaned:
            self.repo.upsert(key, cleaned, updated_by_id)
        else:
            self.repo.delete_by_key(key)
        db.session.commit()
        self._invalidate()
        logger.info(
            f"Setting override '{key}' {'set to ' + sanitize_log_value(cleaned) if cleaned else 'cleared'} "
            f"by user {updated_by_id}"
        )

    def _read_post_channels(self) -> list[dict]:
        """Read and normalise the stored postable-channel list.

        Returns:
            List of ``{"label": str, "id": str}`` dicts. Invalid or missing
            data yields an empty list.
        """
        setting = self.repo.get_by_key(POST_CHANNELS_KEY)
        if setting is None or not setting.value:
            return []
        try:
            items = json.loads(setting.value)
        except ValueError, TypeError:
            logger.warning("Stored post channels are not valid JSON; ignoring.")
            return []
        return [
            {"label": str(item.get("label") or item["id"]), "id": str(item["id"])}
            for item in items
            if isinstance(item, dict) and item.get("id")
        ]

    def _write_post_channels(self, channels: list[dict], updated_by_id: str | None) -> None:
        """Persist the postable-channel list as JSON and commit.

        Args:
            channels: List of ``{"label", "id"}`` dicts.
            updated_by_id: Discord ID of the admin performing the change.
        """
        self.repo.upsert(POST_CHANNELS_KEY, json.dumps(channels), updated_by_id)
        db.session.commit()
        self._invalidate()

    def get_post_channels(self) -> list[dict]:
        """Return the admin-managed Discord channels an admin may post into.

        Returns:
            List of dicts with ``label`` and ``channel_id``.
        """
        return [{"label": c["label"], "channel_id": c["id"]} for c in self._read_post_channels()]

    def is_post_channel(self, channel_id: str) -> bool:
        """Check whether a Discord channel ID is a configured postable channel.

        Args:
            channel_id: Discord channel ID.

        Returns:
            True if the channel is in the managed postable list.
        """
        return any(c["id"] == channel_id for c in self._read_post_channels())

    def get_post_channel_label(self, channel_id: str) -> str | None:
        """Return the human label for a postable channel ID, if configured.

        Args:
            channel_id: Discord channel ID.

        Returns:
            The channel label, or None if not configured.
        """
        for c in self._read_post_channels():
            if c["id"] == channel_id:
                return c["label"]
        return None

    def add_post_channel(
        self, label: str, channel_id: str, updated_by_id: str | None = None
    ) -> None:
        """Add a channel to the managed postable list.

        Args:
            label: Human-friendly channel name shown in the compose dropdown.
            channel_id: Discord channel ID to post into.
            updated_by_id: Discord ID of the admin performing the change.

        Raises:
            ValidationError: If the ID is missing or already present.
        """
        channel_id = (channel_id or "").strip()
        label = (label or "").strip()
        if not channel_id:
            raise ValidationError("Channel ID is required.", field="channel_id")
        channels = self._read_post_channels()
        if any(c["id"] == channel_id for c in channels):
            raise ValidationError("Channel already added.", field="channel_id")
        channels.append({"label": label or channel_id, "id": channel_id})
        self._write_post_channels(channels, updated_by_id)
        logger.info(
            f"Post channel {sanitize_log_value(channel_id)} "
            f"('{sanitize_log_value(label or channel_id)}') added by user {updated_by_id}"
        )

    def remove_post_channel(self, channel_id: str, updated_by_id: str | None = None) -> None:
        """Remove a channel from the managed postable list.

        Args:
            channel_id: Discord channel ID to remove.
            updated_by_id: Discord ID of the admin performing the change.
        """
        channels = [c for c in self._read_post_channels() if c["id"] != channel_id]
        self._write_post_channels(channels, updated_by_id)
        logger.info(
            f"Post channel {sanitize_log_value(channel_id)} removed by user {updated_by_id}"
        )

    def set_many(self, values: dict[str, str | None], updated_by_id: str | None = None) -> None:
        """Apply several overrides in one transaction.

        Args:
            values: Mapping of overridable keys to their new values.
            updated_by_id: Discord ID of the admin performing the change.

        Raises:
            ValidationError: If any key is not in the overridable allowlist, any
                value is invalid or the author does not hold the new admin role
                (nothing is then stored).
        """
        self.update(overrides=values, updated_by_id=updated_by_id)

    def update(
        self,
        overrides: dict[str, str | None] | None = None,
        operational: dict | None = None,
        updated_by_id: str | None = None,
    ) -> None:
        """Apply overrides and operational settings in one transaction.

        Args:
            overrides: Overridable keys and their new values.
            operational: Operational settings (API names) and their new values.
            updated_by_id: Discord ID of the admin performing the change.

        Raises:
            ValidationError: If any key is unknown or any value invalid (nothing is
                then stored).
        """
        overrides, operational = overrides or {}, operational or {}
        values = self._clean_overrides(overrides, updated_by_id)
        values |= dict(self._clean_operational(*item) for item in operational.items())
        for key, value in values.items():
            if value:
                self.repo.upsert(key, value, updated_by_id)
            else:
                self.repo.delete_by_key(key)
        db.session.commit()
        self._invalidate()
        if _SITE_SETTINGS & operational.keys():
            self._purge_site_pages()
        logger.info(
            f"Settings updated ({', '.join(sorted([*overrides, *operational]))}) "
            f"by user {updated_by_id}"
        )

    def _clean_operational(self, name: str, value) -> tuple[str, str]:
        """Validate an operational setting.

        Args:
            name: Its API name.
            value: Raw value.

        Returns:
            The stored key and value.

        Raises:
            ValidationError: If the setting is unknown or its value invalid.
        """
        if name == "direct_permissions":
            return DIRECT_PERMISSIONS_KEY, "true" if value else "false"
        if name == "role_auto_threshold":
            return ROLE_AUTO_THRESHOLD_KEY, self._clean_threshold(value)
        if name == "membership_blocking_severity":
            return MEMBERSHIP_BLOCKING_SEVERITY_KEY, self._clean_severity(value)
        if name == "donation_url":
            return DONATION_URL_KEY, self._clean_donation_url(value)
        if name == "association_text":
            return ASSOCIATION_TEXT_KEY, self._clean_association_text(value)
        if name not in _BOUNDED_SETTINGS:
            raise ValidationError(f"Unknown setting '{name}'.", field=name)
        key, maximum = _BOUNDED_SETTINGS[name]
        return key, self._clean_bounded_int(value, maximum, name)

    def _clean_overrides(
        self, values: dict[str, str | None], updated_by_id: str | None
    ) -> dict[str, str]:
        """Validate overrides.

        Args:
            values: Overridable keys and their new values.
            updated_by_id: Discord ID of the admin performing the change.

        Returns:
            The values to store, empty ones clearing their override.

        Raises:
            ValidationError: If any key is not in the overridable allowlist, any
                value is invalid or the author does not hold the new admin role.
        """
        unknown = set(values) - OVERRIDABLE_KEYS
        if unknown:
            raise ValidationError(
                f"Settings cannot be overridden: {', '.join(sorted(unknown))}.", field="key"
            )

        cleaned_values = {key: self._clean_override(key, raw) for key, raw in values.items()}
        if ADMIN_ROLE_KEY in cleaned_values:
            self._check_admin_role(cleaned_values[ADMIN_ROLE_KEY], updated_by_id)
        return cleaned_values

    def is_direct_permissions_enabled(self) -> bool:
        """Return whether new games should use direct per-player channel permissions.

        When enabled, games are created without a dedicated Discord role; players are
        granted channel access via individual permission overwrites instead.

        Returns:
            True if the direct-permission mode is enabled.
        """
        setting = self.repo.get_by_key(DIRECT_PERMISSIONS_KEY)
        return bool(setting and setting.value == "true")

    def set_direct_permissions(self, enabled: bool, updated_by_id: str | None = None) -> None:
        """Enable or disable direct per-player channel permissions for new games.

        Args:
            enabled: Whether direct-permission mode should be on.
            updated_by_id: Discord ID of the admin performing the change (or None when
                set automatically by the role-count monitor).
        """
        self.repo.upsert(DIRECT_PERMISSIONS_KEY, "true" if enabled else "false", updated_by_id)
        db.session.commit()
        self._invalidate()
        logger.info(
            f"Direct channel permissions {'enabled' if enabled else 'disabled'} "
            f"by {'user ' + str(updated_by_id) if updated_by_id else 'the role-count monitor'}"
        )

    def get_role_auto_threshold(self) -> int:
        """Return the guild role count at which direct permissions auto-enable.

        Returns:
            The configured threshold, or :data:`DISCORD_ROLE_AUTO_THRESHOLD_DEFAULT`
            when unset or invalid.
        """
        setting = self.repo.get_by_key(ROLE_AUTO_THRESHOLD_KEY)
        if setting and setting.value:
            try:
                return int(setting.value)
            except ValueError:
                logger.warning("Stored role auto-threshold is not an integer; using default.")
        return DISCORD_ROLE_AUTO_THRESHOLD_DEFAULT

    def set_role_auto_threshold(self, threshold: int, updated_by_id: str | None = None) -> None:
        """Set the guild role count at which direct permissions auto-enable.

        Args:
            threshold: Role count threshold (must be a positive integer).
            updated_by_id: Discord ID of the admin performing the change.

        Raises:
            ValidationError: If the threshold is not a positive integer.
        """
        self.update(operational={"role_auto_threshold": threshold}, updated_by_id=updated_by_id)

    @staticmethod
    def _clean_threshold(threshold) -> str:
        """Return a role threshold to store; ``ValidationError`` unless a positive integer."""
        try:
            value = int(threshold)
        except TypeError, ValueError:
            raise ValidationError("Threshold must be an integer.", field="threshold")
        if value <= 0:
            raise ValidationError("Threshold must be a positive integer.", field="threshold")
        return str(value)

    def _get_positive_int(self, key: str, default: int) -> int:
        """Return a stored positive-integer setting, falling back to a default.

        Args:
            key: Setting key to read.
            default: Value returned when the setting is unset or not an integer.

        Returns:
            The stored integer, or ``default`` when unset or invalid.
        """
        setting = self.repo.get_by_key(key)
        if setting and setting.value:
            try:
                return int(setting.value)
            except ValueError:
                logger.warning("Stored %s is not an integer; using default.", key)
        return default

    @staticmethod
    def _clean_bounded_int(value, maximum: int, field: str) -> str:
        """Validate a bounded positive-integer setting.

        Args:
            value: Raw value to parse.
            maximum: Inclusive upper bound for the value.
            field: Field name attached to a raised ``ValidationError``.

        Returns:
            The value to store.

        Raises:
            ValidationError: If the value is not an integer within ``1..maximum``.
        """
        try:
            parsed = int(value)
        except TypeError, ValueError:
            raise ValidationError("Value must be an integer.", field=field)
        if parsed <= 0 or parsed > maximum:
            raise ValidationError(f"Value must be between 1 and {maximum}.", field=field)
        return str(parsed)

    @staticmethod
    def _clean_severity(value) -> str:
        """Validate an infraction severity setting.

        Args:
            value: Raw value to parse.

        Returns:
            The value to store.

        Raises:
            ValidationError: If the value is not a known severity.
        """
        try:
            parsed = int(value)
        except TypeError, ValueError:
            raise ValidationError(
                "Value must be an integer.", field="membership_blocking_severity"
            )
        if parsed not in INFRACTION_SEVERITY_LABELS:
            raise ValidationError("Unknown severity.", field="membership_blocking_severity")
        return str(parsed)

    @staticmethod
    def _clean_donation_url(value: str | None) -> str:
        """Validate the donation link: an absolute https URL, or nothing.

        Args:
            value: Link typed by the admin.

        Returns:
            The link to store, empty to clear it.

        Raises:
            ValidationError: If set but not an absolute https URL.
        """
        cleaned = (value or "").strip()
        if not cleaned:
            return ""
        try:
            parts = urlsplit(cleaned)
        except ValueError:  # a malformed host
            parts = None
        if parts is None or parts.scheme != "https" or not parts.netloc:
            raise ValidationError(
                "The donation link must be an absolute https URL.", field="donation_url"
            )
        return cleaned

    @staticmethod
    def _purge_site_pages() -> None:
        """Have the public site reload its pages, which show these settings."""
        # Imported here: the showcase service reads its settings from this module.
        from core.services.showcase import ShowcaseService

        ShowcaseService.purge_site_pages()

    def get_donation_url(self) -> str | None:
        """Return the donation form the public site links to.

        Returns:
            The link, or None when unset (the site then shows no donation link).
        """
        setting = self.repo.get_by_key(DONATION_URL_KEY)
        return (setting.value or None) if setting else None

    @staticmethod
    def _clean_association_text(value: str | None) -> str:
        """Validate the association's text.

        Args:
            value: Markdown typed by the admin.

        Returns:
            The text to store, empty when blank or left as the default one (which
            then keeps following the code and the donation link).

        Raises:
            ValidationError: If it is longer than ``ASSOCIATION_TEXT_MAX``.
        """
        text = (value or "").replace("\r\n", "\n").strip()
        if len(text) > ASSOCIATION_TEXT_MAX:
            raise ValidationError(
                f"Text is at most {ASSOCIATION_TEXT_MAX} characters.", field="association_text"
            )
        if text in (ASSOCIATION_TEXT_DEFAULT, ASSOCIATION_TEXT_DEFAULT_DONATION):
            return ""
        return text

    def get_association_text(self) -> str:
        """Return the public site's home page text about the association.

        Returns:
            The admin's Markdown, else the default text, which calls for donations
            only when a donation link is set.
        """
        setting = self.repo.get_by_key(ASSOCIATION_TEXT_KEY)
        if setting and setting.value:
            return setting.value
        if self.get_donation_url():
            return ASSOCIATION_TEXT_DEFAULT_DONATION
        return ASSOCIATION_TEXT_DEFAULT

    def get_membership_blocking_severity(self) -> int:
        """Return the lowest infraction severity that bars a member from joining.

        Returns:
            The stored severity, or :data:`MEMBERSHIP_BLOCKING_SEVERITY_DEFAULT` when
            unset or invalid.
        """
        setting = self.repo.get_by_key(MEMBERSHIP_BLOCKING_SEVERITY_KEY)
        try:
            value = int(setting.value) if setting and setting.value else None
        except ValueError:
            value = None
        if value not in INFRACTION_SEVERITY_LABELS:
            return MEMBERSHIP_BLOCKING_SEVERITY_DEFAULT
        return value

    def get_membership_infraction_window_months(self) -> int:
        """Return how many months back an infraction bars a member from joining.

        Returns:
            The stored value, or :data:`MEMBERSHIP_INFRACTION_WINDOW_MONTHS_DEFAULT`
            when unset or invalid.
        """
        return self._get_positive_int(
            MEMBERSHIP_INFRACTION_WINDOW_KEY, MEMBERSHIP_INFRACTION_WINDOW_MONTHS_DEFAULT
        )

    def get_dashboard_agenda_limit(self) -> int:
        """Return the number of upcoming sessions listed in the dashboard agenda.

        Returns:
            The stored value, or :data:`DASHBOARD_AGENDA_LIMIT_DEFAULT` when unset
            or invalid.
        """
        return self._get_positive_int(DASHBOARD_AGENDA_LIMIT_KEY, DASHBOARD_AGENDA_LIMIT_DEFAULT)

    def set_dashboard_agenda_limit(
        self, value: int | str, updated_by_id: str | None = None
    ) -> None:
        """Set the number of upcoming sessions listed in the dashboard agenda.

        Args:
            value: Session count (1..:data:`DASHBOARD_LIMIT_MAX`).
            updated_by_id: Discord ID of the admin performing the change.

        Raises:
            ValidationError: If the value is not an integer within bounds.
        """
        self.update(operational={"dashboard_agenda_limit": value}, updated_by_id=updated_by_id)

    def get_dashboard_open_limit(self) -> int:
        """Return the number of open announcements previewed on the dashboard.

        Returns:
            The stored value, or :data:`DASHBOARD_OPEN_LIMIT_DEFAULT` when unset
            or invalid.
        """
        return self._get_positive_int(DASHBOARD_OPEN_LIMIT_KEY, DASHBOARD_OPEN_LIMIT_DEFAULT)

    def set_dashboard_open_limit(self, value: int | str, updated_by_id: str | None = None) -> None:
        """Set the number of open announcements previewed on the dashboard.

        Args:
            value: Card count (1..:data:`DASHBOARD_LIMIT_MAX`).
            updated_by_id: Discord ID of the admin performing the change.

        Raises:
            ValidationError: If the value is not an integer within bounds.
        """
        self.update(operational={"dashboard_open_limit": value}, updated_by_id=updated_by_id)

    def get_games_per_page(self) -> int:
        """Return the configured card-grid page size.

        Returns:
            The stored page size, or :data:`GAMES_PER_PAGE` when unset or invalid.
        """
        return self._get_positive_int(GAMES_PER_PAGE_KEY, GAMES_PER_PAGE)

    def set_games_per_page(self, value: int | str, updated_by_id: str | None = None) -> None:
        """Set the number of game cards shown per page on the public card grid.

        Args:
            value: Page size (1..:data:`GAMES_PER_PAGE_MAX`).
            updated_by_id: Discord ID of the admin performing the change.

        Raises:
            ValidationError: If the value is not an integer within bounds.
        """
        self.update(operational={"games_per_page": value}, updated_by_id=updated_by_id)

    def get_profile_refresh_batch_size(self) -> int:
        """Return the number of users the scheduler refreshes from Discord per run.

        Returns:
            The stored batch size, or :data:`PROFILE_REFRESH_BATCH_SIZE_DEFAULT`
            when unset or invalid.
        """
        return self._get_positive_int(
            PROFILE_REFRESH_BATCH_SIZE_KEY, PROFILE_REFRESH_BATCH_SIZE_DEFAULT
        )

    def set_profile_refresh_batch_size(
        self, value: int | str, updated_by_id: str | None = None
    ) -> None:
        """Set the number of users the scheduler refreshes from Discord per run.

        Args:
            value: Batch size (1..:data:`PROFILE_REFRESH_BATCH_SIZE_MAX`).
            updated_by_id: Discord ID of the admin performing the change.

        Raises:
            ValidationError: If the value is not an integer within bounds.
        """
        self.update(operational={"profile_refresh_batch_size": value}, updated_by_id=updated_by_id)

    def get_category_auto_threshold(self) -> int:
        """Return the fill level at which a fresh Discord category is auto-provisioned.

        Returns:
            The stored threshold, or :data:`DISCORD_CATEGORY_AUTO_THRESHOLD_DEFAULT`
            when unset or invalid.
        """
        return self._get_positive_int(
            CATEGORY_AUTO_THRESHOLD_KEY, DISCORD_CATEGORY_AUTO_THRESHOLD_DEFAULT
        )

    def set_category_auto_threshold(
        self, value: int | str, updated_by_id: str | None = None
    ) -> None:
        """Set the fill level at which a fresh Discord category is auto-provisioned.

        Args:
            value: Channel count (1..:data:`DISCORD_CATEGORY_CHANNEL_LIMIT`).
            updated_by_id: Discord ID of the admin performing the change.

        Raises:
            ValidationError: If the value is not an integer within bounds.
        """
        self.update_category_settings(auto_threshold=value, updated_by_id=updated_by_id)

    def update_category_settings(
        self,
        auto_threshold: int | str | None = None,
        name_templates: dict[str, str] | None = None,
        updated_by_id: str | None = None,
    ) -> None:
        """Set the category threshold and/or name templates in one transaction.

        Args:
            auto_threshold: Channel count (1..:data:`DISCORD_CATEGORY_CHANNEL_LIMIT`),
                None to keep the current one.
            name_templates: Game types and their new template, None or empty to keep
                the current ones (a type left out keeps its own).
            updated_by_id: Discord ID of the admin performing the change.

        Raises:
            ValidationError: If any value is invalid (nothing is then stored).
        """
        values = {}
        if auto_threshold is not None:
            values[CATEGORY_AUTO_THRESHOLD_KEY] = self._clean_bounded_int(
                auto_threshold, DISCORD_CATEGORY_CHANNEL_LIMIT, "category_auto_threshold"
            )
        if name_templates:
            cleaned = self._clean_name_templates(
                {**self.get_category_name_templates(), **name_templates}
            )
            values[CATEGORY_NAME_TEMPLATES_KEY] = json.dumps(cleaned)
        for key, value in values.items():
            self.repo.upsert(key, value, updated_by_id)
        db.session.commit()
        self._invalidate()
        logger.info(f"Category settings updated ({', '.join(values)}) by user {updated_by_id}")

    def get_category_name_templates(self) -> dict[str, str]:
        """Return the per-type Discord category name templates.

        Stored overrides are merged over the code defaults, so any game type the
        admin has not customised keeps its default template.

        Returns:
            Mapping of game type to its name template (each containing ``{n}``).
        """
        stored: dict[str, str] = {}
        setting = self.repo.get_by_key(CATEGORY_NAME_TEMPLATES_KEY)
        if setting and setting.value:
            try:
                data = json.loads(setting.value)
            except ValueError, TypeError:
                logger.warning(
                    "Stored category name templates are not valid JSON; using defaults."
                )
                data = {}
            if isinstance(data, dict):
                stored = {
                    str(key): str(value)
                    for key, value in data.items()
                    if key in CATEGORY_NAME_TEMPLATES and value
                }
        return {**CATEGORY_NAME_TEMPLATES, **stored}

    def set_category_name_templates(
        self, templates: dict[str, str], updated_by_id: str | None = None
    ) -> None:
        """Set the per-type Discord category name templates.

        Args:
            templates: Mapping of game type to a name template; each template must
                contain the ``{n}`` sequence placeholder.
            updated_by_id: Discord ID of the admin performing the change.

        Raises:
            ValidationError: If a game type is unknown, or a template is empty,
                misses the ``{n}`` placeholder or holds any other one.
        """
        self.update_category_settings(name_templates=templates, updated_by_id=updated_by_id)

    @staticmethod
    def _clean_name_templates(templates: dict[str, str]) -> dict[str, str]:
        """Validate category name templates.

        Args:
            templates: Mapping of game type to a name template.

        Returns:
            The templates to store.

        Raises:
            ValidationError: If a game type is unknown, or a template is empty,
                misses the ``{n}`` placeholder or holds any other one.
        """
        cleaned: dict[str, str] = {}
        for game_type, template in templates.items():
            if game_type not in CATEGORY_NAME_TEMPLATES:
                raise ValidationError(f"Unknown game type '{game_type}'.", field="type")
            template = (template or "").strip()
            if not template:
                raise ValidationError("A category name template is required.", field=game_type)
            if "{n}" not in template:
                raise ValidationError("A category name template needs {n}.", field=game_type)
            if not _is_valid_template(template):
                raise ValidationError(
                    "A category name template takes no placeholder but {n}.", field=game_type
                )
            cleaned[game_type] = template
        return cleaned

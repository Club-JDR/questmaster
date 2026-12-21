"""User model and Discord profile helpers."""

import logging
import random
import re
from contextvars import ContextVar, Token
from enum import StrEnum

import requests
from sqlalchemy import orm
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.mutable import MutableDict

from config.constants import (
    AVATAR_BASE_URL,
    CACHE_USER_PROFILE_404_TIMEOUT,
    CACHE_USER_PROFILE_JITTER,
    CACHE_USER_PROFILE_TIMEOUT,
    DEFAULT_AVATAR,
    DISCORD_REQUEST_TIMEOUT,
    FORMER_MEMBER_ID,
    USER_PLACEHOLDER_NAME,
)
from core.bot import get_bot
from core.exceptions import DiscordAPIError, ValidationError
from core.extensions import cache, db
from core.models.base import SerializableMixin

logger = logging.getLogger(__name__)


class ProfileLookup(StrEnum):
    """How loading a User resolves its Discord profile (name, avatar)."""

    LIVE = "live"
    """Redis, then Discord on a miss (background jobs, CLI commands)."""
    CACHED = "cached"
    """Redis only; a miss keeps the stored name and the default avatar."""
    OFF = "off"
    """No lookup: the stored name and the default avatar."""


# Set per request by the apps (``core.web.app.set_request_profile_lookup``):
# a request never waits on Discord, the scheduler keeps Redis and names fresh.
_profile_lookup: ContextVar[ProfileLookup] = ContextVar(
    "user_profile_lookup", default=ProfileLookup.LIVE
)
# Users a CACHED lookup found missing from Redis, while collecting (one request).
_missing_profiles: ContextVar[set[str] | None] = ContextVar("missing_user_profiles", default=None)


def set_profile_lookup(mode: ProfileLookup) -> Token:
    """Choose how users loaded in the current context resolve their profile.

    Args:
        mode: The lookup mode, until ``restore_profile_lookups`` is called.

    Returns:
        Token to pass to ``restore_profile_lookups``.
    """
    return _profile_lookup.set(mode)


def restore_profile_lookups(token: Token) -> None:
    """Undo ``set_profile_lookup``.

    Args:
        token: Token returned by ``set_profile_lookup``.
    """
    _profile_lookup.reset(token)


def collect_missing_profiles() -> Token:
    """Start recording the users a CACHED lookup finds missing from Redis.

    Returns:
        Token to pass to ``take_missing_profiles``.
    """
    return _missing_profiles.set(set())


def take_missing_profiles(token: Token) -> set[str]:
    """Stop recording and return the users found missing since ``collect_missing_profiles``.

    Args:
        token: Token returned by ``collect_missing_profiles``.

    Returns:
        IDs of the users whose profile was missing from Redis.
    """
    missing = _missing_profiles.get() or set()
    _missing_profiles.reset(token)
    return missing


def _resolve_avatar_url(user: dict, user_id: str) -> str:
    """Resolve a Discord avatar URL, falling back to the default."""
    avatar_hash = user.get("avatar")
    if not avatar_hash:
        return DEFAULT_AVATAR
    potential_url = AVATAR_BASE_URL.format(user_id, avatar_hash)
    try:
        if requests.head(potential_url, timeout=DISCORD_REQUEST_TIMEOUT).status_code == 200:
            return potential_url
    except requests.RequestException:
        pass
    return DEFAULT_AVATAR


def get_user_profile(user_id, force_refresh=False):
    """Return parsed profile info (name and avatar URL), cached for 24h.

    Args:
        user_id: Discord user ID.
        force_refresh: If True, bypass cache and fetch from Discord.

    Returns:
        Dict with 'name' and 'avatar' keys.
    """
    cache_key = f"user_profile_{user_id}"

    if not force_refresh:
        cached = cache.get(cache_key)
        if cached:
            return cached

    bot = get_bot()
    try:
        user_data = bot.get_user(user_id)
        if not user_data or "user" not in user_data:
            raise ValueError(f"Invalid user data for {user_id}: {user_data}")

        user = user_data["user"]

        if user_data.get("nick"):
            name = user_data["nick"]
        else:
            name = user.get("global_name") or user.get("username") or USER_PLACEHOLDER_NAME

        avatar_url = _resolve_avatar_url(user, user_id)

        profile = {"name": name, "avatar": avatar_url, "username": user.get("username")}
        # Jittered, so profiles fetched together do not all expire together.
        timeout = CACHE_USER_PROFILE_TIMEOUT + random.randint(0, CACHE_USER_PROFILE_JITTER)
        cache.set(cache_key, profile, timeout=timeout)
        return profile

    except DiscordAPIError as e:
        logger.warning(f"[get_user_profile] Discord API error for user {user_id}: {e}")
        fallback = {
            "name": USER_PLACEHOLDER_NAME,
            "avatar": DEFAULT_AVATAR,
            "username": None,
            "raw": None,
            "error": True,
        }
        if e.member_gone:
            fallback["not_found"] = True
            cache.set(cache_key, fallback, timeout=CACHE_USER_PROFILE_404_TIMEOUT)
        return fallback

    except Exception as e:
        logger.warning(f"[get_user_profile] Failed for user {user_id}: {e}")
        return {
            "name": USER_PLACEHOLDER_NAME,
            "avatar": DEFAULT_AVATAR,
            "username": None,
            "raw": None,
            "error": True,
        }


def get_cached_user_profile(user_id: str) -> dict | None:
    """Return a user's profile from Redis, never calling Discord.

    Args:
        user_id: Discord user ID.

    Returns:
        The cached profile, possibly a cached failure (``error`` set, e.g. an
        unknown user), or None when nothing is cached.
    """
    return cache.get(f"user_profile_{user_id}") or None


def get_user_roles(user_id):
    """Return Discord roles for a user, cached for 5 minutes.

    Args:
        user_id: Discord user ID.

    Returns:
        List of role ID strings.
    """
    cache_key = f"user_roles_{user_id}"
    cached = cache.get(cache_key)
    if cached:
        return cached

    bot = get_bot()
    user_data = bot.get_user(user_id)
    roles = user_data.get("roles", [])
    cache.set(cache_key, roles, timeout=300)  # 5 minutes
    return roles


class User(db.Model, SerializableMixin):
    """Discord-authenticated user.

    Attributes:
        id: Discord user ID (17-21 digit string).
        name: Display name (nick or global_name), refreshed from Discord.
        username: Stable Discord username, used for slug generation.
        avatar_url: Last known Discord avatar URL, refreshed with the name.
        can_post_games: Whether the user may create/publish games (admin-toggled).
        saved_searches: The member's saved searches of the games list, in order:
            ``[{"id", "name", "query"}]`` (``query``: the list's URL query string).
            Not serialised (``/users/me/saved-searches/``).
        player_preferences: What the member likes to play, for the games list's
            ``?fit=``: ``{"ambiences": [...], "vtt_ids": [...], "availability":
            [{"weekday", "start", "end"}]}`` (systems: the player ``UserSystemInterest``
            rows). Not serialised (``/users/me/player-preferences/``).
        game_defaults: Per-user default values for the game creation form (e.g.
            description, complement), keyed by field name. Only whitelisted
            fields (see ``core.utils.game_form_defaults``) are honored when
            resolving form values; unknown keys are ignored, not errors.
        age_bracket: One of ``AGE_BRACKET_LABELS`` (None: unknown). Private, and not
            serialised: read through ``AgeBracketService`` only.
        age_bracket_set_at: When it was last given or confirmed.
        age_bracket_shown: Whether an adult shows it on their profile.
        helpline_channel_id: The « téléphone rouge » channel opened to them, if any.
        gender: One of ``GENDER_LABELS`` (None: not given). Like ``experience``, theirs
            alone unless shown, and not serialised: read through ``ProfileFactsService``.
        gender_shown: Whether their profile shows it.
        experience: Level of ``EXPERIENCE_LABELS`` (None: not given).
        experience_shown: Whether their profile shows it.
        admin_seen: Whether they held the admin role when their roles were last read (a
            login, a renewal, an admins' button on Discord). Not serialised.
        games_gm: Games where this user is the GM.
        trophies: User trophy associations.
    """

    __tablename__ = "user"

    # Whether the last ``refresh_roles()`` got an answer from Discord. False means
    # the role flags are unknown (all off), not that the member lost their roles.
    roles_known = False

    _exclude_fields = [
        "saved_searches",
        "player_preferences",
        "age_bracket",
        "age_bracket_set_at",
        "age_bracket_shown",
        "helpline_channel_id",
        "gender",
        "gender_shown",
        "experience",
        "experience_shown",
        "admin_seen",
    ]
    _relationship_fields = ["games_gm", "trophies"]

    id = db.Column(db.String(), primary_key=True)
    name = db.Column(db.String(), nullable=False, index=True)
    username = db.Column(db.String(), nullable=True)
    # Last known Discord avatar, shown when the profile is missing from Redis.
    # Read through ``avatar`` (resolved at load time).
    avatar_url = db.Column(db.String(), nullable=True)
    not_player_as_of = db.Column(db.DateTime, nullable=True)
    # Last login, session renewal or slash command; NULL: none since it is recorded (2.0).
    last_seen_at = db.Column(db.DateTime(timezone=True), nullable=True)
    can_post_games = db.Column(db.Boolean, nullable=False, default=True, server_default="true")
    game_defaults = db.Column(MutableDict.as_mutable(JSONB))
    # Guided-tour hints already shown to this user: {hint: True} (see ONBOARDING_HINTS).
    seen_hints = db.Column(MutableDict.as_mutable(JSONB))
    saved_searches = db.Column(JSONB)
    player_preferences = db.Column(JSONB)
    age_bracket = db.Column(db.String(8), nullable=True)
    age_bracket_set_at = db.Column(db.DateTime(timezone=True), nullable=True)
    age_bracket_shown = db.Column(
        db.Boolean, nullable=False, default=False, server_default="false"
    )
    helpline_channel_id = db.Column(db.String(), nullable=True)
    gender = db.Column(db.String(16), nullable=True)
    gender_shown = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    experience = db.Column(db.SmallInteger, nullable=True)
    experience_shown = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    # Whether they held the admin role when QuestMaster last saw their roles (a login, a
    # renewal, an admins' button on Discord): who the projects offer as admins.
    admin_seen = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    games_gm = db.relationship("Game", back_populates="gm")
    trophies = db.relationship("UserTrophy", back_populates="user", cascade="all, delete-orphan")

    def __init__(self, id, name=USER_PLACEHOLDER_NAME, username=None):
        if not re.fullmatch(r"\d{17,21}", id):
            raise ValidationError("Invalid Discord UID.", field="id", details={"value": id})
        self.id = id
        self.name = name
        self.username = username
        self.can_post_games = True

    @property
    def slug_name(self) -> str:
        """Return the stable name for slug generation.

        Uses the Discord username (stable, lowercase) when available,
        falling back to the display name.
        """
        return self.username or self.name

    @property
    def trophy_summary(self):
        """Return a list summarizing all trophies of the user."""
        summary = []
        for ut in self.trophies:
            summary.append(
                {
                    "name": ut.trophy.name,
                    "icon": ut.trophy.icon,
                    "quantity": ut.quantity,
                }
            )
        return summary

    @orm.reconstructor
    def init_on_load(self):
        """Initialize user data after loading from the database.

        Resolves the Discord profile as the current ``ProfileLookup`` mode
        says (see ``set_profile_lookup``); skipped without a Discord client.
        Without a usable profile, the stored name and avatar stay.
        """
        self.avatar = getattr(self, "avatar_url", None) or DEFAULT_AVATAR
        self.is_gm = False
        self.is_admin = False
        self.is_player = False
        self.permissions = set()

        mode = _profile_lookup.get()
        if get_bot() is None or mode is ProfileLookup.OFF or self.id == FORMER_MEMBER_ID:
            # No Discord client in this process (e.g. the public site without a
            # bot token), lookups turned off, or nobody to look up: keep the stored profile.
            self._keep_stored_profile()
            return

        try:
            if mode is ProfileLookup.CACHED:
                profile = self._cached_profile()
            else:
                profile = get_user_profile(self.id)
        except Exception:
            logger.warning(f"[init_on_load] Profile lookup failed for user {self.id}")
            self._keep_stored_profile()
            return
        if profile is None:
            self._keep_stored_profile()
            return
        self.name = profile["name"]
        self.avatar = profile["avatar"]
        if profile.get("username") and not self.username:
            self.username = profile["username"]

    def _cached_profile(self) -> dict | None:
        """Return the usable cached profile, recording a miss for an early refresh.

        A cached failure (unknown user) is not a miss: refreshing it again
        would only fail again. Inactive users are left to their own check.
        """
        profile = get_cached_user_profile(self.id)
        if profile is None:
            missing = _missing_profiles.get()
            if missing is not None and getattr(self, "not_player_as_of", None) is None:
                missing.add(self.id)
            return None
        if profile.get("error"):
            return None
        return profile

    def _keep_stored_profile(self) -> None:
        """Keep the stored name, a placeholder when there is none."""
        if not getattr(self, "name", None):
            self.name = USER_PLACEHOLDER_NAME

    def refresh_roles(self):
        """Refresh role info from Discord (cached for 5 minutes).

        Also resolves the user's granular RBAC permission set (admins
        implicitly hold every capability). When Discord cannot answer, every
        role is off and ``roles_known`` is False; a member who left the server
        (404 Unknown Member) has no role, and that is known. Any other 404
        (Unknown Guild) is a failure to answer.
        """
        from core.services.permission import PermissionService
        from core.services.setting import SettingsService

        settings = SettingsService()
        try:
            roles = get_user_roles(self.id)
            self.is_gm = settings.get("DISCORD_GM_ROLE_ID") in roles
            self.is_admin = settings.get("DISCORD_ADMIN_ROLE_ID") in roles
            self.is_player = settings.get("DISCORD_PLAYER_ROLE_ID") in roles
            self.roles_known = True
            self.admin_seen = self.is_admin
        except Exception as exc:
            self.roles_known = isinstance(exc, DiscordAPIError) and exc.member_gone
            if self.roles_known:  # gone from the server
                self.admin_seen = False
            if not self.roles_known:
                logger.warning(f"[refresh_roles] Role lookup failed for user {self.id}: {exc}")
            self.is_gm = False
            self.is_admin = False
            self.is_player = False
            roles = []

        try:
            self.permissions = PermissionService().resolve_for(self.id, roles, self.is_admin)
        except Exception:
            from core.permissions import PERMISSION_KEYS

            self.permissions = set(PERMISSION_KEYS) if self.is_admin else set()

    def has_permission(self, key: str) -> bool:
        """Return whether the user holds a capability (admins hold all).

        Args:
            key: Permission key to check.

        Returns:
            True if the user is an admin or has been granted the capability.
        """
        return self.is_admin or key in getattr(self, "permissions", set())

    def _serialize_relationship(self, rel_value):
        """Helper to serialize a relationship value (single object or list)."""
        if rel_value is None:
            return None
        if isinstance(rel_value, list):
            return [
                item.to_dict() if hasattr(item, "to_dict") else str(item) for item in rel_value
            ]
        if hasattr(rel_value, "to_dict"):
            return rel_value.to_dict()
        return str(rel_value)

    def _add_relationships_to_dict(self, data):
        """Add relationship data to the dictionary."""
        for rel_name in self._relationship_fields:
            rel_value = getattr(self, rel_name, None)
            data[rel_name] = self._serialize_relationship(rel_value)

    def to_public_dict(self) -> dict:
        """Serialize what anyone may see of a user (public pages such as the leaderboard).

        Returns:
            Dict with ``id``, ``name`` and ``avatar`` only (no username, roles or permissions).
        """
        return {
            "id": self.id,
            "name": self.name,
            "avatar": getattr(self, "avatar", DEFAULT_AVATAR),
        }

    def to_dict(self, include_relationships=False):
        """Serialize the User instance into a Python dict.

        Includes dynamic attributes (avatar, roles) not stored in the database.
        """
        data = {
            "id": self.id,
            "name": self.name,
            "username": self.username,
            "not_player_as_of": (
                self.not_player_as_of.isoformat() if self.not_player_as_of else None
            ),
            "can_post_games": getattr(self, "can_post_games", True),
            "avatar": getattr(self, "avatar", DEFAULT_AVATAR),
            "is_gm": getattr(self, "is_gm", False),
            "is_admin": getattr(self, "is_admin", False),
            "is_player": getattr(self, "is_player", False),
            "permissions": sorted(getattr(self, "permissions", set())),
        }

        if include_relationships:
            self._add_relationships_to_dict(data)

        return data

    def update_from_dict(self, data: dict):
        """Update the user from a dictionary of fields."""
        for field in ["name", "username", "not_player_as_of", "can_post_games"]:
            if field in data:
                setattr(self, field, data[field])

    def __repr__(self):
        return f"{self.name} <{self.id}>"

    def __eq__(self, other):
        if not isinstance(other, User):
            return NotImplemented
        return self.id == other.id

    def __hash__(self):
        return hash(self.id)

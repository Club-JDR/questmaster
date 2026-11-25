"""API authentication service: Discord login and rotating refresh tokens.

The API's browser sessions: the browser
logs in through Discord server-side (authorization code flow), then holds a
short-lived JWT access token in memory and an opaque refresh token in an
``HttpOnly`` cookie. This service owns the refresh tokens:

* stored hashed (SHA-256), never in clear;
* single use: each refresh rotates the token within its *family* (one family
  per Discord login);
* reuse detection: presenting an already-rotated token again revokes the whole
  family, since a stolen copy is being replayed (or the legitimate one was).
  Within ``API_REFRESH_REUSE_GRACE`` of the rotation it is a benign repeat
  instead (two tabs refreshing at once, or a page reloaded before the answer
  arrived) and gets a successor of its own;
* revoked on logout and when the user no longer holds the Discord player role
  (left the server, banned), checked on every refresh. When Discord cannot say,
  the session goes on without any role until it can;
* admin view-as: an admin may open a session *as* another member (the family
  records the admin as ``impersonator_id``), replacing their own; stopping it
  opens a new session of their own. While it lasts, every refresh checks the
  admin is still an admin (and a player) instead of the member.

JWT minting and the cookies themselves are HTTP concerns and stay in ``qm/api``.
"""

import hashlib
import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime

from config.constants import (
    API_REFRESH_REUSE_GRACE,
    API_REFRESH_TOKEN_LIFETIME,
    API_REFRESH_TOKEN_RETENTION,
    USER_PLACEHOLDER_NAME,
)
from core.client import discord_oauth
from core.client.discord_oauth import DiscordOAuthConfig
from core.exceptions import DiscordAPIError, UnauthorizedError, ValidationError
from core.extensions import db
from core.models import ApiRefreshToken, User
from core.repositories.api_refresh_token import ApiRefreshTokenRepository
from core.services.user import UserService
from core.utils.logger import sanitize_log_value
from core.utils.timezone import now_utc

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IssuedRefreshToken:
    """A freshly issued refresh token: the raw value goes to the cookie only.

    Attributes:
        token: Raw opaque token (never stored).
        expires_at: Expiry, also the cookie's lifetime.
        family_id: The login session the token belongs to (kept by rotations).
        impersonator_id: The admin viewing the site as the token's user, if any.
    """

    token: str
    expires_at: datetime
    family_id: str
    impersonator_id: str | None = None


def hash_token(raw: str) -> str:
    """Hash a raw refresh token for storage and lookup.

    A plain SHA-256 (no salt, no stretching) is enough: the token is 256 bits of
    randomness, not a guessable secret.

    Args:
        raw: The raw token.

    Returns:
        Hex SHA-256 digest.
    """
    return hashlib.sha256(raw.encode()).hexdigest()


class ApiAuthService:
    """Discord login and refresh-token lifecycle of the API's browser sessions."""

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}>"

    def __init__(self, repository=None, user_service=None):
        self.repo = repository or ApiRefreshTokenRepository()
        self.user_service = user_service or UserService()

    # ------------------------------------------------------------------
    # Login
    # ------------------------------------------------------------------

    @staticmethod
    def discord_authorize_url(config: DiscordOAuthConfig, state: str) -> str:
        """URL of Discord's consent page for a new login.

        Args:
            config: Discord application credentials (API callback URL).
            state: Anti-CSRF value the callback must echo back.

        Returns:
            The absolute Discord authorize URL.
        """
        return discord_oauth.build_authorize_url(config, state)

    def login_with_discord_code(
        self, config: DiscordOAuthConfig, code: str
    ) -> tuple[User, IssuedRefreshToken]:
        """Finish a Discord login: exchange the code, then open a session.

        Args:
            config: Discord application credentials (same callback URL as the
                authorize step).
            code: The authorization code passed to the callback.

        Returns:
            Tuple of (user, refresh token of the new session).

        Raises:
            ValidationError: If Discord rejects the code.
            UnauthorizedError: If the user is not a player of the Discord server.
            DiscordAPIError: If Discord cannot be reached.
        """
        discord_token = discord_oauth.exchange_code(config, code)
        return self.open_session(discord_oauth.fetch_current_user(discord_token))

    def user_from_discord_token(self, discord_access_token: str) -> User:
        """Resolve (and upsert) the user of a Discord access token, roles refreshed.

        Used by the non-browser ``/auth/token/`` exchange, which opens no
        refresh-token session. Same gate as every login: players only.

        Args:
            discord_access_token: OAuth2 access token obtained by the client.

        Returns:
            The user, with live roles.

        Raises:
            ValidationError: If Discord rejects the token.
            UnauthorizedError: If the user is not a player of the Discord server.
            DiscordAPIError: If Discord cannot be reached.
        """
        discord_user = discord_oauth.fetch_current_user(discord_access_token)
        user = self._upsert_user(discord_user)
        self._ensure_player(user, discord_user)
        self.user_service.record_activity(user)
        db.session.commit()
        return user

    def open_session(self, discord_user: dict) -> tuple[User, IssuedRefreshToken]:
        """Open a browser session (new refresh-token family) for a Discord user.

        Only players of the Discord server may log in.

        Args:
            discord_user: Discord user object (``/users/@me``).

        Returns:
            Tuple of (user, refresh token of the new session).

        Raises:
            UnauthorizedError: If the user is not a player of the Discord server.
            DiscordAPIError: If Discord cannot say whether they are.
        """
        user = self._upsert_user(discord_user)
        self._ensure_player(user, discord_user)
        return user, self.open_session_for(user)

    def open_session_for(self, user: User) -> IssuedRefreshToken:
        """Open a browser session for a user the caller already authenticated.

        Callers must have checked ``user.is_player``.

        Args:
            user: The logged-in user.

        Returns:
            Refresh token of the new session (new family).
        """
        self.user_service.record_activity(user)
        issued = self._issue(user.id, uuid.uuid4().hex)
        db.session.commit()
        logger.info(f"API session opened for user {sanitize_log_value(user.id)}")
        return issued

    @staticmethod
    def _ensure_roles_known(user: User) -> None:
        """Refuse a decision on roles Discord could not give (nothing is revoked).

        Raises:
            DiscordAPIError: If the user's last role lookup failed.
        """
        if not user.roles_known:
            db.session.rollback()
            raise DiscordAPIError("Member roles are unavailable", status_code=503)

    @classmethod
    def _ensure_player(cls, user: User, discord_user: dict) -> None:
        """Only players of the club's Discord server may log in (as on the website).

        The refusal names the Discord account, as Discord itself describes it: the
        stored profile of someone who is not on the server is a placeholder.
        """
        cls._ensure_roles_known(user)
        if not user.is_player:
            raise UnauthorizedError(
                "User is not a player on the Discord server.",
                user_id=user.id,
                action="api_login",
                code="NOT_A_PLAYER",
                details={
                    "name": discord_user.get("global_name") or discord_user.get("username"),
                    "username": discord_user.get("username"),
                },
            )

    def _upsert_user(self, discord_user: dict) -> User:
        user, created = self.user_service.get_or_create(
            user_id=str(discord_user["id"]),
            name=discord_user.get("global_name")
            or discord_user.get("username", USER_PLACEHOLDER_NAME),
            username=discord_user.get("username"),
        )
        if not created:  # a new user's profile is loaded on creation
            self.user_service.sync_profile(user)
        user.refresh_roles()
        return user

    # ------------------------------------------------------------------
    # Refresh tokens
    # ------------------------------------------------------------------

    def _issue(
        self, user_id: str, family_id: str, impersonator_id: str | None = None
    ) -> IssuedRefreshToken:
        """Add a new token row to a family (no commit)."""
        raw = secrets.token_urlsafe(32)
        expires_at = now_utc() + API_REFRESH_TOKEN_LIFETIME
        self.repo.add(
            ApiRefreshToken(
                user_id=user_id,
                family_id=family_id,
                token_hash=hash_token(raw),
                expires_at=expires_at,
                impersonator_id=impersonator_id,
            )
        )
        return IssuedRefreshToken(
            token=raw, expires_at=expires_at, family_id=family_id, impersonator_id=impersonator_id
        )

    def rotate(self, raw: str) -> tuple[User, IssuedRefreshToken]:
        """Consume a refresh token and issue its successor in the same family.

        A token rotated less than ``API_REFRESH_REUSE_GRACE`` ago gets another
        successor: its first answer may never have reached the browser. The
        window runs from the first rotation.

        If Discord cannot give the member's roles, the session is renewed
        without any role (``user.roles_known`` is False).

        Args:
            raw: The raw token from the cookie.

        Returns:
            Tuple of (user with live roles, new refresh token).

        Raises:
            UnauthorizedError: With code ``INVALID_REFRESH_TOKEN`` (unknown,
                expired or revoked), ``REFRESH_TOKEN_REUSED`` (replayed: the
                family is revoked), ``NOT_A_PLAYER`` (lost the Discord player
                role: the family is revoked) or ``NOT_AN_ADMIN`` (view-as: the
                admin lost theirs, the family is revoked).
            DiscordAPIError: If Discord cannot give the roles of a view-as
                session's admin (the token is neither consumed nor revoked).
        """
        now = now_utc()
        row = self.repo.get_by_hash_for_update(hash_token(raw)) if raw else None

        if row is None or row.revoked_at is not None or row.expires_at <= now:
            db.session.rollback()
            raise UnauthorizedError(
                "Invalid refresh token.", action="refresh", code="INVALID_REFRESH_TOKEN"
            )

        if row.used_at is not None and now - row.used_at > API_REFRESH_REUSE_GRACE:
            self._revoke_family(row, now, reason="reuse of a rotated token")
            raise UnauthorizedError(
                "Refresh token reuse detected; session revoked.",
                user_id=row.user_id,
                action="refresh",
                code="REFRESH_TOKEN_REUSED",
            )

        user = self.user_service.get_by_id(row.user_id)
        user.refresh_roles()
        if row.impersonator_id is not None:
            self._check_impersonator(row, now)
        elif user.roles_known and not user.is_player:
            self._revoke_family(row, now, reason="no longer a player")
            raise UnauthorizedError(
                "User is not a player on the Discord server.",
                user_id=user.id,
                action="refresh",
                code="NOT_A_PLAYER",
            )

        row.used_at = row.used_at or now
        if row.impersonator_id is None:
            self.user_service.record_activity(user)
        issued = self._issue(user.id, row.family_id, row.impersonator_id)
        db.session.commit()
        return user, issued

    def _check_impersonator(self, row: ApiRefreshToken, now: datetime) -> None:
        """A view-as session lasts while its admin is still an admin and a player.

        Raises:
            UnauthorizedError: ``NOT_AN_ADMIN`` (the family is revoked) otherwise.
            DiscordAPIError: If Discord cannot say (nothing is revoked).
        """
        admin = self.user_service.get_by_id(row.impersonator_id)
        admin.refresh_roles()
        self._ensure_roles_known(admin)
        if not (admin.is_admin and admin.is_player):
            self._revoke_family(row, now, reason="the impersonating admin lost the admin role")
            raise UnauthorizedError(
                "The impersonating admin is no longer an admin.",
                user_id=admin.id,
                action="refresh",
                code="NOT_AN_ADMIN",
            )

    # ------------------------------------------------------------------
    # Admin view-as
    # ------------------------------------------------------------------

    def _current_row(self, raw: str | None, action: str) -> ApiRefreshToken:
        """The locked, current (unused, unrevoked, unexpired) token row of a cookie.

        Raises:
            UnauthorizedError: ``INVALID_REFRESH_TOKEN`` otherwise.
        """
        row = self.repo.get_by_hash_for_update(hash_token(raw)) if raw else None
        if (
            row is None
            or row.revoked_at is not None
            or row.used_at is not None
            or row.expires_at <= now_utc()
        ):
            db.session.rollback()
            raise UnauthorizedError(
                "Invalid refresh token.", action=action, code="INVALID_REFRESH_TOKEN"
            )
        return row

    def start_impersonation(
        self, raw: str | None, admin_id: str, target_id: str
    ) -> tuple[User, IssuedRefreshToken]:
        """Replace an admin's session by a session as another member.

        Args:
            raw: The admin's refresh cookie.
            admin_id: The admin, as their access token says (must own the cookie).
            target_id: The member to view the site as.

        Returns:
            Tuple of (the member with live roles, refresh token of the new session).

        Raises:
            UnauthorizedError: ``INVALID_REFRESH_TOKEN`` if the cookie is not the
                admin's current session, ``NOT_AN_ADMIN`` if they are not an admin.
            ValidationError: ``ALREADY_IMPERSONATING`` inside a view-as session, or
                when the admin targets themselves.
            NotFoundError: If the member does not exist.
        """
        row = self._current_row(raw, "impersonate")
        if row.user_id != admin_id:
            db.session.rollback()
            raise UnauthorizedError(
                "Invalid refresh token.", action="impersonate", code="INVALID_REFRESH_TOKEN"
            )
        if row.impersonator_id is not None:
            db.session.rollback()
            raise ValidationError(
                "Already viewing the site as another user.",
                field="user_id",
                code="ALREADY_IMPERSONATING",
            )
        admin = self.user_service.get_by_id(admin_id)
        admin.refresh_roles()
        if not admin.is_admin:
            db.session.rollback()
            raise UnauthorizedError(
                "Only admins may view the site as another user.",
                user_id=admin_id,
                action="impersonate",
                code="NOT_AN_ADMIN",
            )
        target = self.user_service.validate_impersonation_target(admin_id, target_id)
        target.refresh_roles()
        self.repo.revoke_family(row.family_id, now_utc())
        issued = self._issue(target.id, uuid.uuid4().hex, admin_id)
        db.session.commit()
        logger.info(
            f"Admin {sanitize_log_value(admin_id)} started viewing the site as user "
            f"{sanitize_log_value(target.id)}"
        )
        return target, issued

    def stop_impersonation(self, raw: str | None) -> tuple[User, IssuedRefreshToken]:
        """End a view-as session and open a session of the admin's own.

        Args:
            raw: The view-as session's refresh cookie.

        Returns:
            Tuple of (the admin with live roles, refresh token of their new session).

        Raises:
            UnauthorizedError: ``INVALID_REFRESH_TOKEN`` if the cookie is not a
                current view-as session, ``NOT_A_PLAYER`` if the admin may no longer
                log in (the view-as session is revoked anyway).
            DiscordAPIError: If Discord cannot say whether they may (the view-as
                session is kept: stop it again later).
        """
        row = self._current_row(raw, "stop_impersonation")
        if row.impersonator_id is None:
            db.session.rollback()
            raise UnauthorizedError(
                "Not a view-as session.",
                action="stop_impersonation",
                code="INVALID_REFRESH_TOKEN",
            )
        admin = self.user_service.get_by_id(row.impersonator_id)
        admin.refresh_roles()
        self._ensure_roles_known(admin)
        self.repo.revoke_family(row.family_id, now_utc())
        logger.info(
            f"Admin {sanitize_log_value(admin.id)} stopped viewing the site as user "
            f"{sanitize_log_value(row.user_id)}"
        )
        if not admin.is_player:
            db.session.commit()
            raise UnauthorizedError(
                "User is not a player on the Discord server.",
                user_id=admin.id,
                action="stop_impersonation",
                code="NOT_A_PLAYER",
            )
        issued = self._issue(admin.id, uuid.uuid4().hex)
        db.session.commit()
        return admin, issued

    def _revoke_family(self, row: ApiRefreshToken, now: datetime, *, reason: str) -> None:
        """Revoke a token's whole family and commit."""
        self.repo.revoke_family(row.family_id, now)
        db.session.commit()
        logger.warning(
            f"API session {row.family_id} of user {sanitize_log_value(row.user_id)} "
            f"revoked: {reason}"
        )

    def revoke(self, raw: str | None) -> None:
        """Log out: revoke the session a refresh token belongs to.

        Unknown, expired or already revoked tokens are ignored (logout always
        succeeds).

        Args:
            raw: The raw token from the cookie, if any.
        """
        row = self.repo.get_by_hash_for_update(hash_token(raw)) if raw else None
        if row is None or row.revoked_at is not None:
            db.session.rollback()
            return
        self.repo.revoke_family(row.family_id, now_utc())
        db.session.commit()
        logger.info(f"API session {row.family_id} logged out")

    def revoke_all_for_user(self, user_id: str) -> int:
        """Revoke every API session of a user (all devices) and commit.

        Args:
            user_id: The user.

        Returns:
            Number of tokens revoked.
        """
        count = self.repo.revoke_for_user(user_id, now_utc())
        db.session.commit()
        logger.info(f"Revoked {count} API refresh token(s) of user {sanitize_log_value(user_id)}")
        return count

    def prune(self) -> int:
        """Delete tokens expired or revoked for longer than the retention window.

        Returns:
            Number of deleted rows.
        """
        deleted = self.repo.delete_stale(now_utc() - API_REFRESH_TOKEN_RETENTION)
        db.session.commit()
        return deleted

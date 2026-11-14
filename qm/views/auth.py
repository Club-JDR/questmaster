"""Authentication views and helpers for Discord OAuth2."""

import functools
import logging
from urllib.parse import urljoin, urlparse

import requests as http_requests
from flask import Blueprint, current_app, redirect, request, session, url_for

from config.constants import MSG_ADMIN_ACCESS_REQUIRED, SEARCH_GAMES_ROUTE
from core.exceptions import NotFoundError, UnauthorizedError
from core.extensions import oauth
from core.services.api_auth import ApiAuthService
from core.services.user import UserService
from core.web.refresh_cookie import clear_refresh_cookie, set_refresh_cookie

logger = logging.getLogger(__name__)

auth_bp = Blueprint("auth", __name__)

# Session key of the API session (refresh-token family) the Jinja login opened
# for the Vue front, so the Jinja logout can close it without seeing the cookie.
API_SESSION_KEY = "_api_refresh_family"


def session_fields(user) -> dict:
    """Build the session dict mirroring a user's identity and roles.

    Shared by ``who()`` (self-refresh on every request) and admin
    impersonation (swapping the session to another user's identity), so the
    two stay in sync — a role/permission newly considered here is picked up
    by both.

    Args:
        user: The user whose identity should populate the session. Must have
            already gone through ``refresh_roles()`` (or otherwise carry
            ``avatar``/``is_gm``/``is_admin``/``is_player``/``permissions``).

    Returns:
        Dict of session keys/values.
    """
    return {
        "user_id": user.id,
        "username": user.name,
        "avatar": user.avatar,
        "is_gm": user.is_gm,
        "is_admin": user.is_admin,
        "is_player": user.is_player,
        "can_post_games": user.can_post_games,
        "permissions": sorted(user.permissions),
    }


def who():
    """Initialize session with user information from Discord API.

    Raises:
        UnauthorizedError: If the session's user id no longer has a matching
            DB row (e.g. the account was deleted while the browser still held
            a valid session cookie). The stale session is cleared first, so
            the current request ends in a clean 403 instead of callers
            indexing a payload that's now missing its usual keys — and every
            following request is treated as logged-out rather than repeating
            this same error until the cookie expires.

    Returns:
        The session, refreshed from the current user's DB row and Discord profile.
    """
    if "user_id" in session:
        user_id = session["user_id"]
        try:
            user = UserService().get_by_id(str(user_id))
        except NotFoundError:
            session.clear()
            logger.info("Cleared session for deleted user %s", user_id)
            raise UnauthorizedError(
                "Session user no longer exists.", user_id=user_id, action="session"
            ) from None
        user.refresh_roles()
        session.update(session_fields(user))
    return session


def login_required(view):
    """View decorator that redirects to login if not authenticated."""

    @functools.wraps(view)
    def wrapped_view(**kwargs):
        if "user_id" not in session:
            return redirect(url_for("auth.login"))
        return view(**kwargs)

    return wrapped_view


def abort_if_not_gm(payload):
    """Raise UnauthorizedError if user is not GM.

    Args:
        payload: Auth payload dict (from ``who()``).

    Raises:
        UnauthorizedError: If the user isn't a GM.
    """
    if not payload["is_gm"]:
        raise UnauthorizedError("GM access required.", action="gm")


def admin_only(view):
    """View decorator restricting access to superuser admins.

    Used for admin sections that have no delegated capability (e.g. games,
    settings); delegated users that pass the blueprint guard via another
    capability are still rejected here.

    Args:
        view: The view function to protect.

    Returns:
        The wrapped view.
    """

    @functools.wraps(view)
    def wrapped_view(**kwargs):
        if "user_id" not in session:
            return redirect(url_for("auth.login"))
        if session.get("is_admin"):
            return view(**kwargs)
        raise UnauthorizedError(MSG_ADMIN_ACCESS_REQUIRED, action="admin")

    return wrapped_view


def has_permission(key: str) -> bool:
    """Whether the logged-in session holds an RBAC capability (admins hold all).

    Args:
        key: Permission key to check.

    Returns:
        True for an admin, or a user granted ``key``.
    """
    return bool(session.get("is_admin") or key in session.get("permissions", []))


def require_permission(key):
    """View decorator requiring a specific RBAC capability (admins bypass).

    Redirects anonymous users to login; raises ``UnauthorizedError`` for an
    authenticated user lacking the capability.

    Args:
        key: Permission key the view requires.

    Returns:
        The view decorator.
    """

    def decorator(view):
        @functools.wraps(view)
        def wrapped_view(**kwargs):
            if "user_id" not in session:
                return redirect(url_for("auth.login"))
            if has_permission(key):
                return view(**kwargs)
            raise UnauthorizedError(MSG_ADMIN_ACCESS_REQUIRED, action=key)

        return wrapped_view

    return decorator


@auth_bp.route("/login/", methods=["GET"])
def login():
    """Initiate Discord OAuth2 login flow."""
    session.permanent = True
    next_url = session.get("next_url") or request.referrer or url_for(SEARCH_GAMES_ROUTE)
    session["next_url"] = next_url
    redirect_uri = current_app.config["DISCORD_REDIRECT_URI"]
    return oauth.discord.authorize_redirect(redirect_uri)


@auth_bp.route("/logout/", methods=["GET"])
def logout():
    """Clear session and revoke Discord OAuth2 token.

    ``session.clear()`` also wipes ``impersonator_id``/``impersonator_username``
    when set: logging out while impersonating ends the session outright (the
    admin is logged out, same as it would be for the impersonated user), not
    a restore of the real admin's identity. Use "Return to my account"
    (``view_as.stop``) instead to keep the admin's own session alive.

    Also closes the Vue front's API session the login opened, and clears its
    refresh cookie.
    """
    token = session.get("_discord_token", {})
    access_token = token.get("access_token")
    api_family = session.get(API_SESSION_KEY)
    session.clear()
    if access_token:
        _revoke_discord_token(access_token)
    # The front's session too (opened by the same login, see ``callback``).
    ApiAuthService().revoke_session(api_family)
    response = redirect(url_for(SEARCH_GAMES_ROUTE))
    clear_refresh_cookie(response)
    return response


def _revoke_discord_token(access_token: str) -> None:
    """Revoke a Discord OAuth2 access token.

    Best-effort: failures are silently ignored so logout always succeeds.

    Args:
        access_token: The OAuth2 access token to revoke.
    """
    try:
        http_requests.post(
            "https://discord.com/api/oauth2/token/revoke",
            data={
                "token": access_token,
                "token_type_hint": "access_token",
                "client_id": current_app.config["DISCORD_CLIENT_ID"],
                "client_secret": current_app.config["DISCORD_CLIENT_SECRET"],
            },
            timeout=5,
        )
    except http_requests.RequestException:
        pass


def is_safe_url(target):
    """Check that the redirect target URL belongs to the same host.

    Args:
        target: URL string to validate.

    Returns:
        True if the URL is safe to redirect to.
    """
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc


@auth_bp.route("/callback/", methods=["GET"])
def callback():
    """Handle Discord OAuth2 callback and create user session.

    While the Jinja pages and the Vue front coexist, the same login also opens
    the front's API session (refresh cookie), so moving between a Jinja page
    and a migrated one never asks to log in again.
    """
    token = oauth.discord.authorize_access_token()
    issued = None
    if token:
        resp = oauth.discord.get("users/@me", token=token)
        resp.raise_for_status()
        discord_user = resp.json()
        uid = discord_user["id"]
        user, _ = UserService().get_or_create(str(uid))
        user.refresh_roles()
        if not user.is_player:
            raise UnauthorizedError(
                "User is not a player on the Discord server.",
                user_id=str(uid),
                action="login",
            )
        session.update(session_fields(user))
        session["_discord_token"] = dict(token)
        issued = ApiAuthService().open_session_for(user)
        session[API_SESSION_KEY] = issued.family_id
    redirect_url = session.pop("next_url", url_for(SEARCH_GAMES_ROUTE))
    if not is_safe_url(redirect_url):
        redirect_url = url_for(SEARCH_GAMES_ROUTE)
    response = redirect(redirect_url)
    if issued is not None:
        set_refresh_cookie(response, issued.token)
    return response

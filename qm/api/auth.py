"""JWT authentication for the QuestMaster API.

Provides token encode/decode, the auth decorators, and the auth endpoints:

* browser sessions (the frontend): ``GET /auth/discord/login/`` → Discord →
  ``GET /auth/discord/callback/`` sets the refresh-token cookie and redirects to
  the front, which then calls ``POST /auth/refresh/`` for an access token (kept
  in memory) whenever it needs one; ``POST /auth/logout/`` ends the session;
* admin view-as: ``POST /auth/view-as/<user_id>/`` replaces the admin's session
  by one as the member, ``POST /auth/view-as/stop/`` gives the admin theirs
  back. The access token of a view-as session names the admin in its ``act``
  claim (RFC 8693's actor), read by ``/users/me/`` and the logs.

The refresh cookie is ``HttpOnly``, ``SameSite=Strict`` and scoped to
``/api/v1/auth/`` (``core.web.refresh_cookie``). Its endpoints check the
``Origin`` header in place of a CSRF token (``SameSite`` alone does not help:
club-jdr.fr subdomains are the same site). Refresh-token rules live in
``core.services.api_auth``.
"""

import functools
import json
import logging
import secrets
from datetime import datetime, timezone
from urllib.parse import quote, urlencode

import jwt
from flask import Blueprint, current_app, g, jsonify, redirect, request
from itsdangerous import BadSignature, URLSafeTimedSerializer

from config.constants import (
    API_LOGIN_REFUSED_COOKIE_NAME,
    API_LOGIN_REFUSED_MAX_AGE_SECONDS,
    API_LOGIN_STATE_COOKIE_NAME,
    API_LOGIN_STATE_COOKIE_PATH,
    API_LOGIN_STATE_MAX_AGE_SECONDS,
)
from core.client.discord_oauth import DiscordOAuthConfig
from core.exceptions import DiscordAPIError, RateLimitedError, UnauthorizedError, ValidationError
from core.permissions import PERMISSION_KEYS
from core.services.api_auth import ApiAuthService
from core.services.rate_limit import AUTH_LIMIT, RateLimitService
from core.services.showcase import ShowcaseService
from core.services.user import UserService
from core.web.refresh_cookie import (
    clear_refresh_cookie,
    refresh_cookie_name,
    set_refresh_cookie,
)

logger = logging.getLogger(__name__)

auth_bp = Blueprint("api_auth", __name__, url_prefix="/auth")

auth_service = ApiAuthService()
rate_limits = RateLimitService()


# ---------------------------------------------------------------------------
# JWT helpers
# ---------------------------------------------------------------------------


def encode_token(payload: dict) -> str:
    """Encode a JWT token with the configured secret and algorithm.

    Args:
        payload: Claims to include in the token.

    Returns:
        Encoded JWT string.
    """
    return jwt.encode(
        payload,
        current_app.config["JWT_SECRET_KEY"],
        algorithm=current_app.config["JWT_ALGORITHM"],
    )


def decode_token(token: str) -> dict:
    """Decode and verify a JWT token.

    Args:
        token: Encoded JWT string.

    Returns:
        Decoded payload dictionary.

    Raises:
        UnauthorizedError: If token is invalid or expired.
    """
    try:
        return jwt.decode(
            token,
            current_app.config["JWT_SECRET_KEY"],
            algorithms=[current_app.config["JWT_ALGORITHM"]],
        )
    except jwt.ExpiredSignatureError:
        raise UnauthorizedError("Token has expired", action="decode_token")
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError(f"Invalid token: {exc}", action="decode_token")


def _mint_token(user, impersonator=None) -> dict:
    """Mint a JWT access token for the given user.

    Roles are included in the token for client-side convenience (e.g. UI
    decisions), but are **not** trusted for server-side authorization: views
    needing a role or ownership check load the user with live roles
    (``load_current_user()``).

    Args:
        user: User ORM instance (must have refresh_roles called beforehand).
        impersonator: The admin viewing the site as ``user`` (view-as), if any:
            named in the ``act`` claim.

    Returns:
        Dict with ``access_token`` and ``expires_in`` keys.
    """
    expires_delta = current_app.config["JWT_ACCESS_TOKEN_EXPIRES"]
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.id,
        "username": user.username,
        "is_gm": getattr(user, "is_gm", False),
        "is_admin": getattr(user, "is_admin", False),
        "is_player": getattr(user, "is_player", False),
        "iat": now,
        "exp": now + expires_delta,
    }
    if impersonator is not None:
        payload["act"] = {
            "sub": impersonator.id,
            "name": impersonator.name,
            "username": impersonator.username,
        }
    token = encode_token(payload)
    return {"access_token": token, "expires_in": int(expires_delta.total_seconds())}


# ---------------------------------------------------------------------------
# Decorators
# ---------------------------------------------------------------------------


#: Where ``load_current_user`` keeps the request's user (the request's own environ:
#: ``g`` can outlive a request, in tests).
_LOADED_USER_KEY = "questmaster.api_user"
#: Methods that change nothing: an access token is enough for them.
_READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _ensure_still_a_player() -> None:
    """Refuse a write by someone who lost the Discord player role since their token.

    The front then renews the session, which the API refuses too: the session ends.

    Raises:
        UnauthorizedError: ``PLAYER_ROLE_LOST``.
    """
    user = load_current_user()
    if user.roles_known and not user.is_player:
        raise UnauthorizedError(
            "User is no longer a player on the Discord server.",
            user_id=user.id,
            action="api_write",
            code="PLAYER_ROLE_LOST",
        )


def _authenticate_request(*, required: bool = True) -> None:
    """Authenticate the current request from its JWT Bearer token.

    The API is JWT-only: no session cookie is ever read, so its endpoints
    cannot be driven by a cookie-carrying cross-site (or same-site,
    cross-subdomain) request. Populates ``g.current_user`` with the
    JWT payload (``sub``, ``is_gm``, ``is_admin``, ``is_player``).

    A write (any method but ``GET``/``HEAD``/``OPTIONS``) also needs the
    Discord player role *now*: an access token outlives a lost role by up to
    its 15 minutes, reads may, writes may not. When Discord cannot say, the
    write goes on, as the session does (``ApiAuthService.rotate``).

    Args:
        required: If True, raise when no Bearer token is present.
            If False, set ``g.current_user`` to None instead.

    Raises:
        UnauthorizedError: If the token is invalid or expired, if *required*
            is True and no Bearer token is present, or ``PLAYER_ROLE_LOST``
            for a write by someone no longer a player.
    """
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        g.current_user = decode_token(auth_header[7:])
        if request.method not in _READ_METHODS:
            _ensure_still_a_player()
        return

    if required:
        raise UnauthorizedError("Missing or invalid Authorization header", action="api_auth")
    g.current_user = None


def api_login_required(fn):
    """Require a JWT Bearer token and populate ``g.current_user``.

    Raises:
        UnauthorizedError: If no valid token is present.
    """

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        _authenticate_request(required=True)
        return fn(*args, **kwargs)

    return wrapper


def api_login_optional(fn):
    """Populate ``g.current_user`` when credentials are present.

    Same as ``api_login_required`` but allows anonymous access:
    ``g.current_user`` is set to ``None`` when no Bearer token is sent.
    """

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        _authenticate_request(required=False)
        return fn(*args, **kwargs)

    return wrapper


def load_current_user():
    """Load the authenticated user with live (cache-backed) roles.

    Requires that ``g.current_user`` has already been populated by
    ``@api_login_required`` (or ``@api_login_optional``). Use this in view
    functions that need ownership or role checks (e.g. "GM or admin", "owner or
    admin"): ``refresh_roles()`` reads the 5-minute Discord role cache, so role
    changes are picked up even if the JWT carries stale claims.

    Loaded once per request: a write's player check and the endpoint share it.

    Returns:
        User ORM instance with up-to-date roles.

    Raises:
        UnauthorizedError: If the user no longer exists.
    """
    loaded = request.environ.get(_LOADED_USER_KEY)
    if loaded is not None and loaded.id == g.current_user["sub"]:
        return loaded
    user = UserService().get_by_id(g.current_user["sub"])
    user.refresh_roles()
    request.environ[_LOADED_USER_KEY] = user
    return user


def viewing_as() -> bool:
    """Whether an admin is viewing the site as the member of the token (``act`` claim).

    Returns:
        True in a view-as session.
    """
    return bool(g.current_user.get("act"))


def not_while_viewing_as(view):
    """Refuse a write in an admin's view-as session: it would read as the member's own.

    Placed under ``api_login_required``. The refusal is a 403 coded ``VIEWING_AS``.

    Args:
        view: The endpoint.

    Returns:
        The wrapped endpoint.
    """

    @functools.wraps(view)
    def wrapper(*args, **kwargs):
        if viewing_as():
            raise UnauthorizedError(
                "Not available while viewing the site as a member.",
                code="VIEWING_AS",
                action=view.__name__,
            )
        return view(*args, **kwargs)

    return wrapper


def api_permission_required(key: str):
    """Require a JWT whose user holds an RBAC capability (admins hold every one).

    The API twin of the admin's ``require_permission``: roles and grants are
    read live (``load_current_user()``), never from the token's claims. The
    loaded user is kept in ``g.api_user`` for endpoints that record who acted.

    Args:
        key: Permission key from ``core.permissions.PERMISSIONS``.

    Returns:
        The endpoint decorator.

    Raises:
        ValueError: At import time, if ``key`` is not in the catalog.
    """
    if key not in PERMISSION_KEYS:
        raise ValueError(f"Unknown permission key: {key}")

    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            _authenticate_request(required=True)
            user = load_current_user()
            if not user.has_permission(key):
                raise UnauthorizedError(
                    "Permission required.",
                    action=key,
                    code="PERMISSION_REQUIRED",
                    details={"permission": key},
                )
            g.api_user = user
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def api_any_permission_required(*keys: str):
    """Require a JWT whose user holds at least one of several RBAC capabilities.

    For a read several admin sections share (the media picker of the system,
    VTT and site forms): each section's holders may call it. Roles and grants
    are read live, as in ``api_permission_required``; the user is kept in
    ``g.api_user``.

    Args:
        *keys: Permission keys from ``core.permissions.PERMISSIONS``.

    Returns:
        The endpoint decorator.

    Raises:
        ValueError: At import time, if no key is given or one is not in the catalog.
    """
    unknown = [key for key in keys if key not in PERMISSION_KEYS]
    if not keys or unknown:
        raise ValueError(f"Unknown or missing permission keys: {unknown}")

    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            _authenticate_request(required=True)
            user = load_current_user()
            if not any(user.has_permission(key) for key in keys):
                raise UnauthorizedError(
                    "Permission required.",
                    action=keys[0],
                    code="PERMISSION_REQUIRED",
                    details={"permissions": list(keys)},
                )
            g.api_user = user
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def api_admin_required(fn):
    """Require a JWT whose user is an admin (live role), for sections no grant unlocks.

    The API twin of the admin's ``admin_only`` (settings, games admin). The
    loaded user is kept in ``g.api_user``.

    Raises:
        UnauthorizedError: If the user is not an admin (``ADMIN_REQUIRED``).
    """

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        _authenticate_request(required=True)
        user = load_current_user()
        if not user.is_admin:
            raise UnauthorizedError("Admin role required.", action="admin", code="ADMIN_REQUIRED")
        g.api_user = user
        return fn(*args, **kwargs)

    return wrapper


# ---------------------------------------------------------------------------
# Cookies, Origin check, login state
# ---------------------------------------------------------------------------


def _require_trusted_origin(action: str) -> None:
    """Refuse a cookie-authenticated call whose ``Origin`` is not QuestMaster's.

    Browsers send ``Origin`` on every ``POST``; its absence means a non-browser
    caller, which has no business with the refresh cookie either.

    Args:
        action: Endpoint name, for the error details.

    Raises:
        UnauthorizedError: If ``Origin`` is missing or not trusted.
    """
    origin = (request.headers.get("Origin") or "").rstrip("/")
    if origin not in current_app.config["API_TRUSTED_ORIGINS"]:
        raise UnauthorizedError("Untrusted or missing Origin.", action=action, code="BAD_ORIGIN")


def _login_state_serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="qm-api-discord-login")


def _safe_next(target: str | None) -> str:
    """Keep a post-login redirect target only if it is a local absolute path.

    Args:
        target: Requested target (``next`` query parameter).

    Returns:
        The target, or ``/`` when missing or pointing elsewhere.
    """
    if not target or not target.startswith("/") or target.startswith("//") or "\\" in target:
        return "/"
    # Browsers drop tabs and newlines: "/\t/host" would lead to "//host".
    if not target.isprintable():
        return "/"
    return target


def _with_auth_error(target: str, code: str) -> str:
    separator = "&" if "?" in target else "?"
    return f"{target}{separator}{urlencode({'auth_error': code})}"


def _set_login_refused_cookie(response, refusal: UnauthorizedError) -> None:
    """Tell the front which Discord account was refused, and where to join the server.

    A cookie the front reads, not a query parameter: a link must not be able to
    word the message, nor the account name end up in the access logs.

    Args:
        response: The callback's redirect.
        refusal: The ``NOT_A_PLAYER`` refusal.
    """
    content = {
        "name": refusal.details.get("name"),
        "username": refusal.details.get("username"),
        "discord_url": ShowcaseService().get_discord_url(),
    }
    response.set_cookie(
        API_LOGIN_REFUSED_COOKIE_NAME,
        quote(json.dumps(content, ensure_ascii=False), safe=""),
        max_age=API_LOGIN_REFUSED_MAX_AGE_SECONDS,
        path="/",
        secure=current_app.config["API_REFRESH_COOKIE_SECURE"],
        httponly=False,
        samesite="Lax",
    )


def _discord_oauth_config() -> DiscordOAuthConfig:
    return DiscordOAuthConfig(
        client_id=current_app.config["DISCORD_CLIENT_ID"],
        client_secret=current_app.config["DISCORD_CLIENT_SECRET"],
        redirect_uri=current_app.config["DISCORD_API_REDIRECT_URI"],
    )


def _token_response(user, impersonator=None):
    response = jsonify(_mint_token(user, impersonator))
    response.headers["Cache-Control"] = "no-store"
    return response


def _session_response(user, issued):
    """An access token for a (re)opened browser session, and its new refresh cookie."""
    impersonator = (
        UserService().get_by_id(issued.impersonator_id) if issued.impersonator_id else None
    )
    response = _token_response(user, impersonator)
    set_refresh_cookie(response, issued.token)
    return response


def _read_login_state() -> dict | None:
    """The signed ``{state, next}`` the login step left in its cookie, if valid."""
    cookie = request.cookies.get(API_LOGIN_STATE_COOKIE_NAME)
    if not cookie:
        return None
    try:
        data = _login_state_serializer().loads(cookie, max_age=API_LOGIN_STATE_MAX_AGE_SECONDS)
    except BadSignature:  # also covers SignatureExpired
        return None
    return data if isinstance(data, dict) else None


def _callback_error(login_state: dict | None) -> str | None:
    """Why the callback cannot proceed (``access_denied``, ``invalid_state``), if so."""
    if request.args.get("error"):
        return "access_denied"
    expected = str((login_state or {}).get("state", ""))
    received = request.args.get("state", "")
    if not expected or not secrets.compare_digest(
        expected.encode("utf-8", "surrogatepass"), received.encode("utf-8", "surrogatepass")
    ):
        return "invalid_state"
    if not request.args.get("code"):
        return "invalid_state"
    return None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@auth_bp.route("/discord/login/", methods=["GET"])
def discord_login():
    """Start a browser login: redirect to Discord's consent page.

    Query parameters:
        next: Local path to land on after login (default ``/``).

    Returns:
        Redirect to Discord, with a signed state cookie bound to this browser.
    """
    state = secrets.token_urlsafe(24)
    next_url = _safe_next(request.args.get("next"))
    signed = _login_state_serializer().dumps({"state": state, "next": next_url})
    response = redirect(auth_service.discord_authorize_url(_discord_oauth_config(), state))
    # Lax, not Strict: the callback is a top-level navigation coming from discord.com.
    response.set_cookie(
        API_LOGIN_STATE_COOKIE_NAME,
        signed,
        max_age=API_LOGIN_STATE_MAX_AGE_SECONDS,
        path=API_LOGIN_STATE_COOKIE_PATH,
        secure=current_app.config["API_REFRESH_COOKIE_SECURE"],
        httponly=True,
        samesite="Lax",
    )
    return response


@auth_bp.route("/discord/callback/", methods=["GET"])
def discord_callback():
    """Finish a browser login: Discord redirects here with ``code`` and ``state``.

    On success sets the refresh cookie and redirects to the ``next`` path given
    to the login step. On failure redirects there with ``?auth_error=<code>``
    (``access_denied``, ``invalid_state``, ``NOT_A_PLAYER``,
    ``DISCORD_CODE_REJECTED``, ``DISCORD_UNAVAILABLE``, ``RATE_LIMITED``), so the front can explain it;
    ``NOT_A_PLAYER`` also leaves a short-lived cookie naming the Discord account.

    Returns:
        Redirect to the front.
    """
    login_state = _read_login_state()
    next_url = _safe_next((login_state or {}).get("next"))
    error = _callback_error(login_state)

    issued = None
    refusal = None
    if error is None:
        try:
            rate_limits.hit_from_address(AUTH_LIMIT, request.remote_addr)
            _user, issued = auth_service.login_with_discord_code(
                _discord_oauth_config(), request.args["code"]
            )
        except (RateLimitedError, UnauthorizedError, ValidationError) as exc:
            logger.info("API Discord login refused: %s", exc.code)
            error = exc.code
            if error == "NOT_A_PLAYER":
                refusal = exc
        except DiscordAPIError as exc:
            logger.warning("API Discord login failed, Discord unavailable: %s", exc)
            error = "DISCORD_UNAVAILABLE"

    response = redirect(_with_auth_error(next_url, error) if error else next_url)
    response.delete_cookie(API_LOGIN_STATE_COOKIE_NAME, path=API_LOGIN_STATE_COOKIE_PATH)
    if refusal is not None:
        _set_login_refused_cookie(response, refusal)
    if issued is not None:
        set_refresh_cookie(response, issued.token)
    return response


@auth_bp.route("/refresh/", methods=["POST"])
def refresh_token():
    """Rotate the refresh cookie and return a new access token.

    Authenticated by the refresh cookie alone (no body, no Bearer). Repeating a
    call whose answer was lost works for a few seconds
    (``API_REFRESH_REUSE_GRACE``).

    Returns:
        JSON ``{"access_token": "<jwt>", "expires_in": <seconds>}`` and a new
        refresh cookie; or the refusal, with the cookie cleared.

    Raises:
        UnauthorizedError: If the Origin is not trusted.
    """
    _require_trusted_origin("refresh")
    try:
        user, issued = auth_service.rotate(request.cookies.get(refresh_cookie_name(), ""))
    except UnauthorizedError as exc:
        response = jsonify(exc.to_dict())
        response.status_code = exc.http_status
        clear_refresh_cookie(response)
        return response

    return _session_response(user, issued)


@auth_bp.route("/view-as/<user_id>/", methods=["POST"])
@api_admin_required
def start_view_as(user_id):
    """View the site as another member (admins only): their session replaces the admin's.

    Authenticated by the admin's access token *and* refresh cookie (the session
    being replaced). Everything done meanwhile is logged under the member with
    the admin as the actor.

    Args:
        user_id: The member's Discord id.

    Returns:
        JSON access token of the member's session (``act`` names the admin), and
        its refresh cookie.

    Raises:
        UnauthorizedError: If the Origin is not trusted, or the cookie is not the
            admin's current session.
        ValidationError: ``ALREADY_IMPERSONATING``, or the admin targets themselves.
        NotFoundError: If the member does not exist.
    """
    _require_trusted_origin("view_as")
    user, issued = auth_service.start_impersonation(
        request.cookies.get(refresh_cookie_name()), g.api_user.id, user_id
    )
    return _session_response(user, issued)


@auth_bp.route("/view-as/stop/", methods=["POST"])
def stop_view_as():
    """Stop viewing the site as a member: the admin gets a session of their own.

    Authenticated by the view-as session's refresh cookie alone (the member's
    access token carries no admin role).

    Returns:
        JSON access token of the admin's new session, and its refresh cookie.

    Raises:
        UnauthorizedError: If the Origin is not trusted, the cookie is not a
            current view-as session, or the admin may no longer log in.
    """
    _require_trusted_origin("view_as_stop")
    user, issued = auth_service.stop_impersonation(request.cookies.get(refresh_cookie_name()))
    return _session_response(user, issued)


@auth_bp.route("/logout/", methods=["POST"])
def logout():
    """End the browser session: revoke its refresh tokens and clear the cookie.

    Always succeeds (no cookie, or an unknown one, is fine). Access tokens
    already minted stay valid until they expire (15 minutes at most).

    Returns:
        Empty body, HTTP 204.

    Raises:
        UnauthorizedError: If the Origin is not trusted.
    """
    _require_trusted_origin("logout")
    auth_service.revoke(request.cookies.get(refresh_cookie_name()))
    response = current_app.response_class(status=204)
    clear_refresh_cookie(response)
    return response

"""The API refresh-token cookie, shared by the API auth endpoints and the Jinja login.

``HttpOnly``, ``SameSite=Strict`` and scoped to ``/api/v1/auth/``: only the
refresh/logout endpoints ever receive it. ``__Secure-`` prefixed when Secure.
Set by the API's Discord login callback and, while the Jinja pages and the Vue
front coexist, by the Jinja login too (one Discord login opens both sessions).
"""

from flask import Response, current_app

from config.constants import (
    API_REFRESH_COOKIE_NAME,
    API_REFRESH_COOKIE_PATH,
    API_REFRESH_TOKEN_LIFETIME,
)


def refresh_cookie_name() -> str:
    """Name of the refresh cookie (``__Secure-`` prefixed when the cookie is Secure).

    Returns:
        The cookie name.
    """
    if current_app.config["API_REFRESH_COOKIE_SECURE"]:
        return f"__Secure-{API_REFRESH_COOKIE_NAME}"
    return API_REFRESH_COOKIE_NAME


def set_refresh_cookie(response: Response, token: str) -> None:
    """Attach a refresh token to a response.

    Args:
        response: Response to set the cookie on.
        token: Raw refresh token (``IssuedRefreshToken.token``).
    """
    response.set_cookie(
        refresh_cookie_name(),
        token,
        max_age=int(API_REFRESH_TOKEN_LIFETIME.total_seconds()),
        path=API_REFRESH_COOKIE_PATH,
        secure=current_app.config["API_REFRESH_COOKIE_SECURE"],
        httponly=True,
        samesite="Strict",
    )


def clear_refresh_cookie(response: Response) -> None:
    """Remove the refresh cookie from the browser.

    Args:
        response: Response to clear the cookie on.
    """
    response.delete_cookie(
        refresh_cookie_name(),
        path=API_REFRESH_COOKIE_PATH,
        secure=current_app.config["API_REFRESH_COOKIE_SECURE"],
        httponly=True,
        samesite="Strict",
    )

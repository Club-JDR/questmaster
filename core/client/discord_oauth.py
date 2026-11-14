"""Discord OAuth2 client for the API's server-side login (authorization code flow).

The Jinja login goes through Authlib, which keeps its OAuth state in the Flask
session; the API never relies on that cookie, so its login talks to Discord's
OAuth2 endpoints directly. Called by ``ApiAuthService`` only.
"""

from dataclasses import dataclass
from urllib.parse import urlencode

import requests

from config.constants import DISCORD_API_BASE_URL
from core.exceptions import ValidationError

AUTHORIZE_URL = "https://discord.com/oauth2/authorize"
TOKEN_URL = f"{DISCORD_API_BASE_URL}/oauth2/token"
SCOPE = "identify"
TIMEOUT_SECONDS = 10


@dataclass(frozen=True)
class DiscordOAuthConfig:
    """The Discord application credentials of a login flow.

    Attributes:
        client_id: Discord application id.
        client_secret: Discord application secret.
        redirect_uri: Callback URL, registered in the Discord application.
    """

    client_id: str
    client_secret: str
    redirect_uri: str


def build_authorize_url(config: DiscordOAuthConfig, state: str) -> str:
    """Build the Discord consent URL the browser is redirected to.

    Args:
        config: Discord application credentials.
        state: Anti-CSRF value echoed back to the callback.

    Returns:
        The absolute authorize URL.
    """
    query = urlencode(
        {
            "client_id": config.client_id,
            "redirect_uri": config.redirect_uri,
            "response_type": "code",
            "scope": SCOPE,
            "state": state,
        }
    )
    return f"{AUTHORIZE_URL}?{query}"


def exchange_code(config: DiscordOAuthConfig, code: str) -> str:
    """Exchange an authorization code for a Discord access token.

    Args:
        config: Discord application credentials.
        code: The ``code`` Discord passed to the callback.

    Returns:
        The Discord OAuth2 access token.

    Raises:
        ValidationError: If Discord rejects the code (expired, reused, wrong redirect).
    """
    resp = requests.post(
        TOKEN_URL,
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": config.redirect_uri,
        },
        auth=(config.client_id, config.client_secret),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=TIMEOUT_SECONDS,
    )
    if resp.status_code != 200:
        raise ValidationError(
            "Discord rejected the authorization code",
            field="code",
            code="DISCORD_CODE_REJECTED",
            details={"discord_status": resp.status_code},
        )
    return resp.json()["access_token"]


def fetch_current_user(discord_access_token: str) -> dict:
    """Fetch the user a Discord OAuth2 access token belongs to.

    Args:
        discord_access_token: OAuth2 access token (``identify`` scope).

    Returns:
        Discord user object (id, username, global_name, avatar, ...).

    Raises:
        ValidationError: If the Discord API rejects the token.
    """
    resp = requests.get(
        f"{DISCORD_API_BASE_URL}/users/@me",
        headers={"Authorization": f"Bearer {discord_access_token}"},
        timeout=TIMEOUT_SECONDS,
    )
    if resp.status_code != 200:
        raise ValidationError(
            "Invalid Discord access token",
            field="discord_access_token",
            details={"discord_status": resp.status_code},
        )
    return resp.json()

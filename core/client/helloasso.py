"""HelloAsso API v5 client: client-credentials token and checkout intents.

Called by ``MembershipService`` only (mocked in tests). The access token is kept
in the given token store (the app's Redis cache) until shortly before it expires.
"""

from dataclasses import dataclass
from typing import Any, Protocol

import requests

from core.exceptions import PaymentProviderError

PRODUCTION_BASE_URL = "https://api.helloasso.com"
SANDBOX_BASE_URL = "https://api.helloasso-sandbox.com"
TIMEOUT_SECONDS = 10
TOKEN_CACHE_KEY = "helloasso:access_token"
#: Seconds taken off the token's lifetime, so a cached token is never used as it expires.
TOKEN_EXPIRY_MARGIN = 60


def _provider_errors(resp: requests.Response) -> list[dict]:
    """HelloAsso's ``{"errors": [{"code", "message"}]}`` of a refusal, or ``[]``."""
    try:
        errors = resp.json().get("errors")
    except ValueError, AttributeError:
        return []
    return [error for error in errors or [] if isinstance(error, dict)]


class TokenStore(Protocol):
    """Where the access token is kept between requests (the Flask-Caching API)."""

    def get(self, key: str) -> Any:
        """Return the stored value, or None."""

    def set(self, key: str, value: Any, timeout: int | None = None) -> Any:
        """Store a value for ``timeout`` seconds."""


@dataclass(frozen=True)
class HelloAssoConfig:
    """Credentials and organisation of the HelloAsso account.

    Attributes:
        client_id: API client id.
        client_secret: API client secret.
        organization_slug: The association's slug on HelloAsso.
        base_url: API root (production or sandbox).
    """

    client_id: str
    client_secret: str
    organization_slug: str
    base_url: str = SANDBOX_BASE_URL


@dataclass(frozen=True)
class CheckoutRequest:
    """What a checkout intent is created with.

    Attributes:
        amount_cents: Total to pay, in euro cents (the donation included).
        item_name: Label shown on HelloAsso's page.
        first_name: Payer's first name (prefilled).
        last_name: Payer's last name (prefilled).
        email: Payer's email address (prefilled).
        back_url: Where "back" leads.
        error_url: Where HelloAsso sends the payer after a technical error.
        return_url: Where HelloAsso sends the payer once done (paid or refused).
        metadata: Echoed back by HelloAsso on the intent and its order.
        contains_donation: Whether the total includes a donation (HelloAsso then
            issues a tax receipt for that part, when the association is eligible).
    """

    amount_cents: int
    item_name: str
    first_name: str
    last_name: str
    email: str
    back_url: str
    error_url: str
    return_url: str
    metadata: dict
    contains_donation: bool = False


class HelloAssoClient:
    """Minimal HelloAsso API client."""

    def __init__(self, config: HelloAssoConfig, token_store: TokenStore):
        self.config = config
        self.token_store = token_store

    def _send(self, method: str, url: str, **kwargs) -> dict:
        """Send a request, its failures as ``PaymentProviderError``.

        Args:
            method: HTTP method.
            url: Absolute URL.
            **kwargs: Passed to ``requests.request``.

        Returns:
            The decoded JSON answer.

        Raises:
            PaymentProviderError: If HelloAsso cannot be reached or answers an error.
        """
        try:
            resp = requests.request(method, url, timeout=TIMEOUT_SECONDS, **kwargs)
        except requests.RequestException as exc:
            raise PaymentProviderError(f"HelloAsso request failed: {exc}") from exc
        if resp.status_code >= 400:
            raise PaymentProviderError(
                f"HelloAsso answered {resp.status_code}",
                status_code=resp.status_code,
                provider_errors=_provider_errors(resp),
            )
        try:
            return resp.json()
        except ValueError as exc:
            raise PaymentProviderError("HelloAsso answered no JSON", resp.status_code) from exc

    def _token(self) -> str:
        """Return a valid access token, from the store or freshly requested.

        Raises:
            PaymentProviderError: If the token cannot be obtained.
        """
        cached = self.token_store.get(TOKEN_CACHE_KEY)
        if cached:
            return cached
        data = self._send(
            "POST",
            f"{self.config.base_url}/oauth2/token",
            data={
                "grant_type": "client_credentials",
                "client_id": self.config.client_id,
                "client_secret": self.config.client_secret,
            },
        )
        token = data.get("access_token")
        if not token:
            raise PaymentProviderError("HelloAsso gave no access token", status_code=502)
        lifetime = int(data.get("expires_in") or 1800) - TOKEN_EXPIRY_MARGIN
        self.token_store.set(TOKEN_CACHE_KEY, token, timeout=max(lifetime, 1))
        return token

    def _org_url(self, path: str) -> str:
        return f"{self.config.base_url}/v5/organizations/{self.config.organization_slug}{path}"

    def create_checkout_intent(self, request: CheckoutRequest) -> dict:
        """Create a checkout intent.

        Args:
            request: Amount, payer, return URLs and metadata.

        Returns:
            HelloAsso's answer: ``{"id": int, "redirectUrl": str}``.

        Raises:
            PaymentProviderError: If HelloAsso refuses or cannot be reached.
        """
        body = {
            "totalAmount": request.amount_cents,
            "initialAmount": request.amount_cents,
            "itemName": request.item_name,
            "backUrl": request.back_url,
            "errorUrl": request.error_url,
            "returnUrl": request.return_url,
            "containsDonation": request.contains_donation,
            "payer": {
                "firstName": request.first_name,
                "lastName": request.last_name,
                "email": request.email,
            },
            "metadata": request.metadata,
        }
        headers = {"Authorization": f"Bearer {self._token()}"}
        return self._send("POST", self._org_url("/checkout-intents"), json=body, headers=headers)

    def get_checkout_intent(self, checkout_intent_id: int) -> dict:
        """Read a checkout intent back (with its ``order`` once paid).

        Args:
            checkout_intent_id: HelloAsso's checkout intent id.

        Returns:
            The intent: ``id``, ``metadata`` and, once paid, ``order``.

        Raises:
            PaymentProviderError: If HelloAsso refuses or cannot be reached.
        """
        headers = {"Authorization": f"Bearer {self._token()}"}
        return self._send(
            "GET", self._org_url(f"/checkout-intents/{int(checkout_intent_id)}"), headers=headers
        )

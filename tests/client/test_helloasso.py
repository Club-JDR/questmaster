"""HelloAsso client: the token kept between requests, checkout intents, refusals with HelloAsso's codes."""

from unittest.mock import MagicMock, call, patch

import pytest
import requests

from core.client.helloasso import (
    TIMEOUT_SECONDS,
    TOKEN_CACHE_KEY,
    CheckoutRequest,
    HelloAssoClient,
    HelloAssoConfig,
)
from core.exceptions import PaymentProviderError


def _client(cached: str | None = "token") -> HelloAssoClient:
    store = MagicMock()
    store.get.return_value = cached
    config = HelloAssoConfig(
        client_id="id", client_secret="secret", organization_slug="club", base_url="https://ha"
    )
    return HelloAssoClient(config, store)


def _answer(status: int, body) -> MagicMock:
    resp = MagicMock(status_code=status)
    if isinstance(body, Exception):
        resp.json.side_effect = body
    else:
        resp.json.return_value = body
    return resp


@patch("core.client.helloasso.requests.request")
def test_a_refusal_keeps_helloassos_errors(request):
    errors = [{"code": "ArgumentInvalid", "message": "Le champ prénom est invalide"}]
    request.return_value = _answer(400, {"errors": errors})

    with pytest.raises(PaymentProviderError) as exc:
        _client().get_checkout_intent(1)

    assert exc.value.status_code == 400
    assert exc.value.provider_errors == errors
    # Never in what the API answers the browser.
    assert "errors" not in exc.value.details


@pytest.mark.parametrize("body", [ValueError("no json"), ["not", "a dict"], {"errors": None}])
@patch("core.client.helloasso.requests.request")
def test_a_refusal_without_errors_has_none(request, body):
    request.return_value = _answer(400, body)

    with pytest.raises(PaymentProviderError) as exc:
        _client().get_checkout_intent(1)

    assert exc.value.provider_errors == []


CHECKOUT = CheckoutRequest(
    amount_cents=2000,
    item_name="Adhésion 2027",
    first_name="Ada",
    last_name="Lovelace",
    email="ada@example.org",
    back_url="https://qm/adherer/",
    error_url="https://qm/adherer/erreur/",
    return_url="https://qm/adherer/retour/",
    metadata={"membership_id": 3},
    contains_donation=True,
)


@patch("core.client.helloasso.requests.request")
def test_a_checkout_intent_is_created_with_the_payer_prefilled(request):
    request.return_value = _answer(200, {"id": 7, "redirectUrl": "https://ha/pay/7"})

    answer = _client().create_checkout_intent(CHECKOUT)

    assert answer == {"id": 7, "redirectUrl": "https://ha/pay/7"}
    request.assert_called_once_with(
        "POST",
        "https://ha/v5/organizations/club/checkout-intents",
        timeout=TIMEOUT_SECONDS,
        json={
            "totalAmount": 2000,
            "initialAmount": 2000,
            "itemName": "Adhésion 2027",
            "backUrl": "https://qm/adherer/",
            "errorUrl": "https://qm/adherer/erreur/",
            "returnUrl": "https://qm/adherer/retour/",
            "containsDonation": True,
            "payer": {"firstName": "Ada", "lastName": "Lovelace", "email": "ada@example.org"},
            "metadata": {"membership_id": 3},
        },
        headers={"Authorization": "Bearer token"},
    )


@patch("core.client.helloasso.requests.request")
def test_a_checkout_intent_is_read_back_by_its_id(request):
    request.return_value = _answer(200, {"id": 7, "order": {"id": 99}})

    assert _client().get_checkout_intent("7") == {"id": 7, "order": {"id": 99}}
    assert request.call_args.args == ("GET", "https://ha/v5/organizations/club/checkout-intents/7")


@patch("core.client.helloasso.requests.request")
def test_a_token_is_requested_then_kept_until_shortly_before_it_expires(request):
    client = _client(cached=None)
    request.side_effect = [
        _answer(200, {"access_token": "fresh", "expires_in": 1800}),
        _answer(200, {"id": 7}),
    ]

    client.get_checkout_intent(7)

    assert request.call_args_list[0] == call(
        "POST",
        "https://ha/oauth2/token",
        timeout=TIMEOUT_SECONDS,
        data={"grant_type": "client_credentials", "client_id": "id", "client_secret": "secret"},
    )
    client.token_store.set.assert_called_once_with(TOKEN_CACHE_KEY, "fresh", timeout=1740)
    assert request.call_args_list[1].kwargs["headers"] == {"Authorization": "Bearer fresh"}


@pytest.mark.parametrize(("expires_in", "kept"), [(None, 1740), (30, 1)])
@patch("core.client.helloasso.requests.request")
def test_a_token_without_a_lifetime_or_a_short_one_is_still_kept(request, expires_in, kept):
    client = _client(cached=None)
    request.side_effect = [
        _answer(200, {"access_token": "fresh", "expires_in": expires_in}),
        _answer(200, {"id": 7}),
    ]

    client.get_checkout_intent(7)

    client.token_store.set.assert_called_once_with(TOKEN_CACHE_KEY, "fresh", timeout=kept)


@patch("core.client.helloasso.requests.request")
def test_no_token_given_is_a_provider_error(request):
    request.return_value = _answer(200, {"token_type": "bearer"})

    with pytest.raises(PaymentProviderError) as exc:
        _client(cached=None).get_checkout_intent(7)

    assert exc.value.status_code == 502
    assert request.call_count == 1


@patch("core.client.helloasso.requests.request")
def test_helloasso_out_of_reach_is_a_provider_error(request):
    request.side_effect = requests.ConnectionError("no route")

    with pytest.raises(PaymentProviderError, match="no route"):
        _client().get_checkout_intent(7)


@patch("core.client.helloasso.requests.request")
def test_a_success_without_json_is_a_provider_error(request):
    request.return_value = _answer(200, ValueError("html"))

    with pytest.raises(PaymentProviderError, match="no JSON"):
        _client().get_checkout_intent(7)

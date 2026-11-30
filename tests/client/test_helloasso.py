"""HelloAsso client: refusals keep HelloAsso's own error codes for the service."""

from unittest.mock import MagicMock, patch

import pytest

from core.client.helloasso import HelloAssoClient, HelloAssoConfig
from core.exceptions import PaymentProviderError


def _client() -> HelloAssoClient:
    store = MagicMock()
    store.get.return_value = "token"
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

"""Tests for logging filters (secret redaction and context enrichment)."""

import logging
import sys

from flask import g

from core.logging_config.filters import REDACTED, ContextFilter, SecretRedactionFilter
from core.logging_config.formatters import CustomJsonFormatter


def _record(msg, args=None, level=logging.INFO):
    return logging.LogRecord(
        name="tests.filters",
        level=level,
        pathname=__file__,
        lineno=1,
        msg=msg,
        args=args,
        exc_info=None,
    )


# -- SecretRedactionFilter -----------------------------------------------------


def test_redacts_known_env_secret(monkeypatch):
    secret = "super-secret-bot-token-12345"
    monkeypatch.setenv("DISCORD_BOT_TOKEN", secret)
    record = _record(f"Discord call failed with token {secret} attached")

    assert SecretRedactionFilter().filter(record) is True
    assert secret not in record.getMessage()
    assert REDACTED in record.getMessage()


def test_ignores_very_short_env_values(monkeypatch):
    """Tiny values are skipped so common substrings are not mass-redacted."""
    monkeypatch.setenv("POSTGRES_PASSWORD", "abc")
    record = _record("abcdef is a prefix of the alphabet")

    SecretRedactionFilter().filter(record)
    assert record.getMessage() == "abcdef is a prefix of the alphabet"


def test_redacts_bearer_tokens():
    record = _record("401 when retrying with Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig attached")

    SecretRedactionFilter().filter(record)
    assert "eyJhbGciOiJIUzI1NiJ9" not in record.getMessage()
    assert f"Bearer {REDACTED}" in record.getMessage()


def test_redacts_key_value_credentials():
    record = _record("retrying with password=hunter2secret and api_key: sk-123456")

    SecretRedactionFilter().filter(record)
    message = record.getMessage()
    assert "hunter2secret" not in message
    assert "sk-123456" not in message
    assert message.count(REDACTED) == 2


def test_interpolates_args_and_clears_them(monkeypatch):
    secret = "another-secret-value-6789"
    monkeypatch.setenv("DISCORD_CLIENT_SECRET", secret)
    record = _record("client secret is %s", args=(secret,))

    SecretRedactionFilter().filter(record)
    assert record.args is None
    assert secret not in record.getMessage()
    # Re-reading the message (as each handler does) stays redacted.
    assert secret not in record.getMessage()


def test_redacts_the_traceback(monkeypatch):
    secret = "a-secret-in-an-exception-1234"
    monkeypatch.setenv("DISCORD_BOT_TOKEN", secret)
    record = _record("it failed")
    try:
        raise RuntimeError(f"Bot {secret}")
    except RuntimeError:
        record.exc_info = sys.exc_info()

    SecretRedactionFilter().filter(record)
    for text in (
        logging.Formatter().format(record),
        CustomJsonFormatter().format(record),
        record.exc_text,
    ):
        assert secret not in text
        assert "RuntimeError" in text


# -- ContextFilter -------------------------------------------------------------


def test_context_fields_default_to_none_outside_request():
    record = _record("startup message")

    assert ContextFilter().filter(record) is True
    assert record.trace_id is None
    assert record.user_id is None
    assert record.username is None
    assert record.endpoint is None
    assert record.impersonator_id is None
    assert record.impersonator_username is None


def test_context_fields_populated_inside_request(test_app):
    with test_app.test_request_context("/api/v1/health/"):
        g.trace_id = "trace-1234"
        record = _record("inside a request")
        ContextFilter().filter(record)

    assert record.trace_id == "trace-1234"
    assert record.user_id is None
    assert record.endpoint is not None
    assert record.impersonator_id is None
    assert record.impersonator_username is None


def test_context_fields_come_from_the_access_token(test_app):
    """A request is attributed to its token's subject."""
    with test_app.test_request_context("/api/v1/stats/"):
        g.current_user = {"sub": "42", "username": "member"}
        record = _record("API action")
        ContextFilter().filter(record)

    assert (record.user_id, record.username) == ("42", "member")
    assert record.impersonator_id is None


def test_context_fields_carry_impersonator_while_view_as(test_app):
    """While an admin views the site as another user, both identities are captured."""
    with test_app.test_request_context("/api/v1/stats/"):
        g.current_user = {
            "sub": "42",
            "username": "target_user",
            "act": {"sub": "1", "name": "Admin", "username": "real_admin"},
        }
        record = _record("action performed while impersonating")
        ContextFilter().filter(record)

    assert record.user_id == "42"
    assert record.username == "target_user"
    assert record.impersonator_id == "1"
    assert record.impersonator_username == "real_admin"

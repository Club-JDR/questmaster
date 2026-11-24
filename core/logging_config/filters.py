"""Logging filters: request-context enrichment and secret redaction."""

# Standard library imports
import logging
import os
import re
import traceback

# Third-party imports
from flask import g, has_request_context, request

#: Environment variables whose values must never appear in a log line.
SECRET_ENV_VARS = (
    "DISCORD_BOT_TOKEN",
    "DISCORD_CLIENT_SECRET",
    "JWT_SECRET_KEY",
    "FLASK_AUTH_SECRET",
    "SITE_PREVIEW_SECRET",
    "POSTGRES_PASSWORD",
    "DISCORD_ERROR_WEBHOOK_URL",
)

REDACTED = "[REDACTED]"

#: ``Authorization: Bearer <token>`` style credentials.
_BEARER_PATTERN = re.compile(r"(?i)\bBearer\s+[a-z0-9._~+/=-]{8,}")
#: ``token=…``, ``secret: …`` style key/value pairs.
_KEY_VALUE_PATTERN = re.compile(
    r"(?i)\b(token|secret|password|passwd|api_key|apikey|authorization)"
    r"(\s*[=:]\s*)([^\s&\"',;]+)"
)


class ContextFilter(logging.Filter):
    """Inject Flask request context fields onto every log record.

    Adds ``trace_id`` (from ``g``), ``user_id``/``username`` (who performed
    the action: the request's access token, if any) and ``endpoint`` (from the
    request) so formatters and the database handler can
    emit structured fields. Outside a request context the fields are set to
    ``None`` so format strings never raise.

    While an admin views the site as another user (admin "view-as"), the
    access token's subject is the *impersonated* user (so the app behaves
    exactly as it would for them) — without a separate signal, that would
    attribute every logged action to the target with no trace of the real
    actor. ``impersonator_id``/``impersonator_username`` carry the real
    admin's identity from the token's ``act`` claim, so the audit trail always
    shows both.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        """Attach request context attributes to the record.

        Args:
            record: Log record being processed.

        Returns:
            Always True (the record is never dropped).
        """
        record.trace_id = None
        record.user_id = None
        record.username = None
        record.endpoint = None
        record.impersonator_id = None
        record.impersonator_username = None
        if has_request_context():
            record.trace_id = getattr(g, "trace_id", None)
            record.endpoint = request.endpoint
            claims = g.get("current_user")
            if isinstance(claims, dict):
                actor = claims.get("act") or {}
                record.user_id = claims.get("sub")
                record.username = claims.get("username")
                record.impersonator_id = actor.get("sub")
                record.impersonator_username = actor.get("username")
        return True


class SecretRedactionFilter(logging.Filter):
    """Redact secrets from log messages and tracebacks before any handler emits them.

    Two redaction strategies are combined:

    * literal values of known secret environment variables (read once at
      construction time), and
    * regex patterns for bearer tokens and ``key=value`` credential pairs.

    The record's ``msg`` is rewritten to the redacted, fully interpolated
    message and ``args`` is cleared, so every downstream handler and
    formatter only ever sees redacted text.
    """

    def __init__(self):
        super().__init__()
        # Ignore very short values to avoid redacting unrelated substrings.
        self._secrets = [
            value
            for name in SECRET_ENV_VARS
            if (value := os.environ.get(name)) and len(value) >= 8
        ]

    def filter(self, record: logging.LogRecord) -> bool:
        """Rewrite the record message with all secrets redacted.

        Args:
            record: Log record being processed.

        Returns:
            Always True (the record is never dropped).
        """
        record.msg = self._redact(record.getMessage())
        record.args = None
        if record.exc_info and record.exc_info[0] is not None:
            # What the handlers write of the exception (logging's own cache of its text).
            trace = "".join(traceback.format_exception(*record.exc_info)).rstrip("\n")
            record.exc_text = self._redact(trace)
        return True

    def _redact(self, text: str) -> str:
        for secret in self._secrets:
            text = text.replace(secret, REDACTED)
        text = _BEARER_PATTERN.sub(f"Bearer {REDACTED}", text)
        return _KEY_VALUE_PATTERN.sub(rf"\1\2{REDACTED}", text)

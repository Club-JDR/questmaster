"""Tests for `config.settings`."""

import os
from pathlib import Path

import pytest

from config.settings import (
    REQUIRED_ENV_VARS,
    Settings,
    check_required_env_vars,
    secret_for,
)

LONG_ENOUGH = "x" * 32


class TestSecrets:
    """Signing secrets: long enough, and one key per use."""

    @pytest.mark.parametrize(
        "name", ["FLASK_AUTH_SECRET", "JWT_SECRET_KEY", "SITE_PREVIEW_SECRET"]
    )
    def test_a_short_secret_stops_the_start(self, monkeypatch, name):
        for required in REQUIRED_ENV_VARS:
            monkeypatch.setenv(required, LONG_ENOUGH)
        monkeypatch.setenv(name, "e2e-not-a-secret")

        with pytest.raises(RuntimeError, match=name):
            check_required_env_vars()

    def test_each_use_gets_its_own_key(self, monkeypatch):
        monkeypatch.setenv("FLASK_AUTH_SECRET", LONG_ENOUGH)
        monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
        monkeypatch.delenv("SITE_PREVIEW_SECRET", raising=False)

        jwt_key = secret_for("JWT_SECRET_KEY", "jwt")
        preview_key = secret_for("SITE_PREVIEW_SECRET", "site-preview")
        assert len({jwt_key, preview_key, LONG_ENOUGH}) == 3
        assert jwt_key == secret_for("JWT_SECRET_KEY", "jwt")

    def test_a_dedicated_secret_wins(self, monkeypatch):
        monkeypatch.setenv("JWT_SECRET_KEY", "y" * 40)
        assert secret_for("JWT_SECRET_KEY", "jwt") == "y" * 40

    def test_the_app_keys_are_not_the_session_secret(self):
        assert Settings.JWT_SECRET_KEY != Settings.SITE_PREVIEW_SECRET
        assert os.environ["FLASK_AUTH_SECRET"] not in (
            Settings.JWT_SECRET_KEY,
            Settings.SITE_PREVIEW_SECRET,
        )


class TestCheckRequiredEnvVars:
    """Startup should fail fast, naming any missing required variable."""

    def test_passes_when_all_required_vars_are_set(self, monkeypatch):
        for name in REQUIRED_ENV_VARS:
            monkeypatch.setenv(name, LONG_ENOUGH)

        check_required_env_vars()  # does not raise

    def test_raises_with_missing_var_name_when_unset(self, monkeypatch):
        for name in REQUIRED_ENV_VARS:
            monkeypatch.setenv(name, LONG_ENOUGH)
        monkeypatch.delenv("FLASK_AUTH_SECRET", raising=False)

        with pytest.raises(RuntimeError, match="FLASK_AUTH_SECRET"):
            check_required_env_vars()

    def test_raises_with_missing_var_name_when_empty(self, monkeypatch):
        for name in REQUIRED_ENV_VARS:
            monkeypatch.setenv(name, LONG_ENOUGH)
        monkeypatch.setenv("POSTGRES_HOST", "")

        with pytest.raises(RuntimeError, match="POSTGRES_HOST"):
            check_required_env_vars()

    def test_lists_all_missing_vars_at_once(self, monkeypatch):
        for name in REQUIRED_ENV_VARS:
            monkeypatch.delenv(name, raising=False)

        with pytest.raises(RuntimeError) as exc_info:
            check_required_env_vars()

        for name in REQUIRED_ENV_VARS:
            assert name in str(exc_info.value)


class TestDeployEnvSpec:
    """`deploy/env.spec`, which `deploy/deploy.sh` checks the production .env against."""

    # Set by docker-compose.yml itself, never by the production .env.
    SET_BY_COMPOSE = {"POSTGRES_HOST", "REDIS_HOST", "MEDIA_ROOT", "TAG"}

    @staticmethod
    def required_in_spec() -> set[str]:
        spec = Path(__file__).resolve().parents[1] / "deploy" / "env.spec"
        rules = (line.split()[0] for line in spec.read_text().splitlines() if line.strip())
        return {rule for rule in rules if rule[0] not in "#?!"}

    def test_requires_what_the_app_requires(self):
        missing = set(REQUIRED_ENV_VARS) - self.SET_BY_COMPOSE - self.required_in_spec()

        assert not missing, f"add to deploy/env.spec: {sorted(missing)}"


class TestEngineOptions:
    """A pooled connection must be pinged/recycled, not trusted forever."""

    def test_pool_pre_ping_and_recycle_are_set(self):
        options = Settings.SQLALCHEMY_ENGINE_OPTIONS
        assert options["pool_pre_ping"] is True
        assert options["pool_recycle"] == 1800

    def test_pool_size_is_capped(self):
        """Each gunicorn worker/scheduler process gets its own pool, so this
        must be a small, explicit number rather than SQLAlchemy's default
        (5 + 10 overflow), which lets connection count scale with thread
        count instead of staying predictable."""
        options = Settings.SQLALCHEMY_ENGINE_OPTIONS
        assert options["pool_size"] == 3
        assert options["max_overflow"] == 2


class TestMaxContentLength:
    """An unbounded request body is a resource-exhaustion vector."""

    def test_max_content_length_is_set(self):
        assert Settings.MAX_CONTENT_LENGTH is not None
        assert Settings.MAX_CONTENT_LENGTH > 0

    def test_oversized_request_is_rejected(self, client, monkeypatch):
        from nacl.signing import SigningKey

        # Discord's interactions endpoint is public and reads the raw body.
        public_key = SigningKey.generate().verify_key.encode().hex()
        monkeypatch.setitem(client.application.config, "DISCORD_PUBLIC_KEY", public_key)
        oversized = b"x" * (Settings.MAX_CONTENT_LENGTH + 1)
        response = client.post(
            "/discord/interactions",
            data=oversized,
            content_type="application/json",
            headers={"X-Signature-Ed25519": "00" * 64, "X-Signature-Timestamp": "1"},
        )
        assert response.status_code == 413

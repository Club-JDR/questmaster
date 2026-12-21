"""Flask application settings loaded from environment variables."""

import hashlib
import hmac
import os
from datetime import timedelta

GAMES_PER_PAGE = 12

# Environment variables the app cannot safely start without. Without this
# check, a missing FLASK_AUTH_SECRET only surfaces on the first session write
# (deep inside Flask), and missing Postgres variables silently produce
# "postgresql+psycopg://None:None@None:5432/None" as the DB URI.
REQUIRED_ENV_VARS = (
    "FLASK_AUTH_SECRET",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_HOST",
    "POSTGRES_DB",
)


# Signing secrets: at least 32 characters (``secrets.token_urlsafe(64)`` gives 86).
SECRET_ENV_VARS = ("FLASK_AUTH_SECRET", "JWT_SECRET_KEY", "SITE_PREVIEW_SECRET")
SECRET_MIN_LENGTH = 32


def check_required_env_vars() -> None:
    """Fail fast if required environment variables are missing, or a secret is short.

    Raises:
        RuntimeError: If one or more variables in `REQUIRED_ENV_VARS` are
            unset or empty, naming each missing variable; or if a signing
            secret that is set is shorter than `SECRET_MIN_LENGTH`.
    """
    missing = [name for name in REQUIRED_ENV_VARS if not os.environ.get(name)]
    if missing:
        raise RuntimeError(
            "Missing required environment variable(s): "
            f"{', '.join(missing)}. Set them before starting the app."
        )
    short = [
        name
        for name in SECRET_ENV_VARS
        if os.environ.get(name) and len(os.environ[name]) < SECRET_MIN_LENGTH
    ]
    if short:
        raise RuntimeError(
            f"Secret(s) shorter than {SECRET_MIN_LENGTH} characters: {', '.join(short)}. "
            'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(64))"'
        )


def secret_for(name: str, purpose: str) -> str | None:
    """A signing secret: its own variable, else one derived from ``FLASK_AUTH_SECRET``.

    Deriving (HMAC-SHA256 of the purpose) keeps the keys apart with a single
    secret configured: a value signed for one use never verifies for another,
    and none of them is ``FLASK_AUTH_SECRET`` itself.

    Args:
        name: The dedicated environment variable (``JWT_SECRET_KEY``...).
        purpose: What the key signs, fixed per use.

    Returns:
        The secret, or None when neither variable is set.
    """
    if os.environ.get(name):
        return os.environ[name]
    base = os.environ.get("FLASK_AUTH_SECRET")
    if not base:
        return None
    return hmac.new(base.encode(), f"questmaster:{purpose}".encode(), hashlib.sha256).hexdigest()


class Settings:
    """Flask configuration class.

    All values are read from environment variables at import time.
    """

    DISCORD_CLIENT_ID = os.environ.get("DISCORD_CLIENT_ID")
    DISCORD_CLIENT_SECRET = os.environ.get("DISCORD_CLIENT_SECRET")
    # Ed25519 public key used to verify Discord interaction signatures
    DISCORD_PUBLIC_KEY = os.environ.get("DISCORD_PUBLIC_KEY")
    # Discord application ID (equals the client ID for a single-app setup)
    DISCORD_APP_ID = os.environ.get("DISCORD_APP_ID", os.environ.get("DISCORD_CLIENT_ID"))
    DISCORD_BOT_TOKEN = os.environ.get("DISCORD_BOT_TOKEN")
    DISCORD_GUILD_NAME = os.environ.get("DISCORD_GUILD_NAME")
    DISCORD_GUILD_ID = os.environ.get("DISCORD_GUILD_ID")
    DISCORD_GM_ROLE_ID = os.environ.get("DISCORD_GM_ROLE_ID")
    DISCORD_ADMIN_ROLE_ID = os.environ.get("DISCORD_ADMIN_ROLE_ID")
    DISCORD_PLAYER_ROLE_ID = os.environ.get("DISCORD_PLAYER_ROLE_ID")
    # Invite of the public site's Discord links: a code or a link.
    DISCORD_INVITE = os.environ.get("DISCORD_INVITE") or "PQtFvW9JGE"
    POSTS_CHANNEL_ID = os.environ.get("POSTS_CHANNEL_ID")
    ADMIN_CHANNEL_ID = os.environ.get("ADMIN_CHANNEL_ID")
    # Where new members are welcomed (core/services/discord_outbox.py, welcome_member).
    MEMBERS_CHANNEL_ID = os.environ.get("MEMBERS_CHANNEL_ID")
    # The « téléphone rouge », opened to the 15-17 (core/services/age_bracket.py).
    HELPLINE_CHANNEL_ID = os.environ.get("HELPLINE_CHANNEL_ID")
    # Where the admins vote (/decision is refused when unset).
    DECISIONS_CHANNEL_ID = os.environ.get("DECISIONS_CHANNEL_ID")
    # Where the site's articles are announced, unless an article says otherwise.
    NEWS_CHANNEL_ID = os.environ.get("NEWS_CHANNEL_ID")
    # The FAQ channel, kept by the bot from the help centre (not shown on Discord when unset).
    HELP_FAQ_CHANNEL_ID = os.environ.get("HELP_FAQ_CHANNEL_ID")
    RULES_CHANNEL_ID = os.environ.get("RULES_CHANNEL_ID")
    # The admins' moderation forum: a task about a member opens a post there (refused when
    # unset); a post's title is the prefix, then the member's name.
    MODERATION_FORUM_ID = os.environ.get("MODERATION_FORUM_ID")
    MODERATION_POST_PREFIX = os.environ.get("MODERATION_POST_PREFIX") or "Modération :"
    # The admins' projects' forum: a project is one of its posts, its tags set by the bot.
    PROJECTS_FORUM_ID = os.environ.get("PROJECTS_FORUM_ID")
    # The GMs' rules, linked in the answers of /role-mj (no link when unset).
    GM_RULES_URL = os.environ.get("GM_RULES_URL")
    SQLALCHEMY_DATABASE_URI = f"""postgresql+psycopg://{os.environ.get("POSTGRES_USER")}:{os.environ.get("POSTGRES_PASSWORD")}@{os.environ.get("POSTGRES_HOST")}:5432/{os.environ.get("POSTGRES_DB")}"""
    # pool_pre_ping: check a pooled connection is still alive before reusing it,
    # so a Postgres restart or idle-connection timeout surfaces as one extra
    # reconnect instead of a burst of 500s on every worker's next query.
    # pool_recycle: recycle connections older than 30 min, ahead of Postgres's
    # or any intermediate proxy's own idle/lifetime timeout.
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 1800,
        "pool_size": 3,
        "max_overflow": 2,
    }
    CACHE_TYPE = "RedisCache"
    CACHE_REDIS_HOST = os.environ.get("REDIS_HOST")
    CACHE_REDIS_PORT = int(os.environ.get("REDIS_PORT") or 6379)  # as asgi_events.py reads it
    # Cache, profile queue, rate limits and live updates share this Redis database;
    # the tests use their own so they never touch the dev instance's.
    CACHE_REDIS_DB = int(os.environ.get("QM_REDIS_DB", "0"))
    CACHE_DEFAULT_TIMEOUT = 300  # 5 minutes
    CACHE_KEY_PREFIX = "QuestMaster:"

    # Members never upload files (the game form's "img" field is a URL, not a
    # file), so this only needs to be generous enough for the largest legitimate
    # form/JSON body (a long markdown description) while capping abuse. The
    # admin media upload route alone is raised to MEDIA_MAX_UPLOAD_BYTES (see
    # ``raise_upload_limit`` in core/web/app.py).
    MAX_CONTENT_LENGTH = int(os.environ.get("QM_MAX_CONTENT_LENGTH", 1 * 1024 * 1024))  # 1 MB

    # Logging (see core/logging_config/)
    LOG_FORMAT = os.environ.get("QM_LOG_FORMAT", "human")  # "human" or "json"
    LOG_LEVEL = os.environ.get("QM_LOG_LEVEL", "INFO")
    DB_LOG_LEVEL = os.environ.get("QM_DB_LOG_LEVEL", "INFO")
    LOG_RETENTION_DAYS = int(os.environ.get("QM_LOG_RETENTION_DAYS", "30"))
    DISCORD_ERROR_WEBHOOK_URL = os.environ.get("DISCORD_ERROR_WEBHOOK_URL")

    # Public site (front/vitrine/, Nuxt) ↔ QuestMaster cross-links. Each runs on
    # its own domain (club-jdr.fr / questmaster.club-jdr.fr) and links to the other.
    QUESTMASTER_BASE_URL = os.environ.get(
        "QUESTMASTER_BASE_URL", "https://questmaster.club-jdr.fr"
    ).rstrip("/")
    SITE_BASE_URL = os.environ.get("SITE_BASE_URL", "https://club-jdr.fr").rstrip("/")

    # Media library (see core/services/media.py). Files are written by the
    # QuestMaster admin to the Docker volume `media_data`, served at /media/ by
    # the reverse proxy of club-jdr.fr (by the site container without one); URLs
    # are absolute so QuestMaster pages and Discord embeds can use them too.
    MEDIA_ROOT = os.environ.get("MEDIA_ROOT", "/srv/media")
    MEDIA_BASE_URL = os.environ.get("MEDIA_BASE_URL", f"{SITE_BASE_URL}/media").rstrip("/")
    MEDIA_MAX_UPLOAD_BYTES = int(os.environ.get("MEDIA_MAX_UPLOAD_BYTES", 10 * 1024 * 1024))

    # Secret signing the draft preview links the admin opens on the public
    # site, checked by /api/v1/public/preview/; derived from FLASK_AUTH_SECRET
    # when unset, so a single .env keeps working.
    SITE_PREVIEW_SECRET = secret_for("SITE_PREVIEW_SECRET", "site-preview")

    # HelloAsso (memberships, see core/services/membership.py). The API root is the
    # sandbox unless set: production sets https://api.helloasso.com. Joining is
    # closed while the credentials are missing.
    HELLOASSO_CLIENT_ID = os.environ.get("HELLOASSO_CLIENT_ID")
    HELLOASSO_CLIENT_SECRET = os.environ.get("HELLOASSO_CLIENT_SECRET")
    HELLOASSO_ORGANIZATION_SLUG = os.environ.get("HELLOASSO_ORGANIZATION_SLUG")
    HELLOASSO_API_BASE = os.environ.get(
        "HELLOASSO_API_BASE", "https://api.helloasso-sandbox.com"
    ).rstrip("/")
    # Root of the return URLs HelloAsso sends the payer to. HelloAsso refuses
    # anything but https, so plain-HTTP local dev points this at a tunnel that
    # redirects to the front; QuestMaster's own URL everywhere else.
    HELLOASSO_RETURN_BASE_URL = (
        os.environ.get("HELLOASSO_RETURN_BASE_URL") or QUESTMASTER_BASE_URL
    ).rstrip("/")

    # Scheduler (see qm/scheduler.py). Only one process should run
    # background jobs; opt in per-process rather than defaulting on, so the web
    # workers never do (see the dedicated `scheduler` docker-compose service).
    RUN_SCHEDULER = os.environ.get("QM_RUN_SCHEDULER", "0") == "1"

    # Browser end-to-end suite (e2e/, docker-compose.e2e.yml): registers the
    # `flask e2e-seed` fixture command (qm/e2e.py). Never set in production.
    E2E_MODE = os.environ.get("QM_E2E", "0") == "1"

    # Reverse proxies in front of the API, each adding to X-Forwarded-For: too few and
    # every visitor has the same address (rate limits), too many and it can be forged.
    PROXY_HOPS = int(os.environ.get("QM_PROXY_HOPS", "1"))
    # See core/services/rate_limit.py.
    RATE_LIMITS_ENABLED = os.environ.get("QM_RATE_LIMITS", "1") == "1"
    # Live game updates published on Redis after each commit (see
    # core/services/live_updates.py); off, the pages poll as before.
    LIVE_UPDATES_ENABLED = os.environ.get("QM_LIVE_UPDATES", "1") == "1"

    # JWT settings
    # Derived from FLASK_AUTH_SECRET when unset (see ``secret_for``).
    JWT_SECRET_KEY = secret_for("JWT_SECRET_KEY", "jwt")
    JWT_ALGORITHM = "HS256"
    # The access token lives in the front's memory only, hence short-lived; the
    # browser renews it with the rotating refresh token of its HttpOnly cookie
    # (POST /api/v1/auth/refresh/, see core/services/api_auth.py).
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=15)

    # API browser sessions (server-side Discord login, refresh cookie). The
    # callback URL must be registered in the Discord application's OAuth2
    # redirects.
    DISCORD_API_REDIRECT_URI = os.environ.get(
        "DISCORD_API_REDIRECT_URI", f"{QUESTMASTER_BASE_URL}/api/v1/auth/discord/callback/"
    )
    # Origins allowed to call the cookie-authenticated refresh/logout endpoints
    # (their CSRF guard). Comma-separated; defaults to QuestMaster's own origin.
    API_TRUSTED_ORIGINS = [
        origin.strip().rstrip("/")
        for origin in os.environ.get("QM_API_TRUSTED_ORIGINS", QUESTMASTER_BASE_URL).split(",")
        if origin.strip()
    ]
    # The app sits behind a TLS-terminating proxy (see ProxyFix in
    # core/web/app.py), so the refresh cookie is Secure by default; plain-HTTP
    # local dev opts out with QM_SESSION_COOKIE_SECURE=0, which also drops the
    # cookie's ``__Secure-`` prefix (browsers require Secure for it).
    API_REFRESH_COOKIE_SECURE = os.environ.get("QM_SESSION_COOKIE_SECURE", "1") == "1"

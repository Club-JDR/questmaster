# Getting Started

## Prerequisites

### Discord bot and test server

The app authenticates users via Discord OAuth2 and interacts with a Discord server to manage roles and channels. You need:

1. **A Discord application** — create one at the [Discord Developer Portal](https://discord.com/developers/applications):
    - Under **OAuth2**, note the **Client ID** and **Client Secret**.
    - Add `http://localhost:8000/callback` as a redirect URI.
    - Under **Bot**, create a bot and copy its **Token**.
    - The bot needs the **Manage Roles** and **Manage Channels** permissions.

2. **A test Discord server** with:
    - Three roles: one for admins, one for GMs, and one for players.
    - Three text channels: one for game posts, one for admin notifications, and one for unit test output.
    - Invite your bot to this server with the permissions above.

You can get the IDs of the server, roles, and channels by enabling **Developer Mode** in Discord settings (App Settings > Advanced), then right-clicking on the relevant item and selecting **Copy ID**.

### Environment variables

Create a `.env` file at the root of the project with the values from the previous step:

```ini
FLASK_AUTH_SECRET=""
JWT_SECRET_KEY=""
DISCORD_CLIENT_ID=""
DISCORD_CLIENT_SECRET=""
DISCORD_BOT_TOKEN=""
DISCORD_REDIRECT_URI="http://localhost:8000/callback"
DISCORD_GUILD_NAME="Club JDR TEST"
POSTGRES_USER="clubjdr"
POSTGRES_PASSWORD=""
POSTGRES_DB="clubjdr"
POSTGRES_HOST="db" # localhost if using flask outside Docker
REDIS_HOST="redis" # localhost if using flask outside Docker
DISCORD_GUILD_ID=""
DISCORD_PUBLIC_KEY=""  # Developer Portal → General Information → Public Key (slash commands)
DISCORD_APP_ID=""      # Application ID; defaults to DISCORD_CLIENT_ID when unset
DISCORD_GM_ROLE_ID=""
DISCORD_ADMIN_ROLE_ID=""
DISCORD_PLAYER_ROLE_ID=""
POSTS_CHANNEL_ID=""
ADMIN_CHANNEL_ID=""
UNITTEST_CHANNEL_ID=""
FLASK_APP="qm"
```

Generate values for `FLASK_AUTH_SECRET` and `JWT_SECRET_KEY` using Python:

```python
import secrets
secrets.token_urlsafe(64)
```

If `JWT_SECRET_KEY` is not set, it falls back to `FLASK_AUTH_SECRET`. Using a dedicated key is recommended in production.

### API browser login (optional)

The REST API has its own server-side Discord login for the upcoming frontend
(`/api/v1/auth/discord/login/`, see the API Reference). Its callback must be registered as a
second redirect URI of the Discord application, next to the Jinja one:

```ini
QUESTMASTER_BASE_URL="http://localhost:8000"
DISCORD_API_REDIRECT_URI="http://localhost:8000/api/v1/auth/discord/callback/"  # default: QUESTMASTER_BASE_URL + that path
QM_API_TRUSTED_ORIGINS="http://localhost:8000"   # Origins allowed to call /auth/refresh/ and /auth/logout/
QM_SESSION_COOKIE_SECURE="0"                     # plain HTTP only: also drops the refresh cookie's Secure flag
```

### Public site and media library (optional)

The public site (`front/vitrine/`, Nuxt, served on port 8002 by Docker Compose) and the admin media
library read these variables; the defaults suit production:

```ini
SITE_BASE_URL="https://club-jdr.fr"               # public site origin (links, sitemap, previews)
QUESTMASTER_BASE_URL="https://questmaster.club-jdr.fr"
MEDIA_ROOT="/srv/media"                           # where uploads are stored (Docker volume media_data)
MEDIA_BASE_URL="https://club-jdr.fr/media"        # defaults to SITE_BASE_URL + /media
MEDIA_MAX_UPLOAD_BYTES="10485760"                 # 10 MB
SITE_PREVIEW_SECRET=""                            # signs draft preview links; defaults to FLASK_AUTH_SECRET
```

For local development, point them to the local apps:

```ini
SITE_BASE_URL="http://localhost:8002"
QUESTMASTER_BASE_URL="http://localhost:8000"
MEDIA_BASE_URL="http://localhost:8002/media"
```

Outside Docker, also set `MEDIA_ROOT` to a writable folder (e.g. `./media`), shared by both apps.

### Logging (optional)

Logging works out of the box; these variables tune it:

```ini
QM_LOG_FORMAT="human"       # "human" (default) or "json" (production)
QM_LOG_LEVEL="INFO"         # root logger level for stdout
QM_DB_LOG_LEVEL="INFO"      # minimum level persisted to the app_log table
QM_LOG_RETENTION_DAYS="30"  # days of app_log rows kept by the daily prune job
QM_LOG_LEVELS=""            # per-module overrides, e.g. "werkzeug=INFO,core.services=DEBUG"
DISCORD_ERROR_WEBHOOK_URL="" # when set, CRITICAL records are posted to this Discord webhook
```

Logs always go to stdout; records at `QM_DB_LOG_LEVEL` and above are also persisted to the
database and browsable from the admin **Journaux applicatifs** page (filterable by date
range and level). Known secrets are redacted from every log output.

### Scheduler

Background jobs (Discord profile refresh, category capacity checks, log pruning, …) only run
in a process with `QM_RUN_SCHEDULER=1`. Exactly one process should set it — running it in more
than one (e.g. every gunicorn worker) causes jobs to fire multiple times, which can
double-provision Discord resources. The `docker-compose.yml` `scheduler` service sets it for
you; if you run the app outside Docker Compose, set it on exactly one long-lived process and
leave it unset (or `0`) everywhere else.

The scheduler also **drains the Discord outbox** every 5 seconds. Registrations, status
changes, session add/edit/delete, reminders and archiving don't call Discord during the
request: they record `discord_task` rows in the same transaction, and the drain executes them
(with retries; see the admin **Tâches Discord** page). Without a scheduler those actions stay
queued, so for a local `flask run` either set `QM_RUN_SCHEDULER=1` on it or flush the queue by
hand with `flask drain-discord-outbox`.

## Using Docker Compose (recommended)

Build and start the complete stack:

```sh
docker compose up -d --build
```

This starts `app` (the web workers) alongside a dedicated `scheduler` service that runs the
background jobs — see [Scheduler](#scheduler) above. `scheduler` waits for `app`'s healthcheck
(migrations applied, server up) before starting, and reuses the same image with a different
entrypoint, so no separate build step is needed.

On the first start, run the migrations to initialize the database:

```sh
docker compose run app flask db upgrade
```

Run the tests:

```sh
# Unit tests only (no Discord credentials needed)
docker compose run app-test python -m pytest tests/ -m "not integration"

# All tests including E2E and live Discord API tests
docker compose run app-test python -m pytest tests/
```

## Local development

Edit the `.env` to change `POSTGRES_HOST` and `REDIS_HOST` to `localhost`.

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) if you don't have it:

```sh
pip install uv
```

Install the dependencies into a local virtual environment:

```sh
uv sync --extra test --extra lint
```

This creates a `.venv` in the project root. Either activate it for the session, or prefix every command below with `uv run`:

```sh
# activate (one time per shell session)
source .venv/bin/activate        # Linux / macOS
.venv\Scripts\Activate.ps1       # Windows PowerShell
```

Build the frontend assets (requires [Node.js](https://nodejs.org/) 26+):

```sh
npm install
npm run build       # QuestMaster and the Vue front; or watch mode: npm run dev (QuestMaster) /
                    # npm run dev:front (Vue front)
```

Pages already moved to the Vue front (`front/`, e.g. `/badges/classement/`) answer with a
"front not built" page until `npm run build` (or `npm run build:front`) has run.

> **Docker Compose users**: skip this step — the Docker build runs `npm ci && npm run build` automatically in a dedicated `frontend-builder` stage.

Start the database and redis:

```sh
docker compose up -d db redis
```

Run the migrations and start the app:

```sh
flask db upgrade
flask run -p 8000
```

To run in debug mode (auto-reload on code changes):

```sh
flask --app qm --debug run -p 8000
```

The public site is a Nuxt app reading QuestMaster's anonymous `/api/v1/public/` (it has no
database access); start it once QuestMaster answers on port 8000:

```sh
npm run dev:site    # http://localhost:3000; NUXT_MEDIA_ROOT=<media dir> to serve /media/
```

Run the tests:

```sh
# Unit tests only (no Discord credentials needed)
python -m pytest tests/ -m "not integration"

# All tests including E2E and live Discord API tests (requires .env with Discord credentials)
python -m pytest tests/
```

## Setup test database

The test tables and reference data are set up automatically when running the tests, and kept between runs (pass `--drop-db`, or set `CI=1`, to drop them afterwards). You can also seed the database for manual testing by running:

```sh
flask setup-test-db
```

## Building the documentation locally

Install the docs dependencies:

```sh
uv sync --extra docs
```

Serve the documentation with live reload:

```sh
mkdocs serve
```

The site will be available at [http://127.0.0.1:8000](http://127.0.0.1:8000).

_Note: the same port is used for the app. Either run them separately or change the port using `-a localhost:<port>`._

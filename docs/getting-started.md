# Getting Started

## Prerequisites

### Discord bot and test server

The app authenticates users via Discord OAuth2 and interacts with a Discord server to manage roles and channels. You need:

1. **A Discord application** — create one at the [Discord Developer Portal](https://discord.com/developers/applications):
    - Under **OAuth2**, note the **Client ID** and **Client Secret**.
    - Add `http://localhost:8000/api/v1/auth/discord/callback/` as a redirect URI.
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
QUESTMASTER_BASE_URL="http://localhost:8000"
QM_SESSION_COOKIE_SECURE="0"  # plain HTTP (local) only: drops the refresh cookie's Secure flag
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

### Login (optional)

The Discord login is server-side (`/api/v1/auth/discord/login/`, see the API Reference). Both
values derive from `QUESTMASTER_BASE_URL`; set them to override:

```ini
DISCORD_API_REDIRECT_URI="http://localhost:8000/api/v1/auth/discord/callback/"  # registered in the Discord application
QM_API_TRUSTED_ORIGINS="http://localhost:8000,http://localhost:5173"            # origins allowed to call /auth/refresh/ and /auth/logout/ (5173: npm run dev)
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

`docker-compose.yml` is the production stack: released images, and only `front` and `site`
published. `docker-compose.dev.yml` adds, on top, the image builds, the database ports on the
host, pgAdmin (port 8001) and the test runner. Select both once, in `.env`:

```ini
COMPOSE_PATH_SEPARATOR=":"
COMPOSE_FILE="docker-compose.yml:docker-compose.dev.yml"
```

Never set these in production. Then build and start the complete stack:

```sh
docker compose up -d --build
```

QuestMaster answers on <http://localhost:8000>: `front` (nginx) serves the Vue build and passes
`/api/` and `/discord/` to `back` (the API workers, not published). This also starts a dedicated `scheduler` service that runs the
background jobs — see [Scheduler](#scheduler) above. `scheduler` waits for `back`'s healthcheck
(migrations applied, server up) before starting, and reuses the same image with a different
entrypoint, so no separate build step is needed.

On the first start, run the migrations to initialize the database:

```sh
docker compose run back flask db upgrade
```

Run the tests:

```sh
# Unit tests only (no Discord credentials needed)
docker compose run --rm back-test python -m pytest tests/ -m "not integration"

# All tests including E2E and live Discord API tests
docker compose run --rm back-test python -m pytest tests/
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

Start the database and redis:

```sh
docker compose up -d db redis
```

Run the migrations and start the API (it serves no page):

```sh
flask db upgrade
flask run -p 8000                # or: flask --app qm --debug run -p 8000 (auto-reload)
```

Start the front (requires [Node.js](https://nodejs.org/) 26+): QuestMaster is then on
<http://localhost:5173>, its API calls passed to port 8000.

```sh
npm install
npm run dev
```

To log in there, set `QUESTMASTER_BASE_URL` to `http://localhost:5173` (leave
`DISCORD_API_REDIRECT_URI` and `QM_API_TRUSTED_ORIGINS` unset) and register
`http://localhost:5173/api/v1/auth/discord/callback/` in the Discord application.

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

## Deployment

`TAG=<version> docker compose up -d` (without the two variables above) starts the production stack
from the released images. One container per role, all on one version tag:

| Container | Image | Role |
| --- | --- | --- |
| `front` | `ghcr.io/club-jdr/questmaster-front` | QuestMaster's pages (nginx, port 8080, static) |
| `back` | `ghcr.io/club-jdr/questmaster` | The API (gunicorn, port 8000); runs the migrations at start |
| `scheduler` | same as `back`, entrypoint `python scheduler_entrypoint.py` | Background jobs, Discord outbox |
| `site` | `ghcr.io/club-jdr/club-jdr-site` | The public site (Node, port 3000) |

The reverse proxy terminates TLS and keeps one origin per site:

- `questmaster.club-jdr.fr`: everything to `front`, which passes `/api/` and `/discord/` to `back`
  (`API_UPSTREAM`, default `http://back:8000`). The proxy may send these two to `back` itself.
  It must pass the `Host`, set `X-Forwarded-Proto`, and accept 10 MB bodies (media uploads).
- `club-jdr.fr`: `/media/` from the media volume, everything else to `site`.

`front` also reads `QM_VERSION` and `SITE_BASE_URL` (served to the browser as `/config.json`), and
needs the Docker network's DNS to find `back`. Health checks: `/healthz` (`front`, `site`),
`/api/v1/health/` (`back`).

Upgrading from 1.x:

- register `https://questmaster.club-jdr.fr/api/v1/auth/discord/callback/` in the Discord
  application's OAuth2 redirects (the former `/callback/` can go after the release);
- `db` and `redis` are no longer published on the host (use `docker compose exec`); pgAdmin and the
  tests are out of the production file: `docker compose up -d --remove-orphans`;
- drop `DISCORD_REDIRECT_URI` from the environment;
- rename the `app` service to `back` (or set `API_UPSTREAM` on `front` and `NUXT_API_BASE` on `site`);
- add the `front` container and point the proxy at it; `back` answers 404 to every page;
- members log in again once: the Flask session is gone.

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

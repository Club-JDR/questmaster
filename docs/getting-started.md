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

Each secret must be at least 32 characters long, or the app refuses to start. If `JWT_SECRET_KEY`
(or `SITE_PREVIEW_SECRET`) is not set, a key of its own is derived from `FLASK_AUTH_SECRET`; a
dedicated value is still recommended in production.

### Login (optional)

The Discord login is server-side (`/api/v1/auth/discord/login/`, see the API Reference). Both
values derive from `QUESTMASTER_BASE_URL`; set them to override:

```ini
DISCORD_API_REDIRECT_URI="http://localhost:8000/api/v1/auth/discord/callback/"  # registered in the Discord application
QM_API_TRUSTED_ORIGINS="http://localhost:8000"  # origins allowed to call /auth/refresh/ and /auth/logout/
```

### Public site and media library (optional)

The public site (`front/vitrine/`, Nuxt, port 8080 locally) and the admin media
library read these variables; the defaults suit production:

```ini
SITE_BASE_URL="https://club-jdr.fr"               # public site origin (links, sitemap, previews)
QUESTMASTER_BASE_URL="https://questmaster.club-jdr.fr"
MEDIA_ROOT="/srv/media"                           # where uploads are stored (Docker volume media_data)
MEDIA_BASE_URL="https://club-jdr.fr/media"        # defaults to SITE_BASE_URL + /media
MEDIA_MAX_UPLOAD_BYTES="10485760"                 # 10 MB
DISCORD_INVITE="PQtFvW9JGE"                       # Discord invite (code or link), also in the admin settings
SITE_PREVIEW_SECRET=""                            # signs draft preview links; derived from FLASK_AUTH_SECRET by default
```

For local development, point them to the local apps:

```ini
SITE_BASE_URL="http://localhost:8080"
QUESTMASTER_BASE_URL="http://localhost:8000"
MEDIA_BASE_URL="http://localhost:8080/media"
```

Outside Docker, `MEDIA_ROOT` is a writable folder: `./media`, which `npm run dev:site` serves.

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

## Local development (recommended)

Docker Compose runs the databases and the scheduler; the API and the fronts run natively and
reload on each edit:

| Process | Command | Address |
| --- | --- | --- |
| db, redis, scheduler, live updates (`events`), pgAdmin | `docker compose up -d` | 5432, 6379, 5001 (behind the front), pgAdmin on 8001 |
| API | `uv run flask run --debug` | 5000 (behind the front) |
| QuestMaster's front (Vite) | `npm run dev` | <http://localhost:8000> |
| Public site (Nuxt) | `npm run dev:site` | <http://localhost:8080> |

Add to `.env`, once (never in production):

```ini
COMPOSE_PATH_SEPARATOR=":"
COMPOSE_FILE="docker-compose.yml:docker-compose.dev.yml"
POSTGRES_HOST="localhost"
REDIS_HOST="localhost"
QUESTMASTER_BASE_URL="http://localhost:8000"
SITE_BASE_URL="http://localhost:8080"
MEDIA_BASE_URL="http://localhost:8080/media"
MEDIA_ROOT="./media"
NUXT_API_BASE="http://127.0.0.1:5000/api/v1"  # where the public site reads the API (the default)
QM_SESSION_COOKIE_SECURE="0"
```

Requires [uv](https://docs.astral.sh/uv/getting-started/installation/) and
[Node.js](https://nodejs.org/) 26+. The first time:

```sh
uv sync --extra test --extra lint
npm install
docker compose up -d --build
uv run flask db upgrade
uv run flask seed-trophies
```

Then one terminal for each of the last three commands of the table. The scheduler and `events`
run their image: `docker compose up -d --build scheduler events` after changing code they use
(while working on `asgi_events.py`, stop `events` and run `uv run uvicorn asgi_events:app --port 5001`
instead). Without `events` the pages poll every 10 seconds.

Run the tests:

```sh
# Unit tests only (no Discord credentials needed)
uv run pytest tests/ -m "not integration"

# All tests including live Discord API tests (requires .env with Discord credentials; what they
# create on the server is deleted at the end)
uv run pytest tests/
```

## Built stack with Docker Compose

`docker-compose.yml` alone is the production stack: released images, and only `front` and `site`
published. With `docker-compose.dev.yml` (selected in `.env` above), the same stack is built from the
sources; stop the native processes first, it uses the same ports:

```sh
docker compose --profile full up -d --build
```

`front` (nginx) serves the Vue build on <http://localhost:8000> and passes `/api/` and `/discord/` to
`back`, which runs the migrations at start, and `/api/v1/events/` to `events`. The tests also run in a container:

```sh
docker compose run --rm back-test python -m pytest tests/ -m "not integration"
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
| `events` | same as `back`, entrypoint `uvicorn asgi_events:app` | Live game updates (server-sent events from Redis, port 8000, 64 MB) |
| `site` | `ghcr.io/club-jdr/club-jdr-site` | The public site (Node, port 3000) |

The reverse proxy terminates TLS and keeps one origin per site:

- `questmaster.club-jdr.fr`: everything to `front`, which passes `/api/` and `/discord/` to `back`
  (`API_UPSTREAM`, default `http://back:8000`), `/api/v1/events/` to `events` (`EVENTS_UPSTREAM`,
  default `http://events:8000`). The proxy may send `/api/` and `/discord/` to `back` itself, never
  `/api/v1/events/`: a long-lived stream, passed unbuffered (the vhost's own location for it), with
  HTTP/2 on (browsers open 6 HTTP/1.1 connections per host, and each open tab streams on one).
  It must pass the `Host`, set `X-Forwarded-Proto` and `X-Forwarded-For` (the client's address, for the
  rate limits), and accept 10 MB bodies (media uploads). `QM_PROXY_HOPS` on `back` is the number of proxies
  a request goes through: 2 by default (the proxy, then `front`), 1 if the proxy sends `/api/` to `back` itself.
- `club-jdr.fr`: `/media/` from the media volume, everything else to `site`.

`front` also reads `QM_VERSION` and `SITE_BASE_URL` (served to the browser as `/config.json`), and
needs the Docker network's DNS to find `back`. Health checks: `/healthz` (`front`, `site`),
`/api/v1/health/` (`back`), `/api/v1/events/health/` (`events`).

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

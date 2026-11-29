# Deployment

`TAG=<version> docker compose up -d` starts the production stack from the released images,
`docker-compose.yml` alone (without the local `COMPOSE_FILE` of
[Getting Started](getting-started.md#local-development-recommended)). One container per role,
all on one version tag. A release's one-off steps (data transfer, cut-over) belong in its
runbook, not here.

## Topology

```mermaid
flowchart LR
    internet([Internet]) -- "443" --> proxy["host nginx<br/>TLS (Certbot)"]
    proxy -- "questmaster.club-jdr.fr<br/>127.0.0.1:8000" --> front
    proxy -- "club-jdr.fr<br/>127.0.0.1:8080" --> site

    subgraph compose ["docker compose (one network)"]
        front["front :8080"] -- "/api/, /discord/" --> back["back :8000"]
        front -- "/api/v1/events/" --> events["events :8000"]
        site["site :3000"] -- "NUXT_API_BASE" --> back
        scheduler
        back --> db[("db")]
        back --> redis[("redis")]
        scheduler --> db
        scheduler --> redis
        events --> redis
        back -- "rw" --> media[["media_data"]]
        site -- "ro" --> media
    end
```

| Container | Image | Role | Health check |
| --- | --- | --- | --- |
| `front` | `ghcr.io/club-jdr/questmaster-front` | QuestMaster's pages (nginx, port 8080, static) | `/healthz` |
| `back` | `ghcr.io/club-jdr/questmaster` | The API (gunicorn, port 8000); runs the migrations at start | `/api/v1/health/` |
| `scheduler` | same as `back`, entrypoint `python scheduler_entrypoint.py` | Background jobs, Discord outbox; 2 minutes to stop (a task killed half-way runs again) | none in Docker (no web server); its heartbeat: `/api/v1/health/scheduler/` |
| `events` | same as `back`, entrypoint `uvicorn asgi_events:app` | Live game updates (server-sent events from Redis, port 8000, one worker, 64 MB) | `/api/v1/events/health/` |
| `site` | `ghcr.io/club-jdr/club-jdr-site` | The public site (Node, port 3000), serves `/media/` from the volume | `/healthz` |
| `db` | `postgres:18-alpine` | PostgreSQL, volume `db_data` | `pg_isready` + `SELECT 1` |
| `redis` | `redis:8.12-alpine` | Cache, profiles, rate limits, live-update channel | `redis-cli ping` |

The scheduler writes a heartbeat in Redis at each outbox drain (every 5 s).
`/api/v1/health/scheduler/` answers 503 once it is 2 minutes old: point an external uptime check
at it. `/api/v1/health/` reports it too (`scheduler`) but stays 200, because `front` waits for that
check and must not wait for the scheduler.

Only `front` and `site` are published, on the loopback: reached directly, they would bypass
TLS and accept any `X-Forwarded-For` (the rate limits read it), and Docker's published ports go
around the host firewall. `db` and `redis` stay inside the network: use `docker compose exec`.

## Host proxy

The host's nginx terminates TLS and keeps one origin per site. Reference vhosts:
`deploy/nginx/questmaster.club-jdr.fr.conf` and `deploy/nginx/club-jdr.fr.conf` (the server's own
`ssl_*` and Certbot lines stay as they are).

- `questmaster.club-jdr.fr`: everything to `front`, which passes `/api/` and `/discord/` to `back`
  (`API_UPSTREAM`) and `/api/v1/events/` to `events` (`EVENTS_UPSTREAM`). The proxy may send
  `/api/` and `/discord/` to `back` itself (then `QM_PROXY_HOPS=1`), never `/api/v1/events/`.
- `/api/v1/events/` is a long-lived stream: its own location, unbuffered, no gzip, a one-hour read
  timeout, and HTTP/2 on the vhost (browsers open 6 HTTP/1.1 connections per host, and each open
  tab streams on one). `front` limits the streams per client address.
- The proxy passes `Host` and `X-Forwarded-Host`, sets `X-Forwarded-Proto` and `X-Forwarded-For`
  (the client's address), and accepts bodies of at least 10 MB (media uploads; the reference vhost
  allows 20 MB).
- `club-jdr.fr`: everything to `site`, gzip on (Node does not compress); `www.` redirects to the
  bare domain. `site` serves `/media/` itself: nginx cannot read the Docker volume.
- Both send HSTS (`Strict-Transport-Security`), a day for now: raise it to a year
  (`max-age=31536000`) once both have run HTTPS-only for a few weeks. Never `includeSubDomains`
  on `club-jdr.fr`: it would bind the club's other subdomains.
- Maintenance pages: while `front` or `site` does not answer (502, 504) or during a deploy
  (`set $maintenance 1;` in the vhost, the deployer's address let through), the proxy serves
  `deploy/nginx/maintenance/maintenance.html` for QuestMaster and `site-maintenance.html` for
  `club-jdr.fr`: self-contained pages (no script, fonts inline). Copy them to the host once, and
  after each change (they are generated from the design tokens by `npm run tokens`):

  ```sh
  sudo install -D -m 644 deploy/nginx/maintenance/maintenance.html /var/www/questmaster-maintenance/maintenance.html
  sudo install -D -m 644 deploy/nginx/maintenance/site-maintenance.html /var/www/club-jdr-maintenance/maintenance.html
  ```

## Variables per container

`back` and `scheduler` read the `.env` file (the variables of
[Getting Started](getting-started.md#environment-variables)); the compose file sets what depends
on the stack itself:

| Container | Set by the compose file | Notes |
| --- | --- | --- |
| `back` | `POSTGRES_HOST=db`, `REDIS_HOST=redis`, `MEDIA_ROOT=/srv/media`, `QM_PROXY_HOPS` (default 2: the proxy, then `front`), `TAG` | Plus `.env`: secrets, Discord, `POSTGRES_*`, `QUESTMASTER_BASE_URL`, `SITE_BASE_URL`, `MEDIA_BASE_URL`, logging |
| `scheduler` | `QM_RUN_SCHEDULER=1`, `POSTGRES_HOST=db`, `REDIS_HOST=redis`, `TAG` | Plus `.env`. Exactly one process runs the jobs |
| `events` | `REDIS_HOST=redis` | Also reads `REDIS_PORT`, `QM_LOG_LEVEL`; no `.env`, no database |
| `front` | `API_UPSTREAM=http://back:8000`, `EVENTS_UPSTREAM=http://events:8000`, `QM_VERSION=$TAG`, `SITE_BASE_URL`, `PAGESPEED_API_KEY` | Served to the browser as `/config.json`; needs the network's DNS to find `back`. `PAGESPEED_API_KEY` (optional, `.env`): a Google browser key restricted to QuestMaster's origin and the PageSpeed Insights API, for the admin's page audits; without it Google's keyless quota applies |
| `site` | `NUXT_API_BASE=http://back:8000/api/v1`, `NUXT_PUBLIC_SITE_URL=$SITE_BASE_URL`, `NUXT_MEDIA_ROOT=/srv/media`, `NUXT_PUBLIC_GA_ID=$GA_MEASUREMENT_ID` | Never reaches the database or Redis. Without `GA_MEASUREMENT_ID` (`.env`): no cookie banner, no Google Analytics |
| `db` | — | `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` from `.env` |

Never in production: `COMPOSE_FILE` with `docker-compose.dev.yml`, `QM_SESSION_COOKIE_SECURE=0`,
`QM_E2E`.

## Logs

The privacy page promises technical logs (address, date, page, browser) kept a year at most.

- Containers: every service uses the `x-logging` anchor of `docker-compose.yml`, at most 5 files
  of 10 MB each, and a container's log goes with it when a deploy recreates it.
- Host nginx (the access logs with the visitors' addresses): rotated by the host's `logrotate`
  (`/etc/logrotate.d/nginx`; Debian's default keeps 14 days). Its `rotate` count times its period
  must stay under a year.
- The application's own log (`app_log`, admin actions): `QM_LOG_RETENTION_DAYS`, 30 days by default.

## Upgrading from 1.x

- register `https://questmaster.club-jdr.fr/api/v1/auth/discord/callback/` in the Discord
  application's OAuth2 redirects (the former `/callback/` can go after the release);
- `db` and `redis` are no longer published on the host (use `docker compose exec`); pgAdmin and the
  tests are out of the production file: `docker compose up -d --remove-orphans`;
- drop `DISCORD_REDIRECT_URI` from the environment;
- rename the `app` service to `back` (or set `API_UPSTREAM` on `front` and `NUXT_API_BASE` on `site`);
- add the `front` container and point the proxy at it; `back` answers 404 to every page;
- members log in again once: the Flask session is gone.

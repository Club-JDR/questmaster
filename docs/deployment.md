# Deployment

The production stack runs the released images from `docker-compose.yml` alone (without the local
`COMPOSE_FILE` of [Getting Started](getting-started.md#local-development-recommended)): one
container per role, all on the version tag that `.env` names (`TAG=v2.0.1`). Without `TAG`,
Compose takes `latest`, which moves with every merge into `main`. `deploy/deploy.sh` goes from one
tag to the next ([Deploying a release](#deploying-a-release)). A release's one-off steps (data
transfer, cut-over) belong in its runbook, not here.

## Deploying a release

The stack's folder on the host is a git clone of the repository, with no local change to its
tracked files: the compose file, the reference vhosts and this script come from the tag deployed.

```sh
deploy/deploy.sh --prepare v2.0.1    # any time before: checks .env, pulls the images, stops nothing
deploy/deploy.sh v2.0.1              # the deploy, about a minute of maintenance page
deploy/deploy.sh --rollback ~/deploys/20270115-210000-v2.0.1   # the folder the deploy printed
```

A deploy fetches the tags, checks `.env` against the tag's `deploy/env.spec` and pulls the images,
then stops the application containers, saves the database, `.env`, the commit and the running
version under `~/deploys/` (`QM_DEPLOY_DIR`; the last 3 are kept), checks the tag out, writes
`TAG` in `.env`, starts `back` alone (the migrations) and then the rest, and checks that
`/api/v1/health/` answers the new version. A failure says what it leaves and how to undo it.
`--rollback` restores that database (what was written since is lost), commit and `.env`.

`deploy/env.spec` lists what `.env` must hold (a deploy stops without it), should hold (a
warning) and must not hold; a variable the app cannot start without goes there in the same
change (`tests/test_config.py` checks it against `REQUIRED_ENV_VARS`). `--prepare --env FILE`
checks a `.env` being written for the next version before it replaces the current one.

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
| `back` | `ghcr.io/club-jdr/questmaster` | The API (gunicorn, port 8000); runs the migrations and copies the help guide at start | `/api/v1/health/` |
| `scheduler` | same as `back`, entrypoint `python scheduler_entrypoint.py` | Background jobs, Discord outbox; 2 minutes to stop (a task killed half-way runs again) | none in Docker (no web server); its heartbeat: `/api/v1/health/scheduler/` |
| `events` | same as `back`, entrypoint `uvicorn asgi_events:app` | Live game updates (server-sent events from Redis, port 8000, one worker, 64 MB) | `/api/v1/events/health/` |
| `site` | `ghcr.io/club-jdr/club-jdr-site` | The public site (Node, port 3000), serves `/media/` from the volume | `/healthz` |
| `db` | `postgres:18-alpine` | PostgreSQL, volume `db_data` | `pg_isready` + `SELECT 1` |
| `redis` | `redis:8.12-alpine` | Cache, profiles, rate limits, live-update channel | `redis-cli ping` |

The scheduler writes a heartbeat in Redis at each outbox drain (every 5 s).
`/api/v1/health/scheduler/` answers 503 once it is 2 minutes old: point an external uptime check
at it. `/api/v1/health/` reports it too (`scheduler`) but stays 200, because `front` waits for that
check and must not wait for the scheduler.
`/api/v1/health/live/` touches neither the database nor Redis: it only says a worker answers,
for a healthcheck that restarts a hung `back` without restarting it for a down dependency.
Likewise each outbox drain, failed or not, touches `/tmp/scheduler-alive` in the `scheduler`
container: its age tells a hung scheduler from one whose database or Redis is down.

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
| `back` | `POSTGRES_HOST=db`, `REDIS_HOST=redis`, `MEDIA_ROOT=/srv/media`, `QM_PROXY_HOPS` (default 2: the proxy, then `front`), `TAG` | Plus `.env`: secrets, Discord, `POSTGRES_*`, `QUESTMASTER_BASE_URL`, `SITE_BASE_URL`, `MEDIA_BASE_URL`, `HELLOASSO_*` and `MEMBERS_CHANNEL_ID` (see [Memberships](#memberships-helloasso)), logging |
| `scheduler` | `QM_RUN_SCHEDULER=1`, `POSTGRES_HOST=db`, `REDIS_HOST=redis`, `TAG` | Plus `.env`. Exactly one process runs the jobs |
| `events` | `REDIS_HOST=redis` | Also reads `REDIS_PORT`, `QM_LOG_LEVEL`; no `.env`, no database |
| `front` | `API_UPSTREAM=http://back:8000`, `EVENTS_UPSTREAM=http://events:8000`, `QM_VERSION=$TAG`, `SITE_BASE_URL`, `PAGESPEED_API_KEY` | Served to the browser as `/config.json`; needs the network's DNS to find `back`. `PAGESPEED_API_KEY` (optional, `.env`): a Google browser key restricted to QuestMaster's origin and the PageSpeed Insights API, for the admin's page audits; without it Google's keyless quota applies |
| `site` | `NUXT_API_BASE=http://back:8000/api/v1`, `NUXT_PUBLIC_SITE_URL=$SITE_BASE_URL`, `NUXT_MEDIA_ROOT=/srv/media`, `NUXT_PUBLIC_GA_ID=$GA_MEASUREMENT_ID` | Never reaches the database or Redis. Without `GA_MEASUREMENT_ID` (`.env`): no cookie banner, no Google Analytics |
| `db` | — | `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` from `.env` |

Never in production: `COMPOSE_FILE` with `docker-compose.dev.yml`, `QM_SESSION_COOKIE_SECURE=0`,
`QM_E2E`.

## Memberships (HelloAsso)

Joining (`/adherer/`) stays closed until `.env` holds the production credentials:

- `HELLOASSO_CLIENT_ID`, `HELLOASSO_CLIENT_SECRET`, `HELLOASSO_ORGANIZATION_SLUG` (HelloAsso back
  office → API), and `HELLOASSO_API_BASE=https://api.helloasso.com`;
- `MEMBERS_CHANNEL_ID`, the channel where new members are welcomed (or its override on the
  settings page).

In the HelloAsso back office, set the notification URL to
`https://questmaster.club-jdr.fr/api/v1/webhooks/helloasso/`. HelloAsso signs it only for its
partners, so the webhook checks nothing in the call: it re-reads the checkout through the API,
and an hourly job catches a lost notification. Then open the season's tier on the
**Adhésions** admin page, with its text and rules link.

## Logs

The privacy page promises technical logs (address, date, page, browser) kept a year at most.

- Containers: every service uses the `x-logging` anchor of `docker-compose.yml`, at most 5 files
  of 10 MB each, and a container's log goes with it when a deploy recreates it.
- Host nginx (the access logs with the visitors' addresses): rotated by the host's `logrotate`
  (`/etc/logrotate.d/nginx`; Debian's default keeps 14 days). Its `rotate` count times its period
  must stay under a year.
- The application's own log (`app_log`, admin actions): `QM_LOG_RETENTION_DAYS`, 30 days by default.

## Backups

The database (`db_data`) and the media library (`media_data`) are the stack's only state. Once
WordPress is gone, the volume is the only copy of the site's images. Redis holds nothing
that must survive (cache, rate limits, the scheduler's heartbeat).

`deploy/backup/qm-backup.sh` runs on the host from cron, as root, and sends everything to a
[restic](https://restic.net/) repository off the host (S3):

| Command | When | What it does |
| --- | --- | --- |
| `backup` | hourly | `pg_dump -Fc -Z0` from `db` into `/var/backups/questmaster/qm.dump` (written aside, kept only if it holds more than 15 tables of data), then one restic snapshot of the dump, the media volume, `docker-compose.yml` and `.env` |
| `prune` | weekly | `restic forget --prune` on this tag only: the last 24 hourly, 30 daily and 6 monthly snapshots, then `restic check` |
| `verify` | monthly, and once at install | Restores the latest dump into a scratch database `qm_restore_check`, compares a few tables' row counts with the live ones, checks that the media snapshot holds what predates the dump, reads 5% of the repository's data, drops the scratch database |

At most an hour of data is lost. Restic encrypts and deduplicates: each run uploads the new
images and the dump's changed tables only (the dump is left uncompressed for that; use a
repository of format 2, `restic init` since 0.14, which compresses). Hourly snapshots older than
a day stay until Sunday's prune, then only each day's last one is kept. `pg_dump` takes a
consistent snapshot with the stack running, and media files are only ever added or deleted, so
nothing stops during a backup. One run at a time (`flock`: a run waits up to 50 minutes for the
other). A failed step stops the run, keeps the previous dump, and pings
`<QM_BACKUP_PING_URL>/fail`.

### Install

```sh
sudo install -m 755 deploy/backup/qm-backup.sh /usr/local/sbin/qm-backup
sudo install -m 600 -D deploy/backup/backup.env.example /etc/questmaster/backup.env
sudo install -m 644 deploy/backup/qm-backup.cron /etc/cron.d/qm-backup   # no dot in the name
sudo editor /etc/questmaster/backup.env                                  # paths, repository, keys, ping URL
sudo sh -c 'umask 077; editor /etc/questmaster/restic-password'
sudo sh -c 'set -a; . /etc/questmaster/backup.env; restic init'          # a new repository only
sudo qm-backup backup && sudo qm-backup verify
```

- **The restic password and the S3 keys also live outside the host** (the club's password
  manager): without the password the snapshots cannot be read. Losing the host must not lose them.
- **The hourly job's keys should not be able to delete.** A compromised host could otherwise erase its
  own backups. Give `backup` and `verify` an S3 key that can write but not delete (or turn on the
  bucket's object lock), and run `prune` with a key of its own, from the cron line or by hand.
- **Sharing an existing restic repository** works (the snapshots carry the `questmaster` tag), as
  long as the other jobs' `forget` is limited to their own tag, host or paths: a bare
  `restic forget --keep-daily 7` would apply its policy to QuestMaster's snapshots too.
- `.env` holds the stack's secrets (Discord token, signing keys); it goes into the encrypted
  snapshot so that a restore is complete. `QM_BACKUP_INCLUDE_ENV=0` leaves it out; then keep a
  copy in the password manager.
- `QM_BACKUP_PING_URL`: a [healthchecks.io](https://healthchecks.io/) check (period one hour,
  grace 30 minutes). It alerts both on failure and when a run never happens, which
  silence alone does not show. The log is `/var/log/qm-backup.log`.

### Restore

In the stack's folder, the maintenance page on (Host proxy), with the snapshot's id from
`restic snapshots --tag questmaster` (or `latest`):

```sh
set -a; . /etc/questmaster/backup.env; set +a
restic restore <id> --target /tmp/qm-restore
# the database: stop what writes, recreate it empty, load the dump
docker compose stop back scheduler events
docker compose exec -T db sh -c 'dropdb -U "$POSTGRES_USER" "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --exit-on-error' \
  < /tmp/qm-restore/var/backups/questmaster/qm.dump
# the media: <media> is the volume's folder, as `restic snapshots` lists it (…/<project>_media_data/_data)
sudo rsync -a --delete /tmp/qm-restore/<media>/ <media>/
docker compose up -d
```

On a new host, restore `docker-compose.yml` and `.env` first (they are in the same snapshot),
`docker compose up -d db` so the volumes exist, then follow the steps above; the media go to the
new volume's folder (`docker volume inspect <project>_media_data -f '{{.Mountpoint}}'`). `back` runs the
migrations at start, so a dump from an older version is brought up to date. The `redis` data needs
no restore. To restore a single image, use `restic restore <id> --include <its path>`.

## Upgrading from 1.x

- register `https://questmaster.club-jdr.fr/api/v1/auth/discord/callback/` in the Discord
  application's OAuth2 redirects (the former `/callback/` can go after the release);
- `db` and `redis` are no longer published on the host (use `docker compose exec`); pgAdmin and the
  tests are out of the production file: `docker compose up -d --remove-orphans`;
- drop `DISCORD_REDIRECT_URI` from the environment;
- rename the `app` service to `back` (or set `API_UPSTREAM` on `front` and `NUXT_API_BASE` on `site`);
- add the `front` container and point the proxy at it; `back` answers 404 to every page;
- members log in again once: the Flask session is gone.

# Overview

QuestMaster is one repository and one version (2.0.0) delivered as several containers: a Flask
REST API, a static Vue front, a Nuxt public site and two small Python processes around them.
This page shows which container does what, how a request flows through them, and which layer
of the backend a change goes in.

## Containers

```mermaid
flowchart LR
    member([Member's browser]) -- "questmaster.club-jdr.fr" --> proxy
    visitor([Visitor's browser]) -- "club-jdr.fr" --> proxy
    discord{{Discord}} -- "signed slash commands" --> proxy

    proxy["Host nginx<br/>TLS"] --> front
    proxy --> site

    subgraph stack ["docker compose"]
        front["front<br/>nginx: Vue build"]
        back["back<br/>Flask API (gunicorn)"]
        events["events<br/>server-sent events (uvicorn)"]
        scheduler["scheduler<br/>background jobs"]
        site["site<br/>Nuxt (Node)"]
        db[("db<br/>PostgreSQL")]
        redis[("redis")]
        media[["media volume"]]

        front -- "/api/, /discord/" --> back
        front -- "/api/v1/events/" --> events
        site -- "/api/v1/public/" --> back
        back --> db
        back --> redis
        back -- "uploads" --> media
        site -. "reads /media/" .-> media
        scheduler --> db
        scheduler --> redis
        redis -- "pub/sub: game changed" --> events
    end

    back -. "reads, login, person-written messages" .-> discord
    scheduler -- "outbox: channels, roles, embeds" --> discord
```

| Container | Code | Role |
| --- | --- | --- |
| `front` | `front/qm/`, `docker/front/` | Serves the built Vue app (every page, the 404 included) and `/config.json`; the stack's entry point: passes `/api/` and `/discord/` to `back`, `/api/v1/events/` to `events` |
| `back` | `wsgi_qm.py` → `qm/` + `core/` | The REST API (`/api/v1/`), the Discord interactions endpoint; runs the migrations at start. Serves no page |
| `scheduler` | `scheduler_entrypoint.py` → `qm/scheduler.py` | The background jobs, among them the Discord outbox drain every 5 seconds. Same image as `back`, exactly one instance |
| `events` | `asgi_events.py` | Live updates: server-sent events fed by Redis. Same image as `back`, but no Flask, SQLAlchemy nor `qm` |
| `site` | `front/vitrine/` | The public site (club-jdr.fr), server-rendered; reads only the anonymous public API and serves the media files |
| `db`, `redis` | — | PostgreSQL (all data, the Discord outbox included), Redis (cache, Discord profiles, rate limits, live-update channel) |

The code calls two outside services: Discord, and HelloAsso for the membership payments
(`core/client/helloasso.py`, through `MembershipService` only; its webhook only names a
checkout to re-read). A VTT (Foundry, Roll20…) is reference data (a name and a link on each
game), never called. Production setup, ports and variables:
[Deployment](../deployment.md).

## A request's path

The browser only ever talks to one origin: no CORS, no session cookie, no CSRF token.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant F as front (nginx)
    participant A as back (API)
    participant D as Discord

    B->>F: GET /annonces/:slug/ (any page path)
    F-->>B: index.html + JS (history fallback), /config.json
    Note over B,D: Login (once)
    B->>A: GET /api/v1/auth/discord/login/?next=/annonces/:slug/
    A-->>B: redirect to Discord's consent page (signed state cookie)
    B->>D: consent
    D-->>B: redirect to /api/v1/auth/discord/callback/?code=…
    B->>A: callback
    A->>D: exchange the code, read the member (player role required)
    A-->>B: Set-Cookie __Secure-qm_refresh (HttpOnly, path /api/v1/auth/), redirect to next
    Note over B,A: Every page load and every 15 minutes
    B->>A: POST /api/v1/auth/refresh/ (cookie, Origin checked)
    A-->>B: access JWT (kept in memory), new refresh cookie (rotated)
    B->>A: GET /api/v1/games/… Authorization: Bearer (JWT)
    A-->>B: JSON (or {"error", "code", "details"})
```

- The access token is a 15-minute JWT that lives in the page's memory only
  (`front/shared/api/client.ts`). The refresh token is opaque, single-use and rotated on each use;
  the database keeps its hash (`ApiAuthService`, `api_refresh_token`), and presenting a used one
  again revokes the whole login session.
- `/auth/refresh/` and `/auth/logout/` are the only endpoints that read a cookie; they check the
  `Origin` header against `QM_API_TRUSTED_ORIGINS` instead of a CSRF token.
- Public pages stay public: their endpoints accept an anonymous caller (`api_login_optional`).
- Discord's slash commands take another way in: `POST /discord/interactions`, authenticated by
  Discord's Ed25519 signature (see [Discord Bot](../discord-bot.md)).

## Backend layers

```mermaid
flowchart TB
    subgraph qm ["qm/ (the app)"]
        api["api/: thin controllers<br/>parse · call a service · serialise"]
        inter["discord_interactions.py<br/>slash commands"]
        sched["scheduler.py · cli.py"]
    end
    subgraph core ["core/ (shared domain, no blueprint)"]
        services["services/<br/>rules, validation, commit"]
        repos["repositories/<br/>queries only"]
        models["models/<br/>SQLAlchemy, no logic"]
        clients["client/<br/>Discord HTTP"]
        exc["exceptions/<br/>English domain errors"]
    end
    db[(PostgreSQL)]
    discord{{Discord}}

    api --> services
    inter --> services
    sched --> services
    services --> repos --> models --> db
    services --> clients --> discord
    services -. "raise" .-> exc
    exc -. "JSON {error, code}" .-> api
```

| Layer | Location | Does | Never |
| --- | --- | --- | --- |
| [Models](models.md) | `core/models/` | Columns, relationships, constraints; serialisation through `SerializableMixin` | Business logic, Flask imports |
| [Repositories](repositories.md) | `core/repositories/` | Queries and CRUD over one model | Validation, business rules, Flask context, `commit()` |
| [Services](services.md) | `core/services/` | Every rule and validation; own the transaction (`commit()` here); enqueue Discord actions; raise domain exceptions | Read the Flask request or session |
| [Client](client.md) | `core/client/` | HTTP calls to Discord, retries, rate limits | Business logic; being called from the API (always through `DiscordService`) |
| [API](qm.md#the-rest-api-qmapi) | `qm/api/` | Parse the request, check access, call a service, serialise | Business logic |

- `core/` never imports from `qm/`. A rule the slash commands and the API both need lives in a
  service (for instance `GameService.register_self`), never in one of the callers.
- Services raise English exceptions from `core.exceptions`, each carrying an HTTP status and a
  stable `code`. `qm/api/errors.py` turns them into `{"error": …, "code": …, "details": …}`;
  the front words the error in French from its `code` and never shows the English message.
- Flask-only helpers shared by apps live in `core/web/`; Flask-free helpers in `core/utils/`.

## The Discord outbox

Nothing pushes state to Discord after a `commit()`: a crash between the two would leave Discord
and the database out of step. A service records the Discord action as a `discord_task` row in
the same transaction as the change, and the scheduler runs it.

```mermaid
sequenceDiagram
    participant S as Service (request)
    participant DB as PostgreSQL
    participant J as scheduler (every 5 s)
    participant D as Discord

    S->>DB: change (e.g. a registration)
    S->>DB: outbox.enqueue_grant_access(game_id, user_id)
    S->>DB: commit (both, or neither)
    J->>DB: claim the next due task (FOR UPDATE SKIP LOCKED, per-game order)
    J->>D: grant the channel access
    alt success
        J->>DB: task done
    else Discord error
        J->>DB: attempts + 1, next attempt later (backoff), dead-lettered at the limit
    end
```

- Payloads hold stable ids only; the task resolves the game's current channel and role when it
  runs, and does nothing for a game that disappeared meanwhile.
- Publishing a game enqueues one resumable `setup_game_resources` task (channel, role,
  announcement) that checkpoints each step. `GameService.discord_sync` reports it to the game
  page: `pending`, `failed` (the GM may retry) or `done`.
- Admins follow, retry or cancel tasks on the **File d'envoi Discord** page
  ([Admin Panel](../admin.md#discord-tasks)), and a dead letter queues an alert in the admins'
  todo (`alert_failed_tasks`, one waiting at a time, one an hour at most); a daily job
  (`DiscordReconcileService`) re-grants the channel access Discord lost track of.
- Reads (a member's roles, a profile) and messages a person wrote (an admin's message, a GM's notification)
  still call Discord inline. Tests run the queue with `service.outbox.drain()` and then assert the
  Discord mock.

## Live updates

When a commit touches a published game (the game, its sessions, its spectators, its Discord setup
task), `core/services/live_updates.py` publishes `{"game": <id>, "rev": <ms>}` on Redis: ORM flush
and commit listeners find the change, no service has to call anything. The `events` container
streams these signals to the open pages (`?game=<id>`, or `?list=games` for the lists), which
reload what they show through the API with their own token. Without `events` or Redis the pages
poll, as they do when the live switch is off.

## Repository layout

```text
core/        shared domain, no blueprints
  models/        SQLAlchemy models               → Models
  repositories/  queries                         → Repositories
  services/      business logic, transactions    → Services
  client/        Discord HTTP clients            → Client
  exceptions/    domain exceptions               → Exceptions
  utils/         Flask-free helpers              → Utils
  web/           Flask helpers (app base, Markdown, refresh cookie)
  logging_config/, extensions.py, permissions.py, bot.py   → Core infrastructure
qm/          the QuestMaster app: api/, discord_interactions.py, scheduler.py, cli.py
front/       shared/ (API client, generated schema.d.ts), qm/ (Vue pages), vitrine/ (Nuxt site)
assets/      design tokens, stylesheets, public images of the fronts
docker/      the `front` container's nginx config
deploy/      the host proxy's reference vhosts
migrations/  Alembic        config/  settings.py, constants.py
tests/       pytest, mirrors core/ and qm/        e2e/  Playwright
wsgi_qm.py   the API        asgi_events.py  live updates    scheduler_entrypoint.py  the jobs
```

## Where does a change go?

| Change | Where |
| --- | --- |
| A new rule, validation or side effect | A service in `core/services/`, with service tests |
| A new query | A repository method |
| A new endpoint | `qm/api/` (thin), its path in `docs/api/openapi.yml`, then `npm run front:types` |
| A new or changed page | `front/qm/` ([Fronts](fronts.md)) |
| Something Discord should reflect | An `outbox.enqueue_…` call before the service's `commit()` |
| A periodic job | `qm/scheduler.py`, its logic in a service |
| A public site page or its data | `front/vitrine/`, reading `/api/v1/public/` (`qm/api/public_site.py`) |
| A column | The model, an Alembic migration in `migrations/` |

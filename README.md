# QuestMaster

[![CI](https://github.com/Club-JDR/questmaster/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Club-JDR/questmaster/actions/workflows/ci.yml)
[![Quality Gate Status](https://sonarcloud.io/api/project_badges/measure?project=Club-JDR_questmaster&metric=alert_status)](https://sonarcloud.io/dashboard?id=Club-JDR_questmaster)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.14](https://img.shields.io/badge/python-3.14-blue.svg)](https://www.python.org/downloads/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

The Club JDR booking app for roleplaying sessions.

This app is meant for GMs to create new Games with all the details (name, type, number of players, date and time of the sessions etc..) and for players to be able to register for the games. It interacts with the Discord server to automatically create roles and channels for the games.

The repository also hosts the club's public site ([club-jdr.fr](https://club-jdr.fr), `vitrine/`): a second Flask app sharing the same domain package (`core/`), database and design system. Its pages, news articles and media library are edited from the QuestMaster admin.

## Project structure

```text
assets/               # Frontend source (CSS, JS entry points — built by Vite)
core/                 # Shared domain, reusable by every Flask app
  models/             #   SQLAlchemy models with serialization support
  repositories/       #   Data access layer (queries, generic CRUD)
  services/           #   Business logic layer (transactions, validation)
  client/             #   External service clients (Discord API)
  utils/              #   Flask-free helpers (embeds, form parsers, filters, French dates, media URLs)
  web/                #   Shared Flask helpers (base app, assets, markdown) + Jinja macros (club header)
  exceptions/         #   Structured exception hierarchy
  logging_config/     #   Logging setup (filters, formatters, handlers)
  extensions.py       #   Flask extensions (db, migrate, csrf, cache, oauth)
  permissions.py      #   Delegable capability catalog
  bot.py              #   Discord bot instance
qm/                   # QuestMaster Flask application
  views/              #   Flask blueprints (thin controllers), incl. the admin (and site CMS)
  api/                #   REST API blueprints
  templates/          #   Jinja2 templates
  static/             #   Images and legacy JS; built assets output to static/dist/
  scheduler.py        #   APScheduler background jobs
  cli.py              #   Flask CLI commands
vitrine/              # Club JDR public site (club-jdr.fr), its own Flask app
  views.py            #   Home, news, editable pages, previews, sitemap, media, redirects
  filters.py          #   Locale-independent French date filters
  templates/          #   Jinja2 templates ("Panorama" design)
  static/             #   Brand images; built assets output to static/dist/
tests/                # Pytest test suite (mirrors core/, qm/ and vitrine/)
migrations/           # Alembic database migrations
config/               # App configuration
  settings.py         #   Flask settings (from environment variables)
  constants.py        #   Enums, Discord settings, pagination, routes
wsgi_qm.py            # QuestMaster entry point
wsgi_vitrine.py       # Public site entry point
```

## Documentation

Full documentation is available at [club-jdr.github.io/questmaster](https://club-jdr.github.io/questmaster/), including a [getting started guide](https://club-jdr.github.io/questmaster/getting-started/) for setting up a local development environment.

To preview the docs locally:

```sh
uv sync --extra docs
uv run mkdocs serve
```

## Contributing

Contributions are welcome! You can help by:

- Opening a [bug report](https://github.com/Club-JDR/questmaster/issues/new?template=bug_report.md) or a [feature request](https://github.com/Club-JDR/questmaster/issues/new?template=feature_request.md).
- Picking up an open issue and submitting a pull request.

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines on code style, architecture, and submitting changes.

If you're just looking to play tabletop RPGs with us, that's also fine, just head over to [club-jdr.fr](https://club-jdr.fr).

## Roadmap

This roadmap isn't a Product roadmap. It doesn't include feature requests or bugfixes, only
tech stack improvements.

The **North Star** is an **API-first backend with a separate frontend**: move the UI out of
Flask into a standalone SPA (Vue.js is the default candidate) that consumes the `/api/v1/` REST
API, page by page, leaving Flask as an API-only backend once the SPA reaches feature parity
with the server-rendered templates.

- **Logging** — persistent app logs with an admin browsing page and redaction. ✅ _Done._
- **REST API write layer** — complete the write API (game lifecycle & registration, admin
  endpoints) on top of the existing read API, every endpoint reusing the `core/` services and
  shipped with tests and OpenAPI docs (~90% coverage). Game CRUD is done; lifecycle and admin
  endpoints remain.
- **Frontend extraction** — scaffold the SPA (Vite, the club design system's tokens and
  DaisyUI themes), then move pages one at a time once the API covers them, retiring each
  server-rendered page as its replacement ships.
- **Full-stack E2E testing** — run the complete stack via docker-compose and drive it with a
  browser E2E suite (Playwright) wired into CI.
- **Performances** — eliminate N+1 queries, add indexes, and layer caching (repository →
  service → view) before the SPA drives heavier API traffic.

Smaller self-contained improvements (Discord role/channel colour on game-type change, a Discord
slash-command "sidekick" bot) can ship alongside the roadmap above.

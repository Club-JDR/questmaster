# QuestMaster

[![CI](https://github.com/Club-JDR/questmaster/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Club-JDR/questmaster/actions/workflows/ci.yml)
[![Quality Gate Status](https://sonarcloud.io/api/project_badges/measure?project=Club-JDR_questmaster&metric=alert_status)](https://sonarcloud.io/dashboard?id=Club-JDR_questmaster)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.14](https://img.shields.io/badge/python-3.14-blue.svg)](https://www.python.org/downloads/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

The Club JDR booking app for roleplaying sessions.

This app is meant for GMs to create new Games with all the details (name, type, number of players, date and time of the sessions etc..) and for players to be able to register for the games. It interacts with the Discord server to automatically create roles and channels for the games.

The repository also hosts the club's public site ([club-jdr.fr](https://club-jdr.fr), `front/vitrine/`): a server-rendered Nuxt app reading QuestMaster's anonymous `/api/v1/public/`, on the same design system. Its pages, news articles and media library are edited from the QuestMaster admin.

## Project structure

```text
assets/               # Design tokens, stylesheets and public images of the fronts
core/                 # Shared domain, reusable by every Flask app
  models/             #   SQLAlchemy models with serialization support
  repositories/       #   Data access layer (queries, generic CRUD)
  services/           #   Business logic layer (transactions, validation)
  client/             #   External service clients (Discord API)
  utils/              #   Flask-free helpers (embeds, form parsers, filters, French dates, media URLs)
  web/                #   Shared Flask helpers (base app, markdown, refresh cookie)
  exceptions/         #   Structured exception hierarchy
  logging_config/     #   Logging setup (filters, formatters, handlers)
  extensions.py       #   Flask extensions (db, migrate, cache)
  permissions.py      #   Delegable capability catalog
  bot.py              #   Discord bot instance
qm/                   # QuestMaster Flask application (no page: API only)
  api/                #   REST API blueprints (thin controllers)
  discord_interactions.py # Slash-command endpoint
  scheduler.py        #   APScheduler background jobs
  cli.py              #   Flask CLI commands
front/                # Vue fronts (TypeScript)
  qm/                 #   QuestMaster's pages (static build, `front` container)
  vitrine/            #   Club JDR public site (club-jdr.fr), Nuxt, server-rendered
  shared/             #   API client, generated API types, shared components
docker/front/         # nginx configuration of the `front` container
tests/                # Pytest test suite (mirrors core/ and qm/)
migrations/           # Alembic database migrations
config/               # App configuration
  settings.py         #   Flask settings (from environment variables)
  constants.py        #   Enums, Discord settings, pagination, routes
wsgi_qm.py            # QuestMaster entry point
asgi_events.py        # Live game updates (server-sent events, `events` container)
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

The **North Star**, an **API-first backend with a separate frontend**, is reached: QuestMaster is
a Vue 3 front (`front/qm/`) on the `/api/v1/` REST API, in separate containers, and the public site
a Nuxt app on the same API.

- **Logging** — persistent app logs with an admin browsing page and redaction. ✅ _Done._
- **REST API write layer** ✅ _Done._
- **Frontend extraction** ✅ _Done._
- **Full-stack E2E testing** (Playwright, in CI) ✅ _Done._
- **Performances** ✅ _Done._

Smaller self-contained improvements (Discord role/channel colour on game-type change, a Discord
slash-command "sidekick" bot) can ship alongside the roadmap above.

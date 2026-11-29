# QuestMaster

QuestMaster is a platform for managing tabletop RPG games (e.g. D&D 5e), built for [Club JDR](https://club-jdr.fr).

It lets Game Masters create games with all the details — name, system, number of players, session dates — and lets players browse and register for them. The app integrates with Discord to automatically manage roles, channels, and notifications.

## Key features

- **Discord authentication** — users log in with their Discord account.
- **Game management** — GMs create and manage one-shots or campaigns.
- **Session tracking** — schedule sessions with calendar events.
- **Personal dashboard** — an agenda-first landing page with each user's upcoming sessions and play statistics.
- **Achievements** — trophy system for players and GMs.
- **Discord integration** — automatic role and channel management on the server.
- **Public site** — the same repository hosts [club-jdr.fr](https://club-jdr.fr) (`front/vitrine/`), a server-rendered Nuxt app reading QuestMaster's anonymous public API; its pages, news and media are edited from the [admin panel](admin.md#public-site-content).

## Quick links

- [Getting Started](getting-started.md) — set up a local development environment.
- [Architecture](architecture/overview.md) — the containers, a request's path, the backend layers and the Discord outbox, then the fronts, the `qm/` app and the `core/` reference.
- [Deployment](deployment.md) — the production stack, the host proxy, each container's variables, logs and backups.
- [Contributing](contributing.md) — guidelines for contributing to the project.
- [GitHub Repository](https://github.com/Club-JDR/questmaster)

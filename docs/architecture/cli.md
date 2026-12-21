# CLI Commands

QuestMaster exposes Flask CLI commands for common setup tasks. They are registered in `core/extensions.py` and `qm/cli.py`, and available via `flask <command>`.

## Available Commands

| Command | Description |
| --- | --- |
| `flask seed-trophies` | Seed the database with the default set of trophies |
| `flask setup-test-db` | Initialize and seed a test database (skips if already initialized) |
| `flask sync-discord-commands` | Register/update the guild's Discord slash commands (see [Discord Bot](../discord-bot.md)) |
| `flask sync-help-guide [--check]` | Copy the user guide (`qm/help/*.md`) to the help centre's table, run at each start of `back`; `--check` only reports the files' errors |
| `flask clear-cache [target]` | Clear cached `Flask-Caching` data — the whole backend by default, or a single named target |
| `flask drain-discord-outbox [--batch-size N]` | Run the due [Discord outbox](../admin.md#discord-tasks) tasks once (for a process without the scheduler) |
| `flask reconcile-game-access` | Compare live games' players with Discord now and queue the missing channel grants (the daily job's check; run the outbox after it) |
| `flask purge-inactive-members [--apply] [--force]` | List the members inactive for three years, or delete their data as the daily job does (see [Inactive members](../admin.md#inactive-members)) |
| `flask delete-member <Discord id> [--apply]` | Check that a member can be deleted on request, or delete their data |

## Usage

```bash
# Seed trophies into the database
flask seed-trophies

# Set up a fresh test database
flask setup-test-db

# Register the Discord slash commands with the guild
flask sync-discord-commands

# Clear the entire cache backend (default target)
flask clear-cache

# Clear a single cached surface instead
flask clear-cache club-stats

# Push the queued Discord actions now (no scheduler running locally)
flask drain-discord-outbox
```

### `clear-cache` targets

Useful after a bad deploy, a manual DB fix that bypassed a service's own
`cache.delete_memoized()` calls, or during local debugging. `target` defaults
to `all` (flushes the whole configured cache backend — scoped to
QuestMaster's own keys via `CACHE_KEY_PREFIX`, so this is safe to run in
production without affecting other apps sharing the same Redis instance) or
one of:

| Target | Clears |
| --- | --- |
| `systems` | `SystemService.get_all` (the systems list) |
| `vtts` | `VttService.get_all` (the VTT list) |
| `club-stats` | `StatsService`'s club statistics behind `/stats/` and `GET /api/v1/stats/` (every period) |
| `badges` | `TrophyService`/`SpecialEventService` badge leaderboards (global + per-event) behind `GET /api/v1/leaderboards/` and `/special-events/<id>/leaderboard/` (the `/badges/classement/` page) |
| `stats` | `StatsService`'s per-user dashboard stats (all users and periods at once) |
| `discord` | `DiscordService`'s cached guild role count |

Each target dispatches to the owning service's own `clear_cache()`/
`invalidate_all()` method (`qm.cli.clear_cache_target()`), so
`qm/cli.py` stays a thin caller rather than duplicating invalidation
logic. The same dispatch backs the "Cache" panel on the admin settings page
(`/admin/settings/`), for admins who'd rather not use the CLI.

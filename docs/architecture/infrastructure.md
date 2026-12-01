# Core infrastructure

The modules at the top of `core/` that every layer leans on: the Flask extensions, the
permission catalog, logging and the Discord bot instance. Flask helpers for building an app live
in `core/web/` ([Utils](utils.md#web-helpers-coreweb)).

| Module | What |
| --- | --- |
| `core.extensions` | The shared extension instances, `db` (Flask-SQLAlchemy), `migrate` (Alembic through Flask-Migrate) and `cache` (Flask-Caching on Redis), and the `flask seed-trophies` / `flask setup-test-db` commands |
| `core.permissions` | The fixed catalog of grantable admin capabilities (`PERMISSIONS`, `PERMISSION_KEYS`). Keys live in code as constants (`USERS_VIEW`, `SITE_PUBLISH`…), which the API's `api_permission_required(KEY)` decorators and `has_permission` calls reference; who holds what lives in the database (`PermissionGrant`, `PermissionService`). Managing grants is no capability: it stays with the admins |
| `core.logging_config` | `configure_logging()`: stdout (human or JSON, `QM_LOG_FORMAT`), the `app_log` table from `QM_DB_LOG_LEVEL` up, an optional Discord webhook for `CRITICAL`; secrets redacted and request context added on every handler. The database and webhook handlers write from a background thread, never the request's |
| `core.bot` | The process-wide Discord client (`set_bot` at app start, `get_bot` in `DiscordService`) |

Logging variables and the admin log page: [Getting Started](../getting-started.md#logging-optional).

## API Reference

### Extensions

::: core.extensions
    options:
      show_root_heading: false
      members_order: source

### Permissions

::: core.permissions
    options:
      show_root_heading: false
      members_order: source

### Logging

::: core.logging_config
    options:
      show_root_heading: false
      members_order: source

::: core.logging_config.filters
    options:
      show_root_heading: true
      members_order: source

::: core.logging_config.formatters
    options:
      show_root_heading: true
      members_order: source

::: core.logging_config.handlers
    options:
      show_root_heading: true
      members_order: source

### Discord bot instance

::: core.bot
    options:
      show_root_heading: false
      members_order: source

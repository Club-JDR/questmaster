# Utils

The utils layer lives in `core/utils/` and provides **helper functions** shared across the application.

## Overview

| Module | Description |
| --- | --- |
| `form_parsers` | Extract classification scores, ambience, and restriction tags from form-shaped mappings |
| `game_embeds` | Build Discord embed dictionaries for announcements, sessions, registrations, and alerts |
| `game_filters` | Paginated game search with multi-checkbox filters and status-based visibility rules |
| `game_form_defaults` | Whitelist/validators for per-user game-form defaults and the existing/cloned-game > user default > app default resolver |
| `logger` | Request-aware logging with trace IDs and game event convenience wrapper |
| `dates` | French day and month names whatever the process locale (`strftime_fr`, `format_local_fr`) |
| `media` | Public URLs and `srcset` of media library files (Flask-free, shared by both apps) |
| `preview` | Signed, expiring tokens for public site draft previews (built by the admin, checked by the site) |
| `scheduling` | Time-window overlap checks |
| `stats_period` | Statistics periods (`month`, `year`, `all`): `validate_period` for user input, `resolve_period` to the Europe/Paris calendar window and chart granularity |
| `timezone` | The UTC ↔ Europe/Paris boundary (`to_utc`, `to_local`, wall-clock parsing) |
| `discord_components` | Validate and build Discord link buttons |

## Web helpers (`core/web/`)

Flask helpers shared by every app (QuestMaster and the public site):

| Module | Description |
| --- | --- |
| `app` | `create_base_app(__name__, upload_endpoints=...)`: what both app factories share (settings, logging, trace ID, autoescape, shared templates, database, cache, CSRF, upload size limit, ProxyFix); `skip_user_profile_lookups(app, when=...)`: show stored user names instead of fetching Discord profiles (QuestMaster admin, every public site request) |
| `assets` | Resolve hashed Vite bundle URLs from the app's manifest (`asset`, `asset_css`) |
| `markdown` | Render Markdown to sanitized HTML (`markdown-it-py` + `nh3`): a strict profile for member text, a richer one (HTML, images, tables, table of contents) for site content |
| `brand` | Read the design tokens published by the frontend build (admin *Charte graphique* page) |
| `templates` | `register_shared_templates(app)`: load the shared Jinja macros of `core/web/templates/` (club header) |

## API Reference

::: core.utils
    options:
      show_root_heading: false
      members_order: source

### Web helpers

::: core.web.app
    options:
      show_root_heading: true
      members_order: source

::: core.web.assets
    options:
      show_root_heading: true
      members_order: source

::: core.web.markdown
    options:
      show_root_heading: true
      members_order: source

::: core.web.brand
    options:
      show_root_heading: true
      members_order: source

::: core.web.templates
    options:
      show_root_heading: true
      members_order: source

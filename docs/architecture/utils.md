# Utils

The utils layer lives in `core/utils/` and provides **helper functions** shared across the application.

## Overview

| Module | Description |
| --- | --- |
| `form_parsers` | Extract classification scores, ambience, and restriction tags from form-shaped mappings |
| `game_embeds` | Build Discord embed dictionaries for announcements, sessions, registrations, and alerts |
| `game_form_defaults` | Whitelist/validators for per-user game-form defaults and the new game's user default > app default resolver |
| `logger` | Request-aware logging with trace IDs and game event convenience wrapper |
| `dates` | French day and month names whatever the process locale (`strftime_fr`, `format_local_fr`) |
| `media` | Public URLs and `srcset` of media library files (Flask-free, shared by both apps) |
| `preview` | Signed, expiring tokens for public site draft previews (built by the admin, checked by the site) |
| `scheduling` | Time-window overlap checks |
| `stats_period` | Statistics periods (`month`, `year`, `all`): `validate_period` for user input, `resolve_period` to the Europe/Paris calendar window and chart granularity |
| `timezone` | The UTC ↔ Europe/Paris boundary (`to_utc`, `to_local`, wall-clock parsing) |
| `discord_components` | Validate and build Discord link buttons |

## Web helpers (`core/web/`)

Flask helpers:

| Module | Description |
| --- | --- |
| `app` | `create_base_app(__name__, upload_endpoints=...)`: the base of an app factory (settings, logging, trace ID, database, cache, upload size limit, ProxyFix); `set_request_profile_lookup(app, mode_for)`: how users loaded during a request resolve their Discord profile, never through Discord (`CACHED`: Redis only, every QuestMaster request; `OFF`: stored names) |
| `markdown` | Render Markdown to sanitized HTML (`markdown-it-py` + `nh3`): a strict profile for member text, a richer one (HTML, images, tables, table of contents) for site content |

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

::: core.web.markdown
    options:
      show_root_heading: true
      members_order: source

    options:
      show_root_heading: true
      members_order: source

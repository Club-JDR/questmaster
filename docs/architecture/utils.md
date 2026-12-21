# Utils

The utils layer lives in `core/utils/` and provides **helper functions** shared across the application.

## Overview

| Module | Description |
| --- | --- |
| `form_parsers` | Extract classification scores, ambience, and restriction tags from form-shaped mappings |
| `game_embeds` | Build Discord embed dictionaries for announcements, sessions, registrations, and alerts |
| `game_form_defaults` | Whitelist/validators for per-user game-form defaults and the new game's user default > app default resolver |
| `logger` | Request-aware logging with trace IDs and game event convenience wrapper |
| `dates` | French day and month names whatever the process locale (`strftime_fr`) |
| `media` | Public URLs and `srcset` of media library files (Flask-free, shared by both apps) |
| `preview` | Signed, expiring tokens for public site draft previews (built by the admin, checked by the site) |
| `redis_client` | `cache_redis(config)`: the process's client of the cache's Redis server (short timeouts), for the code that talks to Redis directly (rate limits, live updates, redirect hits, profile queue); `REDIS_ERRORS`, what "Redis out of reach" raises |
| `scheduling` | Time-window overlap checks |
| `stats_period` | Statistics periods (`month`, `year`, `all`): `validate_period` for user input, `resolve_period` to the Europe/Paris calendar window and chart granularity |
| `timezone` | The UTC ↔ Europe/Paris boundary (`to_utc`, `to_local`, wall-clock parsing); `format_local` (Paris time, French names), `format_human` (Discord's « Sam 19/12 - 14h00 ») |
| `discord_components` | Validate and build Discord buttons and forms' fields |
| `discord_interaction` | Read a click or a form sent by Discord, word the answer (private message, form, message updated) |
| `decision_message`, `todo_message` | What Discord shows of an admins' vote, of an admin task |
| `help_message` | What Discord shows of the help centre: the FAQ channel's messages, an answer, `/aide`'s results |
| `help_text` | What the search reads of an article, a question's words, the club's synonyms, a guide file's header |
| `rules_message` | What Discord shows of the rules: the channel's messages, an article in full |
| `command_links` | Slash commands written as code in a page's HTML (`/signaler`) linked to their help, `#commande-<name>`, with a tooltip |
| `discord_channels` | Channels named in a text as `<#id|Label>`: `<#id>` for Discord (`mention_channels`), a link labelled for a page (`link_channels`) |
| `post_message` | What Discord shows of an article of the public site |
| `post_placeholders` | The placeholders of the article templates, and the month's games, events and figures in Markdown |
| `url` | `is_https`: check an address someone typed; `post_path`: an article's address on the site |
| `discord_invite` | Discord invite codes and links (`parse_invite_code`, `invite_url`) |

## Web helpers (`core/web/`)

Flask helpers:

| Module | Description |
| --- | --- |
| `app` | `create_base_app(__name__, upload_endpoints=...)`: the base of an app factory (settings, logging, trace ID, database, cache, upload size limit, ProxyFix); `set_request_profile_lookup(app, mode_for)`: how users loaded during a request resolve their Discord profile, never through Discord (`CACHED`: Redis only, every QuestMaster request; `OFF`: stored names) |
| `markdown` | Render Markdown to sanitized HTML (`markdown-it-py` + `nh3`): a strict profile for member text, a richer one (HTML, images, tables, table of contents) for site content |
| `refresh_cookie` | The API's refresh-token cookie (`HttpOnly`, `SameSite=Strict`, scoped to `/api/v1/auth/`, `__Secure-` prefixed when Secure): set, clear, name |

## API Reference

::: core.utils
    options:
      show_root_heading: false
      members_order: source
      members:
        - get_app_version

::: core.utils.dates
    options:
      show_root_heading: true
      members_order: source

::: core.utils.discord_components
    options:
      show_root_heading: true
      members_order: source

::: core.utils.discord_invite
    options:
      show_root_heading: true
      members_order: source

::: core.utils.form_parsers
    options:
      show_root_heading: true
      members_order: source

::: core.utils.game_embeds
    options:
      show_root_heading: true
      members_order: source

::: core.utils.game_form_defaults
    options:
      show_root_heading: true
      members_order: source

::: core.utils.logger
    options:
      show_root_heading: true
      members_order: source

::: core.utils.media
    options:
      show_root_heading: true
      members_order: source

::: core.utils.preview
    options:
      show_root_heading: true
      members_order: source

::: core.utils.scheduling
    options:
      show_root_heading: true
      members_order: source

::: core.utils.stats_period
    options:
      show_root_heading: true
      members_order: source

::: core.utils.timezone
    options:
      show_root_heading: true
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

::: core.web.refresh_cookie
    options:
      show_root_heading: true
      members_order: source

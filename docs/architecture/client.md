# Client

The client layer lives in `core/client/` and provides **low-level HTTP clients** for external API integrations.

Clients:

- Handle HTTP requests, retries, and rate limiting
- Raise domain exceptions on failure (e.g. `DiscordAPIError`)
- Contain no business logic — that belongs in [services](services.md)

## Overview

| Client | Description |
| --- | --- |
| `Discord` | Low-level Discord REST API client with retry logic and rate-limit handling |
| `discord_oauth` | Discord OAuth2 for the server-side login (authorization code exchange, the member's identity); called by `ApiAuthService` only |
| `helloasso` (imported by path) | HelloAsso API v5: OAuth2 client-credentials token (cached), creates and reads checkout intents; raises `PaymentProviderError`, HelloAsso's own errors kept on it. Called by `MembershipService` only |
| `picture` | `download_picture`: a picture an admin chose by its address, to attach to a Discord message; https to public addresses only, no redirection, an image type, 10 MB and 20 s at most |
| `ProfileRefreshQueue` | Redis set of the users a request found missing from the profile cache; the scheduler refreshes them first (requests never call Discord) |

## API Reference

::: core.client
    options:
      show_root_heading: false
      members_order: source

::: core.client.discord_oauth
    options:
      show_root_heading: true
      members_order: source

::: core.client.profile_refresh_queue
    options:
      show_root_heading: true
      members_order: source

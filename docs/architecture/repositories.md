# Repositories

The repository layer lives in `core/repositories/` and handles **data access only** — queries, CRUD, and database interactions.

Repositories:

- Never contain business logic or validation
- Never access Flask context
- Never commit transactions (services own transaction boundaries)
- Inherit from a shared `BaseRepository` for common CRUD operations

## Overview

| Repository | Model | Description |
| --- | --- | --- |
| `BaseRepository` | — | Generic CRUD operations inherited by all repositories |
| `ChannelRepository` | [`Channel`](models.md#core.models.Channel) | Discord category management and size tracking |
| `GameRepository` | [`Game`](models.md#core.models.Game) | Game queries with filtering, search, pagination, and eager loading |
| `GameEventRepository` | [`GameEvent`](models.md#core.models.GameEvent) | Game audit log entry creation |
| `GameSessionRepository` | [`GameSession`](models.md#core.models.GameSession) | Session date range queries and conflict detection, reminders due, each published game's next session (`find_next_per_game`, the site's home page) |
| `GameViewerRepository` | [`GameViewer`](models.md#core.models.GameViewer) | Spectator follow-record lookups (by composite key) |
| `SpecialEventRepository` | [`SpecialEvent`](models.md#core.models.SpecialEvent) | Themed event retrieval with active/inactive filtering |
| `SystemRepository` | [`System`](models.md#core.models.System) | RPG system lookups, incl. GM run-history derived from game data |
| `UserSystemInterestRepository` | [`UserSystemInterest`](models.md#core.models.UserSystemInterest) | Declared-interest lookups (by composite key, and per system/role) |
| `TrophyRepository` | [`Trophy`](models.md#core.models.Trophy), [`UserTrophy`](models.md#core.models.UserTrophy) | Achievement data and leaderboard aggregations |
| `UserRepository` | [`User`](models.md#core.models.User) | User entity retrieval |
| `VttRepository` | [`Vtt`](models.md#core.models.Vtt) | Virtual tabletop platform lookups |
| `SettingRepository` | [`AppSetting`](models.md#core.models.AppSetting) | Runtime config override storage and lookups |
| `DiscordMessageRepository` | [`DiscordMessage`](models.md#core.models.DiscordMessage) | Admin-sent Discord message queries (search + pagination) |
| `DiscordTaskRepository` | [`DiscordTask`](models.md#core.models.DiscordTask) | Outbox queries: claim the next due task (`FOR UPDATE SKIP LOCKED`, per-game FIFO), admin list by status, retention pruning, the failed-tasks alert's throttle (`has_pending`, `last_done_at`, `latest_failed`) |
| `PermissionGrantRepository` | [`PermissionGrant`](models.md#core.models.PermissionGrant) | RBAC grant lookups and subject (role/user) resolution |
| `ApiRefreshTokenRepository` | [`ApiRefreshToken`](models.md#core.models.ApiRefreshToken) | Refresh-token lookup by hash (row-locked for rotation), revocation per family or per user, retention pruning |
| `AppLogRepository` | [`AppLog`](models.md#core.models.AppLog) | Application log queries (paginated/filtered, newest-first) and retention pruning |
| `InfractionRepository` | [`Infraction`](models.md#core.models.Infraction) | Moderation log queries (per user, severity filter, search + pagination) |
| `PageRepository` | [`Page`](models.md#core.models.Page) | Public site pages: published lookups by path, menu entries, sub-pages, parent choices |
| `PostRepository` | [`Post`](models.md#core.models.Post) | Public site news: published/recent/related articles |
| `MediaRepository` | [`Media`](models.md#core.models.Media) | Media library listing, image choices and reference counting (pages, posts, systems, VTTs) |
| `RedirectRepository` | [`Redirect`](models.md#core.models.Redirect) | Public site redirections, and the hits the scheduler adds to them |

## Modules outside the package exports

Imported by their path (`from core.repositories.kudos import ...`), not from `core.repositories`:

| Module | Class | Description |
| --- | --- | --- |
| `gratitude` | `GratitudeCampaignRepository`, `GratitudeLetterRepository` | Campaigns (listed, open now, due for delivery, by name); letters (a member's in a campaign, delivered to a member, a campaign's by moderation status, counts) and `delivered_to_receiver`, the condition the kudos toasts share |
| `kudos` | `KudosRepository` | Kudos received and sent (by date, game or the other member's name), given to one member, unseen, counts |
| `membership` | `MembershipTierRepository`, `MembershipRepository` | A season's open tier; a member's membership, a season's list (paginated, or whole for the export), payments by checkout intent, pending checkouts to sync, the memberships past their season or still holding an old identity, and the eligibility checks (game badge, recent infraction) |
| `member_purge` | `MemberPurgeRepository` | The inactivity purge's queries: last activity, and every row referring to a member (written on tables, never on loaded users) |
| `project` | `ProjectRepository`, `ProjectKindRepository` | The admins' projects by list (open, followed, awaiting the caller's answer, on hold, ended), type and text, their counts, the validations to answer, the validations whose day has passed (`validations_due`), the year's projects, dated tasks and deadlines (statistics), the open ones with a post (reminders), the admins seen; the types by name |
| `decision` | `DecisionRepository` | The admins' votes: a page, those whose end has come, one locked while a vote is counted |
| `help` | `HelpArticleRepository`, `HelpUnansweredSearchRepository`, `HelpDiscordMessageRepository` | The help centre: articles in order, by slug, the guide's, those for the FAQ channel, the featured ones, the French full-text search (title and wordings weigh most); the unanswered searches; the FAQ channel's messages |
| `rules` | `RuleArticleRepository`, `RuleVersionRepository`, `RuleAcceptanceRepository`, `RulesDiscordMessageRepository` | The rules: a document's draft in order, its version in force, the last version a member accepted; the rules channel's messages |
| `post_template` | `PostTemplateRepository` | The site's article templates, by name, and the monthly one |
| `todo` | `TodoRepository`, `TodoReplyRepository`, `TodoTemplateRepository`, `TodoRecapRepository` | The admins' tasks: a view's page (`TodoFilters`), counts, who finished them, all the open ones (reminders), the one made from a message, the open alert, those to delete, one locked for a write; each admin's usual reply; the templates; the monthly counts |
| `list_filters` | — | The admin lists' filter dataclasses (`GameEventFilters`, `DiscordTaskFilters`, `DiscordMessageFilters`, `ContentFilters`, `Bounds`) and the query helpers they share |

## API Reference

::: core.repositories
    options:
      show_root_heading: false
      members_order: source

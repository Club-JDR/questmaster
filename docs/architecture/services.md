# Services

The service layer lives in `core/services/` and contains **all business logic**. Services are the primary place for new logic in QuestMaster.

Services:

- Own transaction boundaries
- Perform validation and enforce business rules
- Raise domain-specific exceptions from `core.exceptions`
- Call repositories for data access
- Never access Flask `request` or `session` directly
- Never call Discord after `commit()` to push state: enqueue the action in the
  [Discord outbox](../admin.md#discord-tasks) before committing
  (`self.outbox.enqueue_game_embed(...)`, `enqueue_grant_access(...)`, ...). Only reads and
  person-composed messages call Discord inline; `publish()` enqueues one resumable
  `setup_game_resources` task (see `GameService.discord_sync`)

## Overview

| Service | Repository | Model | Description |
| --- | --- | --- | --- |
| `ChannelService` | [`ChannelRepository`](repositories.md#core.repositories.ChannelRepository) | [`Channel`](models.md#core.models.Channel) | Category management: size tracking/reconciliation, creating and auto-provisioning categories, and Discord channel cleanup |
| `DiscordService` | [`Discord`](client.md#core.client.Discord) (client) | — | Discord API wrapper with dependency injection for testability |
| `DiscordCommandService` | [`GameRepository`](repositories.md#core.repositories.GameRepository) (via `GameService`) | — | Dispatch Discord slash commands to QuestMaster actions (see [Discord Bot](../discord-bot.md)) |
| `DiscordOutboxService` | [`DiscordTaskRepository`](repositories.md#core.repositories.DiscordTaskRepository) | [`DiscordTask`](models.md#core.models.DiscordTask) | Transactional Discord outbox: `enqueue*` adds tasks to the caller's transaction (no commit); `drain` (scheduler) runs them in per-game order with retries and dead-lettering; retry/cancel/prune for the admin page (see [File d'envoi Discord](../admin.md#discord-tasks)); one alert about failed tasks to the admins at a time, an hour apart |
| `DiscordMessageService` | [`DiscordMessageRepository`](repositories.md#core.repositories.DiscordMessageRepository) | [`DiscordMessage`](models.md#core.models.DiscordMessage) | Compose/send/edit admin Discord messages (Discord-first, then persist) |
| `GameService` | [`GameRepository`](repositories.md#core.repositories.GameRepository), [`GameViewerRepository`](repositories.md#core.repositories.GameViewerRepository) | [`Game`](models.md#core.models.Game), [`GameViewer`](models.md#core.models.GameViewer) | Complete game lifecycle — creation, publishing, registration, archival, Discord sync — plus the self-service spectator follow/unfollow toggle. "Branching" a campaign into a quick replacement one-shot (see below) is pure composition over `create()`/`publish()`/`register_player()`; no dedicated method |
| `GameBroadcastService` | [`GameRepository`](repositories.md#core.repositories.GameRepository) | [`Game`](models.md#core.models.Game) | An admin's message to the channels of several games, one outbox task each (`send`) |
| `GamePauseService` | [`GameRepository`](repositories.md#core.repositories.GameRepository) | [`Game`](models.md#core.models.Game) | A campaign's pause: `pause` (until a day, or not), `resume`, `resume_due` (scheduler); its channel is told through the outbox, with a button to resume |
| `GameEventService` | [`GameEventRepository`](repositories.md#core.repositories.GameEventRepository) | [`GameEvent`](models.md#core.models.GameEvent) | Transaction-safe audit trail logging for games |
| `GameSessionService` | [`GameSessionRepository`](repositories.md#core.repositories.GameSessionRepository) | [`GameSession`](models.md#core.models.GameSession) | Session CRUD with conflict detection and validation; a `SessionChange(notify=True)` enqueues the session embed (`actor_id` logs the event, `commit=False` leaves the commit to the caller), `queue_reminders()` the 24 h reminders |
| `PermissionService` | [`PermissionGrantRepository`](repositories.md#core.repositories.PermissionGrantRepository) | [`PermissionGrant`](models.md#core.models.PermissionGrant) | RBAC: manage capability grants and resolve a user's effective (cached) permission set |
| `StatsService` | [`GameRepository`](repositories.md#core.repositories.GameRepository) | [`Game`](models.md#core.models.Game) | Per-user dashboard agenda (MJ/joueur·euse/spectateur·ice roles) and play statistics, and the club-wide `/stats/` figures (incl. sessions per type, games per system, GM ranking), each for a period: `month`, `year` or `all` (see `core/utils/stats_period.py`); cached per user/period and per period, JSON-serialisable |
| `SpecialEventService` | [`SpecialEventRepository`](repositories.md#core.repositories.SpecialEventRepository) | [`SpecialEvent`](models.md#core.models.SpecialEvent) | Special event CRUD with uniqueness validation |
| `SystemService` | [`SystemRepository`](repositories.md#core.repositories.SystemRepository), [`UserSystemInterestRepository`](repositories.md#core.repositories.UserSystemInterestRepository) | [`System`](models.md#core.models.System), [`UserSystemInterest`](models.md#core.models.UserSystemInterest) | Game system CRUD with cache invalidation, plus the public system page's matchmaking: GM run-history, declared player/GM interest lists, and the self-service interest toggle |
| `TrophyService` | [`TrophyRepository`](repositories.md#core.repositories.TrophyRepository) | [`Trophy`](models.md#core.models.Trophy) | Trophy awarding logic (unique vs. non-unique rules) and leaderboards (`get_badge_leaderboards`, cached serialised) |
| `UserService` | [`UserRepository`](repositories.md#core.repositories.UserRepository) | [`User`](models.md#core.models.User) | User retrieval, creation, Discord profile initialization, per-user game-form defaults, and admin [view-as](../admin.md#view-as-user-impersonation) target validation |
| `VttService` | [`VttRepository`](repositories.md#core.repositories.VttRepository) | [`Vtt`](models.md#core.models.Vtt) | Virtual tabletop CRUD with cache invalidation |
| `SettingsService` | [`SettingRepository`](repositories.md#core.repositories.SettingRepository) | [`AppSetting`](models.md#core.models.AppSetting) | Runtime config overrides (DB → env), the managed postable-channel list, and fully DB-managed operational settings (dashboard sizes, page size, role/category auto-provisioning thresholds, direct-permissions mode) |
| `ApiAuthService` | [`ApiRefreshTokenRepository`](repositories.md#core.repositories.ApiRefreshTokenRepository) | [`ApiRefreshToken`](models.md#core.models.ApiRefreshToken) | The API's browser sessions: server-side Discord login (authorization code flow, player role required), opaque rotating refresh tokens with reuse detection, admin view-as, revocation and pruning |
| `AppLogService` | [`AppLogRepository`](repositories.md#core.repositories.AppLogRepository) | [`AppLog`](models.md#core.models.AppLog) | Browse (paginated/filtered) and prune persisted application logs for the admin log viewer |
| `ModerationService` | [`InfractionRepository`](repositories.md#core.repositories.InfractionRepository) | [`Infraction`](models.md#core.models.Infraction) | Record, edit, delete and list moderation entries (admin `/admin/infractions/` and the `/avertir` slash command) |
| `ContentService` | [`PageRepository`](repositories.md#core.repositories.PageRepository), [`PostRepository`](repositories.md#core.repositories.PostRepository), [`RedirectRepository`](repositories.md#core.repositories.RedirectRepository) | [`Page`](models.md#core.models.Page), [`Post`](models.md#core.models.Post), [`Redirect`](models.md#core.models.Redirect) | Public site content: admin CRUD (slugs, publishing, one-level page tree, automatic redirects on moves) and the site's cached read side (menu, sitemap, redirects, previews) |
| `HomeContentService` | [`SettingRepository`](repositories.md#core.repositories.SettingRepository) | [`AppSetting`](models.md#core.models.AppSetting) | The public site's home page texts and donation link: defaults, limits, edits (the site then reloads its pages) |
| `MediaService` | [`MediaRepository`](repositories.md#core.repositories.MediaRepository) | [`Media`](models.md#core.models.Media) | Media library: content-checked uploads (images re-encoded to WebP variants, PDFs), descriptions, deletion of unreferenced files, and image-choice validation reused by systems, VTTs and site content |
| `ShowcaseService` | [`GameRepository`](repositories.md#core.repositories.GameRepository), [`SystemRepository`](repositories.md#core.repositories.SystemRepository), [`GameSessionRepository`](repositories.md#core.repositories.GameSessionRepository), [`MembershipRepository`](repositories.md#core.repositories.MembershipRepository) | — | QuestMaster highlights for the public site home page (open games with a seat left, each published game's next session, key figures including the season's members, Discord counts and invite, running special events), cached; the version of the site's cached pages (`get_pages_version`, `purge_site_pages` on a content edit, a tier change or the admin cache panel) |

## Services outside the package exports

These modules are imported by their path (`from core.services.rate_limit import ...`), not from
`core.services`:

| Module | Class | Description |
| --- | --- | --- |
| `age_bracket` | `AgeBracketService` | Members' age brackets: the welcome of a new member (`welcome`, `/accueillir`), the staff's change, the member's own one (entering or leaving 15-17 only asks the admins), who sees it (`seen_by`), the club's counts, the yearly task about the 15-17 |
| `discord_directory` | `DiscordDirectoryService` | The server's channels and roles by name for the admin pages' pickers: a copy in the cache, read from Discord only by the scheduler (job `refresh_discord_directory`, when over an hour old, missing or asked by « Relire »), the last copy kept when a read fails |
| `discord_reconcile` | `DiscordReconcileService` | Daily safety net of the outbox: compares live games' players with their Discord channel access and **enqueues** the missing grants (job `reconcile_game_access`, `flask reconcile-game-access`) |
| `gm_role` | `GmRoleService` | The GM role on Discord (`/role-mj`): asked for, taken or given as the setting says, the request a task of the admins (`ask`, `give`, `accept`) |
| `gratitude` | `GratitudeService` | Gratitude campaigns (create, change, delete without letters, counts) and letters: write (open campaign, another current member, once each, the campaign's limit and anonymity), rewrite (moderated again, the former text logged), withdraw, approve or reject, deliver (scheduler at `delivers_at`, or an admin once closed; announced in the members' channel through the outbox), the letters delivered to a member |
| `kudos` | `KudosService` | Kudos between table-mates (a past session of a non-draft game together, once per game): private (the receiver or a moderator reads them, the giver their own; others the count only): received and sent lists, leave, rewrite and withdraw (the former message logged for moderation; or a moderator removes), report (a task of the admins), toasts |
| `live_updates` | `LiveUpdateService` | Live updates: ORM flush/commit listeners publish `{"game", "rev"}` on Redis once a change to a published game is committed (`queue_game_change` for a change outside the ORM); the `events` container streams them |
| `membership` | `MembershipService` | Joining the club: the member's overview (season to join, eligibility), the HelloAsso checkout (rules accepted, donation), its confirmation by the webhook, the return page and the hourly sync (`sync_pending`), the tiers, the season's list and CSV export, manual entries and corrections (`add_member`, `update_member`; the role follows the status) (admin); activation enqueues the season role and the welcome, a refund takes it back; the season end (`expire_ended` after a grace month, `erase_old_identities` after three years); a season's first tier is announced to the members |
| `member_purge` | `MemberPurgeService` | Deletes a member's data three years after their last activity (daily job, `flask purge-inactive-members`) or on request (`flask delete-member`); their games stay, attributed to a former member |
| `player_preferences` | `PlayerPreferenceService` | A member's player preferences (systems as player interests, ambiences, VTTs, availability windows) and the games list's "fits me" filter they make (`fit_filter`) |
| `profile_facts` | `ProfileFactsService` | What members say of themselves, optional and private unless shown: gender, experience of tabletop RPGs; the club's counts |
| `profile` | `ProfileService` | A member's profile for the other members: interests, current games, badges, how many kudos, statistics and network, and what the viewer shares with them; composes the services that own each part |
| `quick_search` | `QuickSearchService` | The header's quick search: one term against games, GMs, members (logged in only), systems, events, badges and help articles |
| `rate_limit` | `RateLimitService` | Fixed-window limits counted in Redis, shared by every worker (auth endpoints, alerts, GM notifications, Discord setup retries); without Redis nothing is limited |
| `redirect_hits` | `RedirectHitService` | Counts each served redirection in Redis (`record`, best effort) and adds the counts to `Redirect.hits` (`flush`, scheduler) |
| `saved_search` | `SavedSearchService` | A member's named, ordered searches of the games list (stored on the user) |
| `scheduler_heartbeat` | `SchedulerHeartbeatService` | The scheduler's heartbeat in Redis: each outbox drain `beat()`s, the API reads `health()` (`/health/scheduler/`: `ok`, `stale` after 2 minutes, `missing`, `error`) |
| `project_milestone` | `ProjectMilestoneService` | The milestones of an open project: add, change, check, remove |
| `project_reminder` | `ProjectReminderService` | The projects' daily reminders at the hour set: milestones near or past their day, validations due the next day, idle posts (reads each post's last messages) |
| `project_stats` | `ProjectStatsService` | The projects' figures of a calendar year, in all and per type: opened, finished, abandoned, median duration, milestones met |
| `project_validation` | `ProjectValidationService` | A project's requests for the admins' opinion (consultation, validation): ask, answer (from QM or the post's buttons; an objection's reason posted), close a consultation with its conclusion, count a validation with the decisions' rules frozen when asked (by its lead, once every admin answered if so set, or after its day: `close_due`), write a counted validation's conclusion later (`conclude`); an ending project closes its open request, uncounted (`ProjectService`) |
| `project_progress` | `ProjectProgressService` | An open project put on hold with what it waits for, resumed, or its news shared: each posted in its post under the admin's name and kept in its log |
| `project` | `ProjectService` | The admins' projects and their types: create (or bring in a forum post), change, end, reopen, follow; the post and its tags follow through the outbox (`project_discord`) |
| `decision` | `DecisionService` | The admins' votes: ask, vote, close or cancel (their author), close those whose end has come (`close_due`) or that every admin voted on (`close_complete`), list |
| `help` | `HelpService` | The help centre: read, search (for `/aide/`, the quick search and `/aide`), unanswered searches and « helped » counts (rate-limited), the FAQ's articles (write, order, delete), the search settings; the FAQ channel's sync is queued in the outbox |
| `help_guide` | `HelpGuideService` | The guide's files (`qm/help/`): check them, copy them to the table (`flask sync-help-guide`) |
| `help_discord` | — | `sync_help_faq`, the outbox task keeping the FAQ channel's messages |
| `help_interaction` | `HelpInteractionService` | `/aide` and the FAQ channel's « Réponse » buttons, answered inline |
| `rules` | `RulesService` | The rules: write the draft (add, change, order, remove), publish it as the next version (the channel's sync queued in the outbox), read the version in force, record a member's acceptance |
| `admin_waiting` | `AdminWaitingService` | What waits for an admin: the counts of the admin dashboard and of the menus' badges, each for those who may open its section |
| `rules_discord` | — | `sync_rules`, the outbox task keeping the rules channel's messages |
| `rules_interaction` | `RulesInteractionService` | The rules channel's « Détail » and « J'accepte » buttons, and the articles offered while `/avertir`'s `article` is typed (the planned sanction to admins only), answered inline |
| `discord_kept_channel` | `KeptChannel` | A channel whose messages the bot keeps by position, edited in place (the FAQ's, the rules') |
| `help_rules` | — | `index_rules`: the published rules' articles copied to the help centre at each publication, searched with the rest |
| `post_template` | `PostTemplateService` | The site's article templates: edit, fill for a month, draft the monthly news |
| `post_announcement` | `PostAnnouncementService` | An article's announcement on Discord: its channel, and those now due |
| `project_interaction` | `ProjectInteractionService` | `/projet` and its forms (a new project, or the forum post it is run in), admin role checked, answered inline |
| `decision_interaction` | `DecisionInteractionService` | `/decision`, its form and its message's buttons (admin role checked on each), answered inline |
| `interaction_actor` | — | Who clicks or sends a form on Discord: their admin role, their account |
| `todo` | `TodoService` | The admins' tasks: create, change, take, hand back, finish, reopen, comment, subtasks, each logged and mirrored on Discord through the outbox; the reports and alerts made tasks (`report`, `add_report`, `add_alert`), the reply to a member's message, the game system a task asked for (`system_created`); daily reminders (`remind_due`), retention (`prune`) |
| `todo_template` | `TodoTemplateService` | The templates of the common requests: kept by the admins, matched with a message or a report (`match`) |
| `welcome_interaction` | `WelcomeInteractionService` | « Accueillir » on a member's message: opens the welcome form inline (refused in a DM with the bot); the sent form runs `/accueillir` (`DiscordCommandService`) |
| `todo_interaction` | `TodoInteractionService` | The buttons and forms of the tasks' Discord messages, « Ajouter à la todo » on a member's message (admin role checked on each), answered inline |

## Branching a campaign into a one-shot

A GM whose campaign is paused (one player unavailable) can create a quick
replacement table for the rest of the group instead of retyping a new
announcement and the roster by hand ("One-shot ponctuel"). It composes
`GameService` calls, driven by the Vue front's game form and game page:

1. **Entry point**: the game page's "Cloner" action is replaced by
   "One-shot ponctuel" for a published (non-draft, non-archived) campaign:
   `GameService.ensure_branchable` (`GameNotBranchableError`, 409, otherwise).
   Branching a one-shot into another one-shot is just "Cloner".
2. **Minimal form**: `GET /games/<slug>/branch-defaults/` serves
   `GameService.branch_defaults`: the caller's new-game defaults
   (`new_game_defaults`), **not** the campaign's own content, unlike "Cloner",
   seeded with `type="oneshot"`, the campaign's `system`/`vtt`,
   `party_selection=True` (GM-curated, not open self-registration), and
   `party_size` = the campaign's current headcount (the normal default when
   it has none).
3. **Creation**: the form calls `POST /games/` (draft) then
   `POST /games/<slug>/publish/` with `silent: true`: resources (channel,
   role, first session) are set up, nothing is posted to the public
   announcements channel and the game lands `closed` to registration. The
   GM decides when to actually open/announce it.
4. **Roster carry-over**: the form lands on the new game's page with
   `?branch_from=<source_slug>`, which opens a checklist dialog for the GM,
   pre-checked with the campaign's current players. Confirming calls
   `POST /games/<new slug>/players/carry-over/` (`carry_over_players`:
   `register_player(..., force=True, skip_schedule_check=True)` for each kept
   player); resources already exist at this point, so they get real Discord
   channel access, not just a database record.

## API Reference

::: core.services
    options:
      show_root_heading: false
      members_order: source

::: core.services.discord_directory
    options:
      show_root_heading: true
      members_order: source

::: core.services.discord_reconcile
    options:
      show_root_heading: true
      members_order: source

::: core.services.live_updates
    options:
      show_root_heading: true
      members_order: source

::: core.services.member_purge
    options:
      show_root_heading: true
      members_order: source

::: core.services.rate_limit
    options:
      show_root_heading: true
      members_order: source

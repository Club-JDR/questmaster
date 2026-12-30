# QuestMaster app (`qm/`)

`qm/` is the Flask app built on `core/`: the REST API, the Discord interactions endpoint, the
scheduler and the CLI. It serves no page, no template and no static file; the pages are the Vue
front ([Fronts](fronts.md)). `core/` never imports from it.

| Module | Role |
| --- | --- |
| `__init__.py` | `create_app()`: the base app (`core.web.app.create_base_app`), CLI commands, the Discord bot client, the blueprints; starts the scheduler when `QM_RUN_SCHEDULER=1` |
| `api/` | The REST API, `/api/v1/` |
| `discord_interactions.py` | `POST /discord/interactions`, the slash commands and the buttons of the admins' tasks: [Discord Bot](../discord-bot.md) |
| `scheduler.py` | The background jobs (below) |
| `cli.py` | The `flask` commands and the slash command definitions: [CLI](cli.md) |
| `e2e.py` | Fixtures of the browser tests (`flask e2e-seed`…), registered only with `QM_E2E=1` |

Entry points at the repository root: `wsgi_qm.py` (gunicorn, the `back` container) and
`scheduler_entrypoint.py` (the `scheduler` container).

## The REST API (`qm/api/`)

`create_api_blueprint()` mounts one blueprint per area under `/api/v1/` (each listed in
`SUB_BLUEPRINTS`). Every path is documented in `docs/api/openapi.yml`, browsable in the
[API Reference](../api/reference.md).

| Module | Paths | Covers |
| --- | --- | --- |
| `health.py` | `/health/`, `/health/live/`, `/health/scheduler/` | Health check of the container; liveness without DB or Redis; the scheduler's heartbeat (503 when stale) |
| `auth.py` | `/auth/` | Discord login and callback, refresh, logout, admin view-as; the auth decorators |
| `games.py` | `/games/` | Game list, search, read and CRUD, the form's starting values |
| `game_page.py` | `/games/<slug>/page/`, `alert/`, `notify/` | The game page's public read model, the report, the GM's notification, the roster carry-over |
| `lifecycle.py` | `/games/<slug>/publish/`… | Publish, close, reopen, pause and resume a campaign, archive, retry a failed Discord setup, trophy corrections |
| `registrations.py` | `/games/<slug>/register/`… | Sign up, leave, follow as a spectator, manage the roster |
| `sessions.py` | `/games/<slug>/sessions/` | Session writes |
| `dashboard.py` | `/dashboard/open-games/`, `/users/me/dashboard/` | The landing page |
| `users.py` | `/users/` | Profiles, search, my games, preferences, game-form defaults, guided-tour hints |
| `gratitude.py` | `/gratitude/campaigns/`, `/gratitude/letters/`, `/users/<id>/gratitude/` | Gratitude campaigns (`gratitude.manage`: create, change, moderate, deliver) and their letters: a campaign's page with one's letters, write, rewrite, withdraw, the letters delivered to a member |
| `profiles.py` | `/users/<id>/profile/`, `/users/<id>/kudos/`, `/users/me/kudos/sent/`, `/kudos/` | A member's profile (members only), and the kudos (private, the count public): received and sent lists sorted by date, game or member; leave, rewrite, withdraw, report, toasts |
| `search.py` | `/search/`, `/users/me/saved-searches/` | The header's quick search (public; members and drafts with a token), the games list's saved searches |
| `stats.py`, `leaderboards.py` | `/stats/`, `/calendar/events/`, `/leaderboards/` | Read-only figures, calendar, badge leaderboards |
| `reference_data.py` | `/systems/`, `/vtts/`, `/special-events/` | Reference data (read and admin) |
| `trophies.py`, `moderation.py` | `/trophies/`, `/infractions/` | Badges and moderation (admin) |
| `help.py` | `/help/`, `/help-articles/`, `/help-settings/`, `/help-unanswered/` | The help centre (public: list, search, article, « helped »), its articles, search settings and unanswered searches (`help.manage`) |
| `rules.py` | `/rules/<document>/`, `/rule-documents/<document>/`, `/rule-articles/` | The rules in force (public), their draft and its publication (`rules.manage`) |
| `decisions.py` | `/decisions/` | The admins' votes, read-only (admins only) |
| `projects.py` | `/projects/`, `/project-kinds/` | The admins' projects and their types (admins only) |
| `todo_templates.py` | `/todo-templates/` | The templates of the admins' common tasks (admins only) |
| `todos.py` | `/todos/` | The admins' todo (admins only), each one's usual reply (`reply/`) |
| `memberships.py` | `/memberships/`, `/membership-tiers/`, `/webhooks/helloasso/` | Joining (the member's overview, checkout, return), the HelloAsso webhook (no login; re-reads the checkout), tiers, the season's list, manual entries and corrections, CSV export (admin) |
| `discord_messages.py`, `discord_admin.py` | `/discord/` | Admin Discord messages, game categories, the outbox queue |
| `settings.py`, `permissions.py` | `/settings/`, `/permissions/` | Runtime settings and cache, RBAC grants (admin) |
| `audit.py` | `/app-logs/`, `/game-events/` | Application logs and the games' audit trail (admin) |
| `admin_games.py` | `/admin/games/` | The raw games editor (admin) |
| `site.py`, `media.py` | `/site/`, `/media/` | Public site CMS and the media library (admin) |
| `public_site.py` | `/public/` | The public site's anonymous, read-only API |

Shared helpers:

| Module | What |
| --- | --- |
| `auth.py` | `api_login_required`, `api_login_optional` (public pages), `api_admin_required`, `api_permission_required(KEY)`, `api_any_permission_required(...)` (keys are the `core.permissions` constants), `not_while_viewing_as` (a write refused with 403 `VIEWING_AS` in an admin's view-as session); the caller ends up in `g.current_user` / `g.api_user`, with live roles. A write also needs the Discord player role at the time |
| `access.py` | Checks on an already loaded game and user (`ensure_game_editor`…) |
| `schemas.py` | Marshmallow schemas of the request bodies, `load_json_body` |
| `pagination.py` | `?page=&per_page=` parsing and the paginated envelope |
| `query_args.py` | The list filters' query-string readers (`search_arg`, `utc_arg`, `flag_arg`, `choices_arg`, `bounds_arg`), each refusing a bad value with a `ValidationError` |
| `errors.py` | App-wide JSON errors |

### Errors

Every error, a route that does not exist included, answers the same envelope:

```json
{"error": "Game is full", "code": "GAME_FULL", "details": {"game_id": 12}}
```

A domain exception (`core.exceptions`) brings its own HTTP status and `code`: `NOT_FOUND`,
`UNAUTHORIZED`, `VALIDATION_ERROR`, `RATE_LIMITED`, `GAME_FULL`, `GAME_CLOSED`,
`DUPLICATE_REGISTRATION`, `SESSION_CONFLICT`, `RESOURCE_IN_USE`… (see
[Exceptions](exceptions.md)). Database and Discord failures become `DATABASE_ERROR` (500) and
`DISCORD_API_ERROR` (502), constraint violations `CONFLICT` (409). The message is English and
meant for logs; the front picks its French wording from the `code`.

### Adding an endpoint

1. The logic goes in a service; the endpoint parses, checks access, calls it and serialises.
2. Its path goes in `docs/api/openapi.yml` in the same commit, with precise response schemas and
   an `example` on each component schema: `tests/api/test_openapi_spec.py` fails on a route
   missing from the spec, a documented path that no longer exists, or a dangling `$ref`.
3. `npm run front:types` regenerates `front/shared/api/schema.d.ts`; commit it.
4. A public page's endpoints use `api_login_optional` (documented
   `security: [{}, {bearerAuth: []}]`) and expose users through `User.to_public_dict()` only.

## Scheduler (`qm/scheduler.py`)

APScheduler in the `scheduler` container (`QM_RUN_SCHEDULER=1` on exactly one process: two would
run every job twice). One worker runs the jobs one at a time; the outbox drain has a worker of its
own, so a slow job never delays it. Each job calls a service.

| Job | Every | Does |
| --- | --- | --- |
| `drain_discord_outbox` | 5 s | Runs the due [Discord outbox](overview.md#the-discord-outbox) tasks |
| `refresh_missing_profiles` | 60 s | Refreshes the Discord profiles a request found missing from Redis |
| `refresh_user_profiles` | 5 min | Refreshes a batch of active members' profiles: half for the GMs and players of the open and closed games, in turn, the rest at random. One who left the server becomes inactive, and a task of the admins if they had such a game |
| `resume_paused_games` | 15 min | From 9 a.m. in Paris, resumes the campaigns whose pause ends that day (`GamePauseService.resume_due`) |
| `send_session_reminders` | 15 min | Enqueues the reminder of sessions starting within 24 hours, those of paused campaigns left out |
| `monitor_role_count` | 12 h | Switches to direct channel permissions when the guild nears its role limit |
| `check_inactive_users` | 24 h | Checks whether inactive members came back |
| `monitor_category_capacity` | 24 h | Reconciles category sizes, creates a category when one is nearly full |
| `reconcile_game_access` | 24 h | Re-grants the channel access Discord lost track of (`DiscordReconcileService`) |
| `prune_app_logs`, `prune_discord_tasks`, `prune_api_refresh_tokens`, `prune_todos` | 24 h | Retention of logs, finished Discord tasks, expired refresh tokens, the admins' tasks finished 12 months ago (counted in a recap) |
| `sync_membership_payments` | 1 h | Re-reads the HelloAsso checkouts still unconfirmed (a lost webhook) |
| `deliver_gratitude_letters` | 5 min | Delivers the gratitude campaigns whose delivery time has come (`GratitudeService.deliver_due`) |
| `remind_projects` | 1 h | At the hour set in the settings, writes the admins' projects' reminders in their posts (`ProjectReminderService.remind_if_due`) |
| `close_decisions` | 1 min | Closes the admins' votes that are over, at their end or once every admin has voted, and queues their result (`DecisionService.close_over`) |
| `close_project_validations` | 5 min | Closes the validations of the admins' projects whose day has passed, counted, and queues their outcome (`ProjectValidationService.close_due`) |
| `announce_posts` | 1 min | Queues the Discord announcement of the site's articles now online whose box is ticked, once each (`PostAnnouncementService.announce_due`) |
| `refresh_discord_directory` | 1 min | Reads the server's channels and roles into the cache for the admin pages' pickers, only when the copy is over an hour old, missing or asked for by « Relire » (`DiscordDirectoryService.refresh_if_due`) |
| `draft_monthly_news` | Daily, 9:00 (Paris) | From the 1st to the 7th, once: drafts the site's news of the month before, and asks the admins to proofread it (`PostTemplateService.draft_monthly_news`) |
| `remind_todos` | daily, 10:00 Paris | Recalls the admins' tasks near or past their deadline, or left alone (`TodoService.remind_due`) |
| `end_memberships` | 24 h | Expires the memberships past their season's grace month (role taken back), erases the identity of the seasons ended three years ago (`MembershipService`) |
| `ask_about_minors` | 24 h | Once a year, gives the admins a task listing the members in 15-17 for over a year (`AgeBracketService`) |
| `purge_inactive_members` | 24 h | Deletes the data of members inactive for three years (`MemberPurgeService`) |

The daily jobs (but `remind_todos`) start at a random offset and drift by up to an hour, so they never line up.
Without a scheduler (a local `flask run`), queued Discord actions wait: run
`flask drain-discord-outbox`, or set `QM_RUN_SCHEDULER=1` on that one process.

## Discord interactions (`qm/discord_interactions.py`)

The `/discord/interactions` blueprint checks Discord's Ed25519 signature, answers read-only
commands inline and runs the others in the background, through `DiscordCommandService` and the
same services as the API. Details, setup and the commands: [Discord Bot](../discord-bot.md).

# Admin Panel

QuestMaster ships an administration panel at **`/admin/`**, a part of the Vue front
(`front/qm/pages/admin/`, inside the admin shell `AdminShell.vue`) on the admin API. Every
page delegates to the same [service layer](architecture/services.md) as the rest of the app —
no business logic lives in the admin pages. (It replaced a Jinja admin, itself the
replacement of Flask-Admin.)

## Access

The panel is open to **administrators** and to **delegated users** who hold at least one
granted capability (see [Permissions](#permissions-rbac)). The admin role is derived from
Discord (the `DISCORD_ADMIN_ROLE_ID` role).

- **Admins** are superusers: they implicitly hold the full capability catalog and see
  every sub-section.
- **Delegated users** see — and can reach — only the sub-sections their granted
  capabilities unlock.

The admin shell renders a page only for an admin or a holder of its section's capability
(`meta.admin` on the route; the dashboard is open to anyone the admin menu shows to), and
every API call is gated again by `api_permission_required` (`api_admin_required` for
admin-only sections), reading roles and grants live. The header's **Admin** menu and the
shell's sidebar list the sections the user may open.

## Sections

Sections are grouped by use, most frequent first, in the sidebar and on the dashboard
(`front/qm/admin/sections.json`; `tests/test_admin_sections.py` checks each is a front
page gated by a known capability). The header's **Admin** menu only holds the daily groups
(flagged `header`: Tâches courantes, Parties; at most 7 sections, so that it never scrolls),
then « Toute l'administration » (`/admin/`); every section is also found by the quick search.
In the sidebar each group's title stands out from its links; below `lg`, where the sidebar sits above
the page, a group folds: only « Tâches courantes » and the current page's group are open.

A badge counts what waits for the user in a section (`waiting` in `sections.json`, read from
`GET /api/v1/admin/waiting/`, `AdminWaitingService`): their open tasks and the unassigned ones on
**À faire**, the open decisions they have not voted on on **Décisions**, the letters to moderate on
**Lettres de gratitude**, the failed tasks on **File d'envoi Discord**. A badge is only for something
to act on, never a mere figure. The header's **Admin** shows the total of its sections, a folded group
the total of its own. The counts load once per page load for whoever sees the admin menu, again on each
admin page and when the menu opens; each count is null for a section the user may not open.
Every page of a section has an **Aide** button, beside **Visite guidée** on a page with a tour (`PageTour`, given it
by the admin shell: `front/shared/pageHelp.ts`), else in its title row (`AdminPageHeader`), leading to the section's article of
the admins' guide (`help` in `sections.json`, `dashboardHelp` for `/admin/`; `tests/test_admin_sections.py` checks each
is an admin article of `qm/help/`). A section is a path, highlighted on its own pages and below them. The capability column is what
unlocks a section for a delegated user (— = admins only).

| Group | Section | Route | Capability | What it does |
| --- | --- | --- | --- | --- |
| — | Dashboard | `/admin/` | any | « Ce qui m'attend »: the badges' counts, plus the infractions of the last 7 days (`moderation.manage`), each a link to the list it counts |
| Tâches courantes | À faire | `/admin/todo/` | — | The admins' todo, mirrored in their Discord channel (see [Todo](#todo)) |
| Tâches courantes | Décisions | `/admin/decisions/` | — | The admins' votes held on Discord, read-only (see [Decisions](#decisions)) |
| Tâches courantes | Projets | `/admin/projets/` | — | The admins' projects, each followed in a post of the projects' forum (see [Projects](#projects)) |
| Tâches courantes | Modération | `/admin/infractions/` | `moderation.manage` | Moderation log (notes, reminders, warnings), searched and filterable by severity; per-user history and new entries (dates in Paris time). The article breached is chosen among the rules in force and keeps reading as it did then, then how (a breach of its sanctions table), for which a new infraction shows the sanction the table plans for the member; an old infraction shows the text typed before (searched), until an article replaces it |
| Parties | Annonces | `/admin/games/` | — | List games (searched by the API); `inactive:>60` finds the open and closed games without a session for over 60 days (paused ones left out, a planned session counts), `pause:>90` the campaigns paused for over 90 days; **Écrire dans les salons** sends one message to the channels of the open and closed games found (200 at most), each of which can be unchecked, their GM mentioned and the players on demand; full-field edit (incl. participant roster, see below); an archived game's badges awarded or taken back; delete |
| Parties | Événements | `/admin/special-events/` | `special_event.manage` | CRUD for special (themed) events; view an event's games, drafts included |
| Membres | Utilisateurs | `/admin/users/` | `users.view` | List users (searched by the API); edit display name, activity status and posting right (`users.manage`); every user action (games, badges, moderation, [view-as](#view-as-user-impersonation)) from the edit page |
| Membres | Adhésions | `/admin/memberships/` | `membership.view` | Each season's tier (preview; text, rules link, duplicate, open/close with `membership.manage`), a season's members by status, CSV export (see [Memberships](#memberships)) |
| Membres | Badges | `/admin/trophies/` | `trophy.manage` | CRUD for trophy **definitions**; a user's badges at `/admin/users/<id>/trophies` |
| Membres | Lettres de gratitude | `/admin/gratitude/` | `gratitude.manage` | Gratitude letter campaigns (writing period, delivery, moderation) and their letters (see [Gratitude Letters](#gratitude-letters)) |
| Communication | Messages Discord | `/admin/discord/` | `discord.send` | Manage postable channels; compose, send, edit and delete Discord messages (see below) |
| Communication | Actualités | `/admin/site/posts/` | `site.edit` | Public site news articles, with their templates at `/admin/site/templates/` (see [Article templates](#article-templates-and-the-monthly-news)) |
| Communication | Aide | `/admin/aide/` | `help.manage` | The help centre's FAQ (write, order, publish, send to Discord) and every article's search settings, the club's synonyms, a box to try a question, the unanswered searches (see [Help centre](#help-centre)) |
| Communication | Règlement | `/admin/reglement/` | `rules.manage` | The club's rules and the GMs' (`/admin/reglement/mj/`): articles written as a draft, put in order, published as a new version (see [Rules](#rules)) |
| Site | Accueil | `/admin/site/home/` | `site.edit` | The texts of the public site's home page, changed with `site.publish`; an emptied field goes back to its default, « Aperçu » shows it unsaved |
| Site | Pages | `/admin/site/pages/` | `site.edit` | Public site pages (one level of sub-pages), with redirections at `/admin/site/redirects/` (see [Public site content](#public-site-content)) |
| Site | Médiathèque | `/admin/media/` | `media.upload` | Upload, describe and delete images and PDFs used by the site, systems and VTTs ( `POST /api/v1/media/`, multipart) |
| Site | Charte graphique | `/admin/charte/` | `site.edit` | Read-only Club JDR design system reference: palette, fonts, live light/dark theme samples, measured contrast pairs, frosted surfaces, logos (reads `/brand/tokens.json`) |
| Configuration | Systèmes | `/admin/systems/` | `system.manage` | CRUD for RPG systems (icon picked from the media library) |
| Configuration | VTTs | `/admin/vtts/` | `vtt.manage` | CRUD for virtual tabletops (icon picked from the media library) |
| Configuration | Catégories (salons) | `/admin/channels/` | `channel.manage` | Manage Discord channel categories — create, auto-provision, reconcile sizes (see below) |
| Configuration | Permissions | `/admin/permissions/` | — | Grant/revoke granular admin capabilities to Discord roles or users (RBAC, see below) |
| Configuration | Paramètres | `/admin/settings/` | — | Runtime configuration overrides and operational settings (see below) |
| Supervision | File d'envoi Discord | `/admin/discord/tasks/` | `discord_task.manage` | The Discord outbox queue: pending, failed, done and cancelled tasks (`?status=`); retry or cancel one (see below) |
| Supervision | Audit des annonces | `/admin/game-events/` | `game_event.view` | Read-only game audit trail (most recent events, Paris time), searched by action, description, game slug or user; each row links to the game |
| Supervision | Journaux applicatifs | `/admin/app-logs/` | `app_log.view` | Read-only application logs, filterable by date range (typed and shown in Paris time), minimum level, logger and free-text search; the filters live in the URL and survive paging; a multi-line record (a traceback) opens in a dialog |

List views support a search box (`?q=`) and pagination where relevant.

## Trophies

Trophy management is split in two:

- **Badges** (`/admin/trophies/`) manage trophy *definitions* (name, icon, and whether the
  trophy is `unique`).
- A user's awarded trophies are managed from **`/admin/users/<id>/trophies`** (linked from
  the user's row and edit page): award a badge the user does not hold yet (with a quantity),
  set the quantity of a cumulative one, or take one away. All three go through
  `PUT`/`DELETE /users/<id>/trophies/<trophy_id>/` (`TrophyService.set_user_trophy`,
  `delete_user_trophy`). A badge marked `unique=True` has no quantity field (it stays at 1).
- A badge someone still holds cannot be deleted (409 `RESOURCE_IN_USE`): take it away from
  them first.

## Game participants (players & spectators)

The full-field game editor (`/admin/games/<id>/edit`, `PATCH /api/v1/admin/games/<id>/`, every
column written as is; on Discord, only a new type follows: the channel changes category, the role color) also manages a game's participants, right below the
party-size/toggle fields; these apply at once, apart from the form:

- **Ouverte aux spectateur·ices** toggle — same flag as the public game form
  (`Game.open_to_viewers`); admins can flip it without going through the GM.
- **Joueur·euses** — the registered roster, with a per-row remove button and an "Ajouter"
  field taking a member's name or Discord ID (`GameService.add_player`/`remove_player` with
  `allow_archived=True`: the trusted add of the game page's players card; on an archived game, a
  record-only correction).
- **Spectateur·ices** — everyone following the game as a viewer (a personal-agenda signal,
  not a registration — see the public game page), with a per-row remove button
  (`GameService.unfollow`).

A user's own **`/admin/users/<id>/games`** page (Vue front, `GET /api/v1/users/<id>/games/`)
lists their games split by role — MJ, joueur·euse, and spectateur·ice — each in its own table.

## View-as (User Impersonation)

Superuser admins can browse — and act on the site exactly as — another user, without
knowing their credentials, to reproduce a bug, verify permission-gated UI, or perform an
action on a user's behalf at their request. This is **admin-only**: delegated users holding
individual capabilities (RBAC grants) cannot start one, no matter what they're granted.

- **Start** — "Incarner" (the eye icon of a row in `/admin/users/`, or the button of a user's
  edit page), after a confirmation. `POST /api/v1/auth/view-as/<user_id>/` takes the admin's
  access token *and* refresh cookie: the admin's browser session is revoked and replaced by
  a session **as the target** (its refresh-token family records the admin as
  `impersonator_id`). Its access tokens carry the target's identity, roles and permissions
  — **including no admin role** if the target isn't one: the point is to see exactly what
  they see, so no privilege is retained — plus an `act` claim naming the admin. The page
  reloads from the dashboard. Impersonating yourself, or nesting a second impersonation on
  top of an active one, is refused.
- **Stop** — a banner is shown on every page while impersonating ("Vous incarnez
  *{name}* — … Revenir à mon compte"). Its button (`POST /api/v1/auth/view-as/stop/`,
  authenticated by the view-as session's refresh cookie alone, since the target holds no
  admin role) revokes the view-as session and opens a new session of the admin's own.
- **While it lasts**, each refresh (every 15 minutes at most) checks the *admin* is still an
  admin and a player; otherwise the view-as session is revoked (`NOT_AN_ADMIN`).
  An admin cannot write as the member what would read as the member's own words or act:
  kudos (leave, rewrite, withdraw, report), gratitude letters, a game page's report
  (« Signaler ») and the GM's message to the players, a game's lifecycle (publish, retry its
  Discord setup, close, reopen, pause, resume, archive: the game's log would credit the GM),
  and a membership checkout (403 `VIEWING_AS`);
  dismissing their toasts is accepted but not recorded.
- **Logging out** while impersonating ends the whole session (`POST /api/v1/auth/logout/`),
  rather than restoring the admin.

### Audit trail

Every action performed while impersonating is logged under the *impersonated* user's
identity (`user_id`/`username`, as usual) **plus** the real admin's identity, carried
separately as `impersonator_id`/`impersonator_username` (read from the access token's `act`
claim) — on the [`AppLog`](architecture/models.md#core.models.AppLog)
row, the structured JSON log line, and the request-context log filter
(`core.logging_config.filters.ContextFilter`). The start and stop of an impersonation
session are themselves logged as explicit entries, not just inferred from the session flag.
The **Journaux applicatifs** page (`/admin/app-logs/`) surfaces this: a row logged during
impersonation shows a "via *{admin}*" badge next to the acting user.

Implemented in `UserService.validate_impersonation_target` (validation only — target exists,
no self-impersonation) and `ApiAuthService.start_impersonation`/`stop_impersonation` (the
session swap); the front's side is `ViewAsButton.vue` and `ViewAsBanner.vue`.

## Kudos Moderation

Kudos are private: a member's profile shows the others how many they received, never the
messages. Holders of `moderation.manage` read any member's received kudos on their profile
(**Remerciements** section) and may delete one. A member's report becomes a task of the
admins' [todo](#todo), the message in it. When a giver rewrites or withdraws a kudos, the message it had is
kept in the **Journaux applicatifs**: search the logger `core.services.kudos` for
"Kudos {id} rewritten" or "removed".

## Gratitude Letters

**Lettres de gratitude** (`gratitude.manage`) sets campaigns up: name (the heading the
letters are shown under), colour of the band, writing period, delivery time, and rules
(moderated, anonymous letters allowed, letters per member: 1 for a Valentine's Day; the
form offers both models). While a campaign is open, a band under the header leads members
to its page. In a moderated campaign, only approved letters are delivered: the letters page
lists them with their writers (named even when anonymous), to approve or reject, all at once
or one by one; between the end of writing and the delivery, admins have the time. The
scheduler delivers at the set time (**Distribuer maintenant** does it sooner) and posts it in
the members' channel. A letter approved later reaches its receiver at once; rejected later,
it is taken back. Like kudos, holders of `moderation.manage` read the letters a member
received on their profile, their writers named even when anonymous (the member never sees
them). Reports and removal are the kudos' ones. Rewritten or withdrawn letters
are logged under `core.services.gratitude`.

## Todo

**`/admin/todo/`** (admins only, `TodoService`) holds the admins' tasks. The bot mirrors each open
one in the admins' channel (setting `ADMIN_CHANNEL_ID`): one message, edited at each change,
deleted once the task is finished.

- **Create:** from the page, with `/todo` on Discord, or from a member's message there: its menu,
  **Applications › Ajouter à la todo**, opens a form filled from the message (one task per
  message). A task has a title, an optional deadline (a day) and up to 20 subtasks; context goes in
  the comments. The member's message is quoted in it, in case it is deleted later.
- **Made by QuestMaster:** a report (game page, `/signaler`, kudos, gratitude letter), with links to
  what it is about and a first subtask, telling the reporter it is taken into account (by hand: the
  bot sends them nothing); the [failed Discord tasks](#discord-tasks), a single open task; and the
  departure from the server of the GM or a player of an open or closed game, one task per person, a
  subtask per game, which says so if they come back. Departures are found by asking Discord for the
  profiles of these people in turn, 10 every 5 minutes (half of the setting « Profils rafraîchis par
  cycle »): for 300 people, within 2 h 30.
- **Templates** (`/admin/todo/modeles/`, `TodoTemplateService`): what a common request brings to its
  task. A template says where the request comes from, the keywords to find in it (at the start of a
  word, accents and case ignored, `ajouter + QM` for both words; needed for a member's message), the subtasks, and maybe a
  button. The one with the most keywords found is used. For a member's message the subtasks are
  proposed in the form, to correct; if the admin removes them all, the button is left out too. For
  a report they are added at once. Two come with the migration: a system request, a report about a
  person.
- **A template's button** is a link with a text and an address the admins choose: a path of QuestMaster
  or an https address, where `{tache}` stands for the task's id and `{personne}` for the id of the person
  reported (no button when they have no account). `/admin/infractions/user/{personne}` sanctions them.
  `/admin/systems/new?tache={tache}` opens the creation of a system, its name and link proposed from
  the request; saving it ticks the subtask named as the button and links the task to the system.
- **Pictures of a system request:** the pictures attached to the member's message (4 at most) are copied
  when the task is created, as Discord's addresses expire (`TodoPicture`, task `keep_todo_pictures`). The
  creation page offers them as the icon; the one chosen joins the media library when the system is
  saved. The copies are deleted once the system exists or the task is finished.
- **Act**, on the page or with the message's buttons: take, finish, tick the subtasks, comment
  (without taking the task). On the page only: hand it back, take it over from someone, change
  it, add or remove subtasks, reopen a finished one.
- **Moderation post:** on Discord, an open task made from a member's message or a report has a button
  « Ouvrir un post de modération ». The outbox (`open_moderation_post`) opens a post in the admins'
  moderation forum (setting `MODERATION_FORUM_ID`; the button is refused while it is empty), titled with
  `MODERATION_POST_PREFIX` (« Modération : » by default) and the member's name. Its first message names the
  member (name, mention without ping, Discord id: the message's author, else the person reported), links
  the task and quotes it. The post's link is added to the task; one post per task. The witnesses cannot
  see the forum: keep it closed to everyone but the admins and the bot.
- **Finish with subtasks left:** allowed once told which; the log notes how many.
- **Answer the member:** the bot puts 🗒️ on their message once it is a task, then 👀 once
  someone takes it. Finishing it proposes a reply to that message, to change or leave out: the
  bot sends it with the admin's name and avatar. « Ma réponse » sets what each admin usually sends (a message, a GIF's https
  address, or both); with neither, the club's GIF (`assets/public/static/img/todo-done.gif`). An
  address ending in `.gif`, `.webp`, `.png` or `.jpg` is shown as a picture (the bot
  downloads it and attaches it, 10 MB at most; else it leaves the link to Discord); a page (Tenor,
  Giphy) is sent as a link, which Discord previews. If the message was deleted or its channel is closed to
  the bot, the task is finished anyway and the admin is told in the admins' channel.
- **Order:** tasks nobody took first, then by deadline (overdue ones in red), then the undated
  ones, oldest first.
- **Search:** text, `état:` (à-prendre, à-moi, faites), `origine:`, `par:` (who finished it). The
  quick searches show the counts; « Journal » is the finished tasks. `?tache=<id>` unfolds one:
  the Discord messages link to it.
- **Reminders**, once a day around 10:00 (Paris): two days before the deadline, once more the day
  after it passes; without a deadline, after 7 days with no change, then every 7 days. The
  message is posted again at the bottom of the channel and the old one deleted. It mentions who
  has the task, else the admin role (the role must be mentionable, or the bot hold « Mention
  everyone »).
- **A message deleted by hand** on Discord is posted again at the task's next change: finish the
  task instead.
- **Kept 12 months** after they are finished, log included. Then only a count stays
  (`TodoRecap`: month, origin, who finished), without titles nor messages.

## Decisions

`/decision` (`DecisionService`, admins only) opens a form on Discord: subject, what is decided, the link of a message
(optional) and the end of the vote: 3 days later unless changed, from 24 hours to 30 days. The bot posts it in the decisions'
channel (setting `DECISIONS_CHANNEL_ID`; while it is empty the command is refused), mentioning the admin role.

- **Votes:** Pour, Contre or NSPP, one each, changeable until the end, shown by name. After the end a click changes
  nothing, even before the job (every minute) closes the vote.
- **Result**, posted as an answer to the message: « actée » when Pour reaches the majority of Pour + Contre, else
  « rejetée ». Under its minimum of votes Pour or Contre (a setting, 3 by default) it is « sans suite »: NSPP never
  counts.
- **Rules, in Paramètres › Votes des admins:** the majority (more than half, two thirds by default, three quarters,
  unanimity), the minimum of votes Pour or Contre (3 by default, 1 to 20; at 1 a single admin may decide), and whether
  a vote closes once every admin has voted (yes by default). Each decision keeps the rules it
  was asked with, shown in its message.
- **Every admin has voted:** the job compares the votes with the number of members holding the admin role. A bot holding
  it counts as an admin who never votes: the vote then lasts until its end.
- **Its author alone** may close it early (the votes cast are counted) or cancel it, after a confirmation.
- **`/admin/decisions/`** lists them all, votes by name included. They are never deleted; a vote stays counted, without
  its name, once its author's account is deleted.
- **A message deleted by hand** is posted again at the next vote; once closed, only the result is posted.

The admin role must be mentionable, or the bot hold « Mention everyone ».

## Projects

A project of the admins (`ProjectService`, admins only) lives in a post of the projects' forum (setting
`PROJECTS_FORUM_ID`; while it is empty no project starts, and the page says so). `/projet` on Discord or **Nouveau
projet** on `/admin/projets/` creates one: the bot opens its post, the opening message and a link to the page in it.
A post already open is brought in instead: `/projet` run inside it, or its link in the form.

- **Tags:** the post carries two tags of the forum, its type and its status (En cours, En attente, Terminé, Abandonné;
  « Idée » is no status any more, a project starts under way). The bot makes the missing ones and keeps the others the forum has. The types are the admins' to edit
  (**Types**): renaming one renames its tag, a type a project has cannot be deleted, and 15 at most leave room for the
  statuses within Discord's 20 tags.
- **People:** the person in charge is one of the admins QuestMaster saw with the admin role when it last read their
  roles (`User.admin_seen`); « Ça m'intéresse » adds one to those who follow it. **Les miens** lists the open ones one
  leads or follows.
- **Deadline:** `Project.due_on`, set at creation or with « Modifier »; moving it lets it be recalled again. The
  project's steps are its tasks (below): there are no milestones of their own any more (migration `5a7c9e1b3d6f` made
  each one a task, its « Échéance » the project's deadline).
- **News and hold** (`ProjectProgressService`): « Informer » posts a piece of news in the project's post under the
  admin's name (no mention) and keeps it in the project's log, so that the log tells the story without the post's
  discussion. « Mettre en attente » sets the status « En attente » (`paused`) with what it waits for (required,
  shown on the card, listed by **En attente**), « Reprendre » puts it back under way with an optional message; the
  bot writes both in the post. Its status does not change in the form while it is on hold.
- **Requests for the admins' opinion** (`ProjectValidationService`): a recap, a consultation or a validation (a piece
  of news is « Informer »'s). It has a day and is posted in the
  project's post with the admin role mentioned and four buttons (D'accord, Suggestion, Objection, Sans avis); each
  admin answers there or on the page (a comment only on the page) and may change it while it is open; an objection
  needs its reason, which the bot posts. One is open at a time. The project's lead
  (any admin when it has none) closes a consultation with the conclusion the bot posts. A validation is counted with
  the admins' votes' rules frozen when asked (job `close_project_validations`, the day after its day, or once every
  admin answered if so set; its lead may close it before); its conclusion is optional and may be written later, and
  the latest adopted is the project's « Cadre validé ». Ending a project closes its open request with it, uncounted,
  and nothing is closed or concluded on an ended project. **À valider** lists the open projects the caller has not
  answered, and the dashboard counts them (`projects_to_answer`, the **Projets** badge).
- **Reminders** (`ProjectReminderService`, job `remind_projects`): in the project's post, once a day at the hour set in
  **Paramètres › Projets des admins** (setting `project_reminder_hour`, 10 by default; the job runs hourly and acts at
  that hour only). They mention the project's person in charge, else the admins interested, else the admin role. Its
  deadline: two days before, then once the day after it passes. A validation: the day before its day, mentioning only the admins who have not answered. A project
  idle: nobody (no bot) wrote in its post for its period (21 days by default, per project); the bot asks whether it goes
  on, then not before another period. The job reads each open post's last 50 messages for that
  (`Project.last_message_at`, shown on the page). A paused project gets none; the text is written when the outbox
  sends it, and one no longer due (deadline removed, validation closed, project paused or ended) is dropped. Its tasks
  are recalled in the admins' channel as any task, but not while it is on hold.
- **Tasks** (`Todo.project_id`), the project's steps: the « + » of « Tâches » on its card creates a task of the todo,
  with a deadline if any (`POST /todos/` with `project_id`, an open project only), posted in the admins' channel with a
  « Voir le projet » link; the project's log names it, again once it is finished, and once it is past its day (its
  late reminder, `task_late`). A task's day is never after the project's deadline: refused (`TASK_AFTER_DEADLINE`),
  unless the admin agrees to move the deadline to it (`move_deadline`, from the card or the todo's « Modifier »), and a
  deadline before an open task's day is refused (`PROJECT_DEADLINE_BEFORE_TASK`). The card lists those to do (late
  first, then by deadline) with who took them, and its timeline (« Échéances ») shows the dated ones on their day, the
  others on the day they were finished, today and the deadline. A project's tasks are not deleted a year after their
  end (its statistics count them).
- **Statistics** (`ProjectStatsService`, **Statistiques**, `/admin/projets/statistiques/`): for a calendar year in
  Paris, the projects opened (created that year), finished and abandoned (ended that year), the median days of those
  finished, its dated tasks done by their deadline among those whose deadline passed that year (or done already), and
  likewise the projects' own deadlines met (finished by then; an abandoned project's not counted), in all and per type.
  No ranking of the admins.
- **Ending:** « Terminer » (a summary, optional; it finishes the tasks still open too unless unticked,
  `finish_tasks`) or « Abandonner » (a reason, required; its tasks stay in the todo). The bot writes it in the post,
  then archives it without locking it: a message there reopens it on Discord, not the project. « Rouvrir » sets it back
  to En cours.
- **Log:** every change is logged on the project, with who made it.

The bot needs « Manage Channels » and « Manage Threads » on the forum (its tags, its posts' names and archiving).

## Channel Categories

The **Catégories (salons)** section (`/admin/channels/`) manages the Discord **categories**
that game channels are grouped under. Each [`Channel`](architecture/models.md#core.models.Channel)
row tracks a category's Discord ID, its game `type` (one-shot or campaign), and its current
`size` (number of game channels inside it). Discord caps a category at **50 channels**, so
the app spreads games across several categories per type.

- **Create** (`/admin/channels/new`) — provisions a **real Discord category** (not just a
  registered ID). It is named from the per-type template with the next sequence number
  (e.g. `🎲 CAMPAGNES 2 📖`), created on Discord, then stored locally with `size = 0`.
- **Recompter les salons** (`POST /api/v1/discord/categories/reconcile/`) — re-counts each category's
  text channels on Discord and corrects any drifted `size`. Categories at or above the
  auto-create threshold are flagged **« Presque pleine »** in the list.
- **Edit / Delete** (`/admin/channels/<id>/edit`) — correct a tracked category's type or size, or
  stop tracking it (the category stays on Discord).

### Category settings & auto-provisioning

The bottom of the page has a **Paramètres des catégories** form
(`PATCH /api/v1/discord/category-settings/`) with two DB-managed settings owned by
[`SettingsService`](architecture/services.md#core.services.SettingsService):

- **Seuil d'auto-création** — the per-category fill level (1…50) at which the type is
  considered full.
- **Modèles de nom** — one name template per game type; each must contain the `{n}`
  sequence placeholder.

A daily scheduler job (`monitor_category_capacity`) reconciles sizes and then, for each game
type, **auto-provisions a fresh category** when every existing category of that type is at
or above the threshold (it also bootstraps a first category for a type that has none yet).
The category creation/auto-provision logic lives in
[`ChannelService`](architecture/services.md#core.services.ChannelService).

## Discord Messages

The **Messages Discord** section lets admins send, edit and delete Discord messages in any
text channel of the server, without leaving the app. A message combines, in any mix, plain
**content**, one or more **embeds** and a row of link **buttons**.

The list page (`/admin/discord/`) has **Composer un message** in its header and shows the **sent
messages grouped by channel**.

### Postable channels

An admin's message, or an article's announcement on Discord, may go to any **text or announcement
channel** of the server as the scheduler last read it (see [Discord names](#discord-names)), offered
by category, but those filed under a game category (one per game, too many to list). Anyone else (a
delegate of `discord.send`, an article's writer without the admin role, as QuestMaster last saw
them) only to the **delegates' channels**, which the admins tick with **Salons des personnes
déléguées** on `/admin/discord/` (`PUT /api/v1/discord/channels/delegates/`, admins only; stored
under the `discord_post_channels` setting, the 2.0 list of postable channels, kept as it was).
`DiscordDirectoryService.postable_channels(user_id)` serves `GET /api/v1/discord/channels/` and
`/api/v1/site/announce-channels/`. The service checks the channel against that list, and stores its
Discord name with the message (`channel_label`, a snapshot). An edit may keep a message in its own
channel even when no longer listed; moving it needs a listed one. The composer's **Relire** reads
the server again for a channel created since.

### Messages

- **List** (`/admin/discord/`) — every message sent through the panel is recorded as a
  [`DiscordMessage`](architecture/models.md#core.models.DiscordMessage) so it can be
  found, edited or deleted later, without anyone needing to remember Discord message IDs.
  The list is searchable and paginated, and messages are **grouped by channel**.
- **Compose** (`/admin/discord/compose`) — a two-pane editor (form + **live preview**):
  pick a target channel, optionally type **content**, add up to **10 embeds** (title,
  description, color, footer, image URL) and up to **5 link buttons** (label + URL). A
  message must have at least content or one embed.
- **Edit** (`/admin/discord/<id>/edit`) — change the message and push the update to
  Discord. The **channel can be changed**: because Discord cannot move a message, doing so
  re-sends it to the new channel and deletes the original.
- **Delete** (`DELETE /api/v1/discord/messages/<id>/`) — removes the message from Discord and
  deletes the stored record.

There is **no message "type"**: a message is simply the combination of content, embeds and
buttons it carries. Embeds and
buttons are stored as JSON lists on the `DiscordMessage` row.

### Link buttons

Buttons are **link buttons** (Discord button style 5): a label plus an http(s) URL that
opens when clicked. They need no interaction handling, so they work over the REST API
without a gateway connection. Button helpers live in
[`core/utils/discord_components.py`](architecture/utils.md) (`clean_link_buttons`
validates the rows; `build_link_button_rows` builds the Discord `components` payload).

Game announcement embeds also carry a link button: the former inline "Pour s'inscrire" URL
field is now an **S'inscrire** button to the game page. It is omitted while the game is
**closed** (complet) and restored when the game reopens, kept in sync whenever the
announcement embed is refreshed.

Behaviour and guarantees (implemented in `DiscordMessageService`, which wraps
[`DiscordService`](architecture/services.md#core.services.DiscordService)):

- **Discord first, then database.** A `DiscordMessage` row is only persisted *after*
  Discord confirms the send/edit. If the Discord API call fails, the error is flashed, the
  form is re-rendered with the entered values preserved, and **nothing is stored**.
- **Deletion is best-effort on Discord.** The record is removed even if the message was
  already deleted on Discord, keeping the admin list consistent.
- **Channels are validated.** The target must be one of the configured postable channels;
  a free-typed or unknown channel ID is rejected.

## Memberships

Members join the club for a **season** (a calendar year) on QuestMaster's `/adherer/`, logged
in with Discord, and pay on HelloAsso. While a season is open, the public site's « Adhérer »
links go there and its home page shows the season and its price (`membership` of
`/public/layout/`); while none is, the site shows neither. Its key figures count the
season's members.

### Who may join

- **Played on the server:** any game badge (one-shot or campaign, as a player or a GM).
  Without one, the page says joining is for members who already played and suggests a first
  game.
- **No recent infraction** at least as severe as the setting (see
  [Operational settings](#operational-settings-fully-db-managed)).
- **Not in a view-as session:** an admin viewing as a member cannot pay for them.

The checkout request checks all of this again on the server.

### The joining steps

1. **L'adhésion:** the tier's text (Markdown), the season, its end (31 December), the price and
   the Discord role.
2. **Conditions:** the eligibility shown as met, and a required box accepting the **internal
   rules**, linked to the tier's rules link (their Discord post). When it was ticked is
   recorded (`rules_accepted_at`).
3. **Coordonnées:** first name, last name, email (on the HelloAsso receipt and the members'
   register, never shown on QuestMaster).
4. **Don:** optional, 5, 10 or 20 € or another amount (at most 1 000 €), added to the same
   HelloAsso payment.
5. **Récapitulatif**, then HelloAsso's payment page. HelloAsso also offers a contribution to
   its own running costs, which does not go to the club.

A name HelloAsso refuses (a placeholder such as "Test") sends the member back to that field.
From December, a tier of the next season opens joining for that season: the page offers the
earliest open season the member has not joined.

### After the payment

The webhook, the return page (`/adherer/merci/`) and an hourly job (for a lost webhook) all
re-read the checkout from HelloAsso; nothing it sends is trusted as is. Once paid, the
membership is **active** until 31 December, and the outbox:

- grants the season's role « Adhérent·es <season> », which the bot created when the tier was
  opened (task **Création du rôle des adhérent·es**);
- posts a welcome in the members' channel (setting `MEMBERS_CHANNEL_ID`), mentioning only the
  new member. Without the setting, no welcome.

A refund made in HelloAsso's back office reaches QuestMaster through the webhook: the checkout
is re-read, the membership becomes **refunded** and the role is taken back.

### Season end

- **Opening a season:** its first tier is announced once in the members' channel, with the
  joining link, mentioning the previous season's role (« your membership ends on 31
  December »). A tier closed before the post goes out is not announced.
- **Grace month:** a season's members keep their role through January. From 1 February, a
  daily job marks the memberships **expired** and takes the role back (the role itself stays
  on the server).
- **Identity retention:** three years after a season ends (1 January of the fourth year),
  the same job erases its members' names, email, Discord id and HelloAsso's copy of the
  order. The season, status, dates and amounts stay, for the accounts.

### The admin page

- **Formules par saison:** each season's tier, open or closed. The **eye** previews the joining
  steps as a member sees them (nothing is paid). With `membership.manage`, the **pencil** edits
  its text, rules link and the public site's « Adhérez » text (its home page; the site's
  pages are refreshed within seconds), **copy** prefills next season with the same name, price, text and
  link, and the **padlock** closes or reopens it. **Ouvrir la saison** creates a tier.
- **Adhérent·es:** a season's memberships, filtered by status, with how each was paid.
  With `membership.manage`:
  - the **pencil** corrects a member's name, first name or email, or changes the status:
    becoming *Active* grants the season's role, leaving it takes the role back. *Paiement en
    attente* only comes from a checkout;
  - **Ajouter un·e adhérent·e** records a membership paid outside HelloAsso (cash, cheque,
    transfer; amount, donation included, 0 for a free one), active at once, for any season with a
    tier, open or closed. With a Discord account, the role and the welcome follow; without one,
    the member is only on the list. One membership per account and season.

  Both are logged with their admin.
- **Exporter en CSV:** the season shown, with its status filter: `;`-separated UTF-8 that Excel
  opens as is (name, first name, email, Discord, status, date, payment method, amount paid,
  donation). A value typed by a member never runs as a spreadsheet formula. Each export is
  logged with its admin.

## Discord Tasks

The Discord actions QuestMaster triggers on its own (channel access on registration and
unregistration, announcement refreshes, session embeds and reminders, channel/role/
announcement deletion on archive) go through a **transactional outbox**: each one is stored
as a `discord_task` row in the same database transaction as the change that causes it, then
executed in the background by the scheduler (every 5 seconds). A change that is rolled back
leaves no task, and a committed one is always eventually pushed to Discord.

- **Order.** Tasks run oldest first. A game's tasks run strictly in order: while one is
  waiting for a retry, the game's later tasks wait too (an unregistration never overtakes
  the registration it follows). Tasks of different games are independent.
- **Retries.** A failure is retried after 1 min, 5 min, 15 min, 1 h, then every 6 h, up to 8
  attempts. A request Discord rejects for good (any 4xx other than 408/429, e.g. *Missing
  Permissions*) is not retried.
- **Dead letters.** A task out of attempts (or rejected) is **Échec** and logged as an error.
  It no longer holds back its game's later tasks, except a failed **Publication**: the access
  grants and channel messages of that game wait for it, since they need its channel. Fix the
  cause, then **Réessayer** (back in the queue, attempts reset; a publication resumes from the
  last step it completed) or **Abandonner** it.
- **Alert.** A dead letter also makes a task of the admins' [todo](#todo): how many tasks are in
  **Échec**, the latest one and its error, and a link to this page filtered on them. Later
  failures bring it up to date while it is open. It goes through the queue itself (task **Alerte aux admins**),
  so it is retried like the others; one alert waits at a time and counts every failure since it
  was queued, and nothing is sent if they were all dealt with before it ran. At most one alert
  an hour: a burst of failures makes one change. A failed alert raises no alert.
- **Retry by the GM.** The GM (or an admin) can also press **Réessayer** on the page of a game
  whose publication failed, unless the GM is blocked from posting or the game is archived. It
  resumes from the last completed step, with limits: one attempt each time (a new failure is
  **Échec** at once), 15 minutes after the last failure, 2 retries per publication, 5 per hour
  per member. Admins are held to them on the game page too, not on this one: **Réessayer** here
  gives the GM their 2 retries back. Each retry is in the game's activity. A publication that
  Discord rejects needs its cause fixed first, whoever retries.
- **Retention.** Done and cancelled tasks are deleted after 7 days by a daily job; failed
  ones stay until handled.
- **Publishing.** Publishing a game opens it at once and queues one **Publication** task
  (role, channel, pinned details, then the announcement unless silent). The game page shows
  "Salon Discord en cours de création…" until it is done, then the channel link appears on
  its own. While it is queued or failed, publishing the game again is refused.
- **Not in the outbox.** The messages a person writes (alerts, player notifications, admin
  messages) are sent right away so the author gets a real sent/failed answer. One exception:
  the message an admin sends to several games' channels, one **game_broadcast** task each, its
  text in the task.

Without a running scheduler (`QM_RUN_SCHEDULER=1`) the queue is not drained;
`flask drain-discord-outbox` runs it once by hand.

**Daily access check.** A daily job (`reconcile_game_access`, by hand:
`flask reconcile-game-access`) compares the players of every open/closed game with Discord:
the role holders in role mode, the channel's member overwrites in direct mode. A player
missing access gets an *Accès au salon* task queued (a role removed by hand, an abandoned
task...). A member overwrite for someone who is neither player nor GM is only logged as a
warning, never removed (an admin may have added them on purpose). Games that still have a
pending or failed task are skipped: the outbox is still handling them.

## Public site content

The **Site** group edits the public site ([club-jdr.fr](https://club-jdr.fr), the Nuxt app in
`front/vitrine/`). Content is written here and read by the site through the anonymous
`/api/v1/public/`; logic
lives in [`ContentService`](architecture/services.md#core.services.ContentService) and
[`MediaService`](architecture/services.md#core.services.MediaService).

- **Drafting vs publishing.** `site.edit` creates and edits drafts; changing the status of a
  content (publish, unpublish) and deleting pages/posts also needs `site.publish`. Without
  it, a submitted status change is ignored with a warning.
- **Home page** (`/admin/site/home/`). Its titles, texts (Markdown) and the donation link
  (HelloAsso's hosted form, https only, also in the footer; empty hides it) are edited by
  [`HomeContentService`](architecture/services.md#core.services.HomeContentService) and shown
  at once, so saving needs `site.publish`. Only what differs from the default text is stored
  (`app_setting`): an emptied field goes back to it. « Aperçu » opens the page with the
  unsaved texts (`/apercu/accueil/<token>/`, kept an hour in the cache). The « Adhérez » text is the season's
  ([Memberships](#memberships)).
- **Pages** live at `/<slug>/`, sub-pages at `/<parent>/<slug>/` (one level only; a page
  with sub-pages cannot be deleted). They can be listed in the site menu, with a position
  and a short label. **News articles** live at `/actualites/<slug>/`, with an excerpt, a
  cover image and a publication date (future dates are scheduled).
- **SEO.** Each content has an SEO title, meta description, focus keyphrase, sharing image
  and `noindex` flag; the form computes a live SEO score in the browser
  (`front/qm/admin/seoAnalyzer.js`, shown by `SiteContentFormPage.vue`).
- **Previews.** The form links to a signed, expiring preview URL on the site
  (`/apercu/<token>/`, `core/utils/preview.py`, `SITE_PREVIEW_SECRET`), which renders drafts
  without a site login.
- **Redirections.** Changing a published content's slug or parent records a 301 from its
  old path automatically; manual 301/302 redirections are managed at
  `/admin/site/redirects/`. The site applies them on its 404 handler.
- **Cache.** The site caches its menu, sitemap and redirections in the shared Redis; every
  admin write clears them, so changes show up immediately.
- **Media library.** Uploads are checked on their content (images re-encoded to WebP with
  resized variants, PDFs by signature; no SVG), stored under `MEDIA_ROOT` and served by the
  site at `MEDIA_BASE_URL`. A media referenced by a page, post, system or VTT cannot be
  deleted. Only this route accepts bodies above `MAX_CONTENT_LENGTH`
  (`MEDIA_MAX_UPLOAD_BYTES`).

### Article templates and the monthly news

`/admin/site/templates/` (`PostTemplateService`, `site.edit`) keeps what an article may start from: title, excerpt,
content, images and SEO texts. A new article proposes them: the chosen template, filled for a month, replaces the form's
values and nothing is saved yet. « Enregistrer comme modèle » makes a template from a saved article. An article is a copy:
changing a template never changes it.

- **Placeholders:** `{mois}` and `{annee}` in every text; `{parties_du_mois}`, `{evenements}` and `{chiffres_du_mois}` in
  the content alone, built from the sessions of published games, no member named. An unknown one is refused when
  the template is saved. For the current month, only what is already played counts.
- **Monthly news:** one template at most is the monthly one. On the 1st at 9:00 (Paris), it gives a draft about the month
  before, and the admins a task to proofread it. The job runs daily and catches up until the 7th if the scheduler was
  down; a draft deleted since does not come back. It is never published by itself. The draft has no SEO score until it
  is saved from its form, which computes it.

**Announcement on Discord** (`PostAnnouncementService`): an article whose box « Annoncer sur Discord » is ticked is posted
once online (title, excerpt, cover, link), within the minute, a scheduled one at its date. It goes to the article's channel,
among the [postable ones](#postable-channels), or to the default one (setting `NEWS_CHANNEL_ID`); without either,
publishing is refused. Only once: publishing it again, or changing it, posts and edits nothing.

## Permissions (RBAC)

The **Permissions** section (`/admin/permissions/`) delegates slices of the admin panel to
non-admin users without making them full administrators.

- **Capabilities are a fixed catalog defined in code** (`core/permissions.py`) — stable
  keys such as `vtt.manage`, `trophy.manage` or `discord.send`, each a constant
  (`VTT_MANAGE`…) that the route decorators and `has_permission` calls reference: a key is
  never written as a literal elsewhere (`tests/test_permission_keys.py`). Each capability unlocks one admin
  sub-section. The Permissions section itself is admins only: whoever could grant could
  grant themselves every capability.
- **Grants — who holds what — live in the database** ([`PermissionGrant`](architecture/models.md#core.models.PermissionGrant)).
  A grant ties one capability to a **subject**: either a Discord **role** (every member of
  that role inherits it) or an individual **user**.

The page lists every catalog capability with what it opens (its sections in `sections.json`, else what
it widens) and its current grants; admins can **grant** a capability to a role (picked by name, see
[Discord names](#discord-names)) or a member (searched by name or id) and **revoke** any grant. Granting an existing (capability,
subject) pair is idempotent (`POST /api/v1/permissions/grants/`, `DELETE
/api/v1/permissions/grants/<id>/`).

Enforcement lives in
[`PermissionService`](architecture/services.md#core.services.PermissionService):

- **Admins implicitly hold the whole catalog.** For everyone else the effective set is the
  union of grants matching the user's Discord role IDs and their own user ID.
- A user's resolved permission set is **cached for 5 minutes** (mirroring Discord role
  resolution). A *user*-subject grant change invalidates that user immediately; a *role*-
  subject change propagates with the cache TTL.
- The session's permissions filter the navbar/sidebar, and each route is fenced by a
  `require_permission(<key>)` decorator — the panel guard alone never authorises an action.

## Settings

The **Paramètres** section (`/admin/settings/`) manages runtime configuration overrides and
fully DB-managed operational settings, through `GET`/`PATCH /api/v1/settings/` (each form
sends only its own part: `operational` or `overrides`).

!!! warning
    Changing these settings can break the application — the form is fenced in a red box.
    The currently effective value is shown under each field; leave a field empty to fall
    back to the environment value.

### Configuration overrides (DB → env)

A subset of operational Discord identifiers (guild, role and channel IDs) and the public
site's Discord invite (`DISCORD_INVITE`, a code or a link), and the GMs' rules (`GM_RULES_URL`), can be overridden
at runtime and stored in the `app_setting` table, taking precedence over the
environment-backed `app.config`. Secrets (bot token, client secret, JWT key, database URI)
are **never** overridable and always come from the environment. Resolution and the
overridable allowlist live in
[`SettingsService`](architecture/services.md#core.services.SettingsService).

Each Discord id says what it names (`pick` in `OVERRIDABLE_SETTINGS`: a `text` channel, a `forum`,
a `role`), so the page offers the server's by name (see [Discord names](#discord-names)); a channel or
forum also says what is off while it is empty (`when_empty`), shown as « Vide : … » under it.
`tests/services/test_setting_service.py` checks every `_CHANNEL_ID`, `_FORUM_ID` and `_ROLE_ID` has them.

### Discord names

The pickers of a Discord id (Paramètres, Permissions' roles, the channel of a message) read the server's
text channels, forums, categories and roles from `GET /api/v1/discord/directory/`
(`DiscordDirectoryService`, `discord.send`, so every admin): a copy in the cache that the scheduler's
`refresh_discord_directory` makes. It runs every minute and reads Discord only when the copy is over
an hour old, missing, or asked for: **Relire** (`POST /api/v1/discord/directory/refresh/`) raises a
flag for its next run, and the page waits for the new copy. A request never waits on Discord. A
failed reading keeps the last copy. Before the first reading, or for an id the list lacks
(« Autre (saisir un ID) »), the id is typed as before. Roles leave out @everyone and the bots' own.

### Operational settings (fully DB-managed)

These keys live only in the database (no environment fallback) and fall back to a code
default when unset:

| Setting | What it controls |
| --- | --- |
| Direct-permissions mode | When enabled, new games grant players access via per-channel permission overwrites instead of a dedicated Discord role |
| Role auto-threshold | Guild role count at which the scheduler turns direct-permissions mode on automatically |
| Dashboard agenda / open limits | Number of agenda and open-game items shown on the personalised landing dashboard |
| Cards per page | Number of game cards shown per page on the public card grid |
| Profiles per refresh | Number of active members whose Discord profile the scheduler refreshes per run |
| GM role | How `/role-mj` answers a member: [given by the admins, on request, or at once](#giving-the-gm-role) |
| Admins' projects: reminder hour | The hour, in Paris, the bot writes the [projects' reminders](#projects) in their posts (default: 10) |
| Admins' votes: majority, minimum, early close | What adopts a [decision](#decisions) (default: two thirds), the votes Pour or Contre under which it decides nothing (default: 3), and whether its vote closes once every admin has voted (default: yes) |
| Membership: blocking severity, period | Joining is refused to a member who received an infraction at least this severe (default: warning) within this many months (default 6) |

The Discord **category** auto-provisioning settings (auto-create threshold and per-type name
templates) are also DB-managed by `SettingsService`, but their admin form lives on the
[Channel Categories](#channel-categories) page rather than here.

### Cache maintenance

A **Cache** panel lets an admin clear cached `Flask-Caching` data without shelling into
Redis: one button per named target (`systems`, `vtts`, `club-stats`, `badges`, `stats`,
`discord`) plus a **Tout vider** button that flushes the whole backend. Useful after a manual
DB fix that bypassed a service's own invalidation, or during debugging. Backed by the same
dispatch table as `flask clear-cache` (`POST /api/v1/settings/cache/clear/`) — see [CLI Commands](architecture/cli.md#clear-cache-targets)
for what each target clears.

## Live updates

A published game's page, the full game list and the dashboard's open games follow
registrations, roster, session and status changes as they happen, the Discord channel's
creation included ("Actualisation automatique : en direct" on their switch). Each commit that
touches a published game publishes a signal on Redis; the `events` container passes it on
to the open pages as server-sent events, and each page reloads its data through the API.

Nothing to configure. When `events` or Redis is down the pages go back to polling (every
10 seconds on the lists, while the Discord channel is created on a game page, and on going
back to the tab) and show no error; they try the stream again every half-minute or so.
`/api/v1/events/health/` tells whether Redis is followed and how many streams are open.
A visitor who stops the automatic refresh (WCAG 2.2.2) gets no live update either.

## Welcoming a member

`/accueillir <membre> <tranche>` (`AgeBracketService.welcome`), or **Applications › Accueillir** on the member's
presentation (a form: the author offered, the bracket to pick), for the admins and the holders of `member.welcome`
(the hosts): creates the account, records the age bracket and gives the player role through the outbox. The bot posts
nothing: the host writes a personal message. The reply says when the member has not accepted the club's rules yet
(the button in the rules channel), since they cannot register to a game before.

- **Brackets:** 15-17, or 18 and over, read from the presentation; never an age or a birth date. An adult may give a
  finer one on their own profile and show it there (off by default).
- **15-17:** the « téléphone rouge » channel (setting `HELPLINE_CHANNEL_ID`) opens to them: see, write, read the
  history. They are told in private, since the others read that channel. Their bracket can never be shown. The staff changes
  it with the command again, or on the member's admin page. Becoming 18 and over closes the channel.
- **Members update theirs** on their own profile. Entering 15-17, or leaving it at 18, changes nothing by
  itself: the « téléphone rouge » would tell anyone claiming to be 15-17 who the minors are. The admins get a task
  « Âge à valider »; recording the bracket (member's admin page, or the command) opens or closes the channel and finishes
  the task. To refuse, finish it without recording anything. Meanwhile the member cannot change their bracket.
- **Who sees it:** the member, the admins, and the holders of `member.welcome` (15-17 or 18 and over only). It is in no
  log, outbox payload, export or `User` answer: one task, `sync_member_access`, serves every bracket.
- **Once a year** a todo task lists the members in 15-17 for over a year without a confirmation; giving them 15-17 again
  confirms it.
- **Club statistics** count the current members per bracket, those under 5 members left out.

On the same dialog (« Modifier mes infos », own profile) a member may give their **gender** and their **experience** of
tabletop RPGs (five levels). Both are optional, each has its own switch to show it on the profile (off by default), and
nobody else reads one that is not shown, admins included (`ProfileFactsService`). The club statistics count them, an
answer given by fewer than 5 members left out.

**On Discord**, the bot needs « Gérer les rôles », its own role above the player role, and the right to edit the
« téléphone rouge » channel's permissions. Without it the task fails and the admins are alerted.

## Giving the GM role

`/role-mj` (`GmRoleService`) gives the Discord GM role through the outbox. The setting « Rôle MJ » (Paramètres) says what
it does for a member who asks for themselves:

- **Donné par les admins seulement** (default): the bot tells them to ask the admins.
- **Sur demande:** the admins get a task « Demande du rôle MJ », with a button « Donner le rôle » on Discord and on the
  [todo](#todo) page. It gives the role and finishes the task. To refuse, finish the task without it; the bot writes
  nothing to the member, so tell them. One open request per member.
- **En libre-service:** they get it at once.

`/role-mj <membre>` gives it to someone whatever the setting, for the admins and the holders of `gm_role.grant`; it
finishes their request, if any. The player role is always needed, and checked again live when the outbox gives the role
(a request may wait for days: someone who lost it meanwhile is not given it, with a warning in the logs); nothing else is checked (games played, infractions,
age). The answers link to the GMs' rules, the setting `GM_RULES_URL` (an https address: a page, a Discord channel or
message). Taking the role back is done by hand on Discord.

**On Discord**, the bot needs « Gérer les rôles » and its own role above the GM role.

## Inactive members

A daily job deletes the data of the members inactive for **three years**, as the privacy page says. Activity is
the latest of their logins and slash commands, the games and sessions they run or play (future ones included), what
they follow, the events recorded about them and their infractions. A member never seen since 2.0 counts from the day
they left the Discord server, or else from the job's first run. Nobody with an open or closed game is deleted.

Deleted: profile, sign-ups, badges, interests, follows, preferences, permissions, drafts. Their **infractions stay**, under their
Discord id (a member coming back finds them again), and their archived games stay, run by "Ancien membre", at an address without their username.

At most 20 members are deleted a day. If more than 50 are due, none is and a critical log says so: check the list with
`flask purge-inactive-members`, then `--apply --force`.

**On request**: `flask delete-member <Discord id>` checks that a member can be deleted (no open or closed game), and
deletes them with `--apply`. They must also leave the Discord server, or their next login creates a new account.

## Help centre

`/aide/` (public, one page per article at `/aide/<slug>/`) answers the members' questions from three sources,
searched together (`HelpService`):

- **The FAQ** (club life, rules of conduct), written by the admins in **Aide** (`/admin/aide/`): question, short
  answer, detail (Markdown; a channel written `<#id|Label>` is a link « Label » on the
pages and the channel itself on Discord; a command written `` `/name` `` links to its help, with a tooltip), category, audience (everyone, player, GM, admin), other wordings, the page where it is done, related articles, draft or published, and
  whether it goes to the FAQ channel. The order of the list is the channel's.
- **The user guide** (how QuestMaster works) is `qm/help/*.md` in the repository, copied to the same table at each
  start of `back` (`flask sync-help-guide`; `--check` only reads). Its text is read-only here: an admin adds other
  wordings and puts an article forward, and a deploy keeps them.
- **The rules' articles** (see [Rules](#rules)) are copied at each publication of a version, read-only here like the
  guide's, at `reglement-<id>` and `reglement-mj-<id>` (addresses an FAQ article or a guide file may not take). They come up in searches only (not on the help centre's home page), and lead to the article on
  `/reglement/`; on Discord, `/aide` answers with the full text and a link to it.

**Aide** (`/admin/aide/`) shows one source per tab (`?source=`): the FAQ, the guide, the rules. FAQ articles ticked
are published, unpublished, put forward or not at once (`POST /api/v1/help-articles/bulk/`, one Discord sync). The rules' articles
are there because the search finds them (`/aide/`, `/aide` on Discord): only their search settings change here, their
text in **Règlement**.

**Recherche** (`/admin/aide/recherche/`): the club's synonyms (one group per line, comma-separated: « MJ, meneur,
maître du jeu »), a box to try a question, and the searches that found nothing (without who asked; a search is kept
180 days after it was last made). « Cette réponse vous a-t-elle aidé ? » counts per article, also without names.

**The FAQ channel** (setting `HELP_FAQ_CHANNEL_ID`) is kept by the bot through the outbox (`sync_help_faq`): a
contents message first, then one message per category, each question as an embed with its short answer, and a
**Réponse : …** button when it has a detail, which the reader alone sees. A change to a published FAQ article edits
the messages in place; their links don't move, so the contents stay valid. A message deleted by hand is posted
again. Changing the channel posts everything in the new one and deletes the old messages.

On Discord, `/aide <question>` answers with the best article and three more, seen by the asker only.

**Three guides.** `/aide/` lists one guide at a time, by category (`?guide=`): the **FAQ** (audiences everyone and
player), the **Guide des MJ** (GM) and the **Guide des admins** (admin); the search covers all three. The audience
sorts and labels, except `admin`: the admins' guide is read and found by the admins alone, checked by the API
(index, put forward, article (404), related, search, the header's quick search) and by `/aide` on Discord (from the
asker's roles). An admin here is the Discord admin role, or anyone holding a capability that opens an admin page
(`member.welcome` alone does not). It never goes to the FAQ channel nor to the public site. A guide file of
`qm/help/` can be `audience: admin` too.

**Commandes Discord** (`/aide/commandes-discord/`) shows each reader the commands of their role: players and
visitors the players', GMs the GMs' too, the staff all. `/role-mj` is with the players' commands when members may
ask for or take the GM role, its `membre` form with the admins'. It hides nothing that matters: Discord and the bot
still check.

## Rules

Two documents, the club's rules and the GMs' (`RulesService`), each a list of numbered articles: emoji, title, a
short version (optional) and the full text, which prevails. **Règlement** (`/admin/reglement/`,
`/admin/reglement/mj/`, `rules.manage`) edits the draft: add, change, order, remove. Nothing is seen before
**Publier**, which takes a snapshot of the draft as the document's next version (refused when nothing changed).

- **The public pages**, `/reglement/` and `/reglement/mj/` on QuestMaster (two tabs), show the version in force to
  anyone, logged in or not (a newcomer has no player role yet): each article's full text, the short versions being
  the channel's. **The public site shows them too**, at `club-jdr.fr/reglement/` and `/reglement/mj/`, its pages being
  the reference for search engines (QuestMaster's give them as canonical); a publication refreshes the site's pages.
  The site's menu links them once an admin adds `/reglement/` to it. Each article's anchor is its number, `#article-3` or `#article-mj-3` (after a reorder, a
  link leads to the article now at that number).
- **The rules channel** (setting `RULES_CHANNEL_ID`) is kept by the bot through the outbox (`sync_rules`): the
  club's rules, then the GMs', each article showing its short version, or its full text when it has none. Its
  **Détail : Article N** button shows the full text of the version in force to the reader alone; **J'accepte le
  règlement** (« … des MJ »), under each document's last message, records that the reader accepts it. A newcomer
  can click it before being welcomed: the channel must be readable without the player role. Messages are edited in
  place; one deleted by hand is posted again.
- **The sanctions table** is written in each article (« Tableau des sanctions » on its page): the ways of
  breaching it, each with its sanction the first time, the second… up to the fourth (a level, rappel à l'ordre to ban,
  and an optional detail such as « + avertissement »), published with the article. The pages fold it under the
  article; the channel shows it under the article's text and in « Détail », with the scale (« les avertissements
  se cumulent »). An infraction names the breach as well as the article; the sanction planned counts the member's
  infractions for that breach (the last one past the table's end), and their warnings whatever the breach: a
  proposal, the admins choose the severity and act on Discord themselves. A breach keeps its id across versions.
- **An article keeps its id** across versions, and the versions are never deleted: an infraction names an article
  of a version (see Modération). Removing an article from the draft leaves it in the versions published.
- **Accepting.** A member accepts the club's rules before registering to a game, and a GM the GMs' before opening
  or publishing an announcement (the game's GM: an admin publishing it for them gets `GM_RULES_NOT_ACCEPTED`). The
  window asking for it opens on QuestMaster at that moment; the public page and the rules channel have a button too. An acceptance covers
  the later versions until one asks again: **Publier** has a box « Demander une nouvelle acceptation », for a real
  change of rule (not for a typo); the first version always asks. The members there when the rules came in (2.1.0)
  are deemed to accept version 1, and those who had run a game the GMs' version 1. A GM or an admin still adds a
  player who has not accepted (« + », `/inscrire`).

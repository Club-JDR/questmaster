# Models

The model layer lives in `core/models/` and contains SQLAlchemy models only — no business logic.

Models define:

- Database columns and types
- Relationships and foreign keys
- Constraints (unique, not null, etc.)
- Serialization via `SerializableMixin`

## Overview

| Model | Description |
| --- | --- |
| `Game` | A tabletop RPG game (one-shot or campaign); `open_to_viewers` signals it's open to spectators (in person or via the VTT), not just registered players |
| `GameSession` | A scheduled session belonging to a game |
| `GameEvent` | Audit trail entry for game lifecycle events |
| `GameViewer` | A user following a game as a spectator — a personal-agenda signal, not a registration |
| `User` | A Discord-authenticated user; also keeps their saved searches of the games list and their player preferences (JSONB, read through their services), and whether they held the admin role when last read (`admin_seen`) |
| `Trophy` | An achievement definition |
| `UserTrophy` | A trophy awarded to a user |
| `Kudos` | A table-mate's thumbs-up to a member for a game they played together, maybe with a message, private to its receiver and giver: one per giver, receiver and game; seen, hidden (by a report) and reported dates. With a `campaign_id`, a gratitude letter instead: no game, maybe anonymous, approved or rejected dates, one per giver, receiver and campaign |
| `GratitudeCampaign` | A campaign of gratitude letters: name, emoji, colour, introduction, writing period, delivery time (and when it happened), moderated, anonymous letters allowed, letters per member |
| `System` | A tabletop RPG system (e.g. D&D 5e, Pathfinder); optionally carries a `description` (Markdown) and/or `reference_url` for its public page |
| `UserSystemInterest` | A user's declared interest (player or GM) in a system — passive matchmaking, not a registration |
| `Channel` | A Discord channel category managed by the app |
| `SpecialEvent` | A special community event (e.g. Halloween, Christmas) |
| `Vtt` | A virtual tabletop tool (e.g. Foundry, Roll20) |
| `AppSetting` | A runtime configuration override (and the managed postable-channel list) |
| `DiscordMessage` | A message (content, embeds and/or link buttons) sent to Discord from the admin panel |
| `DiscordTask` | A Discord action waiting in (or done by) the transactional outbox: type, JSON payload of stable ids, game, status, attempts, next attempt, last error |
| `PermissionGrant` | An RBAC grant: one capability granted to a Discord role or an individual user |
| `ApiRefreshToken` | One refresh token of an API browser session: only its SHA-256 hash is stored, rotated on each use within its login `family_id` (reuse revokes the family), `impersonator_id` while an admin views as a member |
| `AppLog` | A persisted application log record written by the database log handler |
| `Infraction` | A moderation entry against a user (note, reminder or warning, by integer severity): the article breached, its moderation post and the bot's message reporting it there, and the task it came from |
| `Todo` | A task of the admins: title, quote, origin (with its links, or the member's Discord message and the reply to it), deadline, who created, has and finished it, last change and reminder, its message on Discord, and the admins' project it serves |
| `TodoStep` | A subtask, ticked or not |
| `TodoPicture` | A picture of the message a system request was made from, copied until the system exists |
| `TodoLog` | A line of a task's log: who did what and when, comments included |
| `TodoReplySetting` | What an admin usually answers a member whose request is done: a text, a GIF's address |
| `TodoTemplate` | What a common request brings to its task: where it comes from, its keywords, subtasks, and the task's own button |
| `TodoRecap` | How many tasks an admin finished in a month, by origin: what stays of the tasks deleted after 12 months |
| `Decision` | A vote of the admins on Discord: subject, what is decided, end, its rules frozen when asked (majority, minimum of votes, early close), outcome, and its message |
| `DecisionVote` | An admin's vote (for, against, abstain), one each per decision |
| `DecisionEdit` | An admin's edit of a decision, never deleted: who, when, why (a closed one's votes corrected), the fields changed and whether the votes were cleared |
| `DecisionEditVote` | A vote an edit corrected on a closed decision: whose, before and after |
| `Project` | A project of the admins: title, type, status (and what it waits for while « En attente »), person in charge, idle period, deadline (and whether it was recalled), its forum post and when someone last wrote there; its steps are tasks of the todo (`Todo.project_id`) |
| `ProjectKind` | A type of project and the forum tag it is |
| `ProjectValidation` | A request for the admins' opinion on a project (consultation, validation): its recap, its day, who asked, its conclusion once closed, its message in the post; a validation's rules frozen from the decisions' (majority, minimum of votes, early close) and its outcome |
| `ProjectValidationAnswer` | An admin's answer to a request (agree, suggestion, objection, no opinion) and comment (an objection's reason), one each per request |
| `ProjectInterest` | An admin following a project, one each per project |
| `ProjectLog` | A line of a project's log: who changed what |
| `HelpArticle` | An article of the help centre: from the FAQ (the admins') or the guide (`qm/help/`), its texts, audience, other wordings (the guide's and the admins'), related articles, order, published, sent to Discord, what the search reads, the « helped » counts |
| `HelpUnansweredSearch` | A search that found nothing: the question as compared, an example, how often, when last |
| `HelpDiscordMessage` | A message the bot keeps in the FAQ channel, by position, with a digest of what it shows |
| `RuleArticle` | An article of the rules' draft: document (general, GM), order, emoji, title, short version, full text; its id holds across versions |
| `RuleVersion` | A published version of a document: its number and the articles as they were, in order |
| `RuleAcceptance` | A member accepting a version of a document (on QuestMaster or on Discord); it covers the later versions that do not ask again |
| `RulesDiscordMessage` | A message the bot keeps in the rules channel, by position, with a digest of what it shows |
| `MembershipTier` | What joining costs for a season: label, price, text (Markdown), internal-rules link, open or closed, the season's Discord role |
| `Membership` | A member's membership of a season: status (pending, active, expired, cancelled, refunded), payer identity, when the rules were accepted, activation and end |
| `Payment` | One payment of a membership: a HelloAsso checkout (checkout intent and order ids) or a manual entry (cash, cheque, transfer), amount, donation, state |
| `Page` | An editable page of the public site, optionally a sub-page of another (one level), listed in the site menu or not |
| `Post` | A news article ("actualité") of the public site, with an excerpt and a cover image |
| `PostTemplate` | What a news article may start from, with placeholders; the monthly one gives a draft each month |
| `Media` | A file of the admin media library: a re-encoded WebP image (with resized variants) or a PDF |
| `Redirect` | A 301/302 redirection from an old public-site path to a new URL (created automatically when a page or post moves), with how often it was served (`hits`, `last_hit_at`) |
| `SeoMixin` | SEO and social-sharing fields shared by `Page` and `Post` (title, meta description, focus keyphrase, `noindex`, sharing image, score) |

## API Reference

::: core.models
    options:
      show_root_heading: false
      members_order: source

# Discord Sidekick Bot (Slash Commands)

QuestMaster drives Discord **outward** (creating channels/roles, posting embeds through
`DiscordService`). The sidekick bot adds the **inward** direction: members type slash commands
inside their game's Discord channel and QuestMaster performs the same action a button click
would, then replies ephemerally in Discord.

## Available commands

All commands except `/badges`, `/mon-agenda`, `/signaler`, `/aide`, `/accueillir`, `/role-mj` and the admin commands are scoped to
the **game's Discord channel** (the game is resolved from the channel the command is run in).
Dates use the `JJ/MM/AAAA HH:MM` format; durations use `3h` / `2h30` forms.

| Command | Description | Who |
| --- | --- | --- |
| `/info` | Compact game summary (announcement URL, role or player list, next session, status) | anyone in the channel |
| `/signaler <message> [motif] [personne] [session]` | Report something to the admins: a task of their [todo](admin.md#todo). `motif` is one of the web dialog's templates (the task's title), `personne` a member, `session` a session start. In a game channel it references the game and goes through `GameService.send_alert` (participants only, same as the "Signaler" button): the person must be the GM or a player, the session one of the game's. Anywhere else it carries the caller, the message, the reason and the person | anyone (participants only in a game channel) |
| `/aide <question>` | Search the [help centre](admin.md#help-centre): the best article and three more, or « nothing found » (the question is then listed for the admins, without who asked); the admins' guide answers admins only (from the roles the interaction gives); works in any channel | anyone |
| `/notifier <message>` | Notify the game's players in the channel | GM, admins |
| `/ajouter-session <debut> [duree] [fin]` | Add a game session and post the embed. Without `duree`/`fin`, the game's configured session length is used | GM, admins |
| `/editer-session <debut> <nouveau_debut> [duree] [nouvelle_fin]` | Reschedule the session starting at `debut`. Without `duree`/`nouvelle_fin`, the session keeps its current duration | GM, admins |
| `/supprimer-session <debut>` | Delete the session starting at `debut` | GM, admins |
| `/inscrire <membre>` | Register a member to the game (forced, like the web management flow; the member must hold the Discord player role) | GM, admins |
| `/desinscrire <membre>` | Unregister a member from the game | GM, admins |
| `/ouvrir` | Reopen a closed game to registrations | GM, admins |
| `/fermer` | Close an open game to registrations | GM, admins |
| `/publier` | Publish the channel's announcement if it isn't published yet (e.g. after a silent publish, once reopened with `/ouvrir`; pure drafts have no channel and are published from the website) | GM, admins |
| `/pause [jusquau]` | Pause the channel's campaign: no session reminders, and a message in the channel with a **Reprendre la campagne** button. `jusquau` (`JJ/MM/AAAA`) is the day it resumes by itself, at 9 a.m.; run it again to change that day. One-shots are refused | GM, admins |
| `/reprendre` | Resume the paused campaign (same as the message's button) | GM, admins |
| `/badges [membre]` | Show a member's trophies (the caller's by default); works in any channel | anyone |
| `/mon-agenda` | Show the caller's upcoming sessions (MJ, joueur·euse, spectateur·ice), same data as the website's "Mon agenda" panel; works in any channel | anyone |
| `/avertir <membre> <raison> [gravite] [article] [lien]` | Record a moderation infraction against a member (same as the admin "Modération" page); `article` offers the articles of the rules in force while it is typed (autocompletion), and under each the breaches of its sanctions table: with the member already chosen, each says the sanction the table plans for them (« → 2e fois : Avertissement »), and the reply repeats it with the warnings they had (only an admin is shown that sanction while typing); nothing is posted publicly and the member is not notified; works in any channel. Hidden from members without the Administrator permission (`default_member_permissions`), like `/infractions`; the server's **Integrations** settings can open both to the admin role | admins |
| `/infractions <membre>` | List a member's infractions, newest first (mirrors the historical Mee6 `!infractions`); works in any channel | admins |
| `/todo <titre> [date_limite]` | Add a task to the admins' [todo](admin.md#todo); `date_limite` is a day (`JJ/MM/AAAA`); works in any channel | admins |
| `/decision` | Ask the admins to [decide by a vote](admin.md#decisions), through a form; works in any channel | admins |
| `/projet` | Start an [admins' project](admin.md#projects), or bring in the post of the projects' forum it is run in | admins |
| `/accueillir <membre> <tranche>` | Let a new member in: account, player role and [age bracket](admin.md#welcoming-a-member) (15-17, or 18 and over). **Nothing is posted**: whoever runs it writes the welcome themselves. A 15-17 also gets the « téléphone rouge » channel, which they are to be told in private. Run again, it changes the bracket; works in any channel | admins, holders of `member.welcome` |
| `/role-mj [membre]` | Alone: ask for the [GM role](admin.md#giving-the-gm-role) for oneself, which is given at once, sent to the admins or refused, as the setting says. With a member: give it to them, whatever the setting. Refused without the player role; works in any channel | anyone; with a member, admins and holders of `gm_role.grant` |
| **Accueillir** (a message's menu, **Applications**) | `/accueillir` from a member's presentation: a form offers the message's author (who can be changed) and asks the bracket; once sent it runs `/accueillir`. Refused at once on a bot's message or one's own | admins, holders of `member.welcome` |
| **Ajouter à la todo** (a message's menu, **Applications**) | Make a task of a member's message, through a form; works in any channel. Discord shows it to everyone; only admins get the form (the server's **Integrations** settings can restrict it) | admins |

Bot replies are **ephemeral** (only the invoking user sees them); the side effects (the admins'
task, session embed, player notification) are posted publicly through the existing embed
paths, exactly as the web buttons do. A user-facing help page is available in the app under
**Aide → Commandes Discord** (`/aide/commandes-discord/`); it lists the commands of the reader's role.

## How it works

The bot uses Discord's **HTTP Interactions** model — no long-lived gateway process:

1. Discord signs each interaction with the application's Ed25519 key and POSTs it to
   `/discord/interactions` (`qm/discord_interactions.py`).
2. The blueprint verifies the signature over the raw request body against
   `DISCORD_PUBLIC_KEY`. Invalid or missing signatures get a `401`. **The signature is the
   authentication** — no OAuth, JWT, or session is involved; the verified payload already
   contains the caller's Discord user ID.
3. Read-only commands (`/info`) are answered inline in the HTTP response. Mutating commands
   return a **deferred acknowledgement** within Discord's 3-second window, run in a background
   thread (with a Flask app context), and deliver the outcome as a follow-up message.
   The **Reprendre la campagne** button under a pause's message (interaction type 3, `custom_id`
   `game:resume`) takes the same path and runs `/reprendre`: everyone in the channel sees it,
   only the GM and the admins may use it.
4. `DiscordCommandService` (`core/services/discord_command.py`) resolves the invoking user
   (`UserService.get_or_create` + `refresh_roles()`) and the game
   (`GameRepository.get_by_channel`), enforces the same GM/admin/participant rules as the web
   API, and calls the **existing services** — no business logic is duplicated.

### Buttons and forms

The messages of the admins' tasks carry buttons. A click, and the form it may open (subtasks,
comment, reply to the member), reach the same signed endpoint and go to `TodoInteractionService`
(`core/services/todo_interaction.py`), which answers inline: the message updated, a form, or an
ephemeral refusal. The admin role is checked on each one, from the roles Discord sends (and signs)
with it. A `custom_id` reads `todo:<action>:<task id>`. « Ajouter à la todo » goes there too; its
form's id carries the message and the template found
(`todo:add:<channel>:<message>:<template or 0>:<author>`), which Discord does not send again with the
form; its text waits in the cache for 15 minutes, to be quoted in the task.

« Accueillir » goes to `WelcomeInteractionService` (`core/services/welcome_interaction.py`), which opens its form
inline, with no call to Discord, so with no permission check yet. The sent form (`custom_id` `accueillir`, fields
`membre`, a member picker, and `tranche`) is deferred like a command and runs `/accueillir`'s handler, which reads a
field as it reads the option of that name (`DiscordCommandService.FORM_COMMANDS`); Discord sends the picked member in
`resolved` as it does for an option.

`/projet` goes to `ProjectInteractionService` (`core/services/project_interaction.py`): in a post of the projects'
forum it opens a form to bring that post in (`projet:import:<post id>`), anywhere else a form for a new project
(`projet:new:0`); the type is a select menu, « Je le porte » a checkbox. The buttons of a request's message
(`projet:answer-<agree|suggestion|objection|no_opinion>:<validation id>`) record the admin's answer, keeping a comment
given on the page, and redraw the message with the tally; a closed request or ended project says so, to them alone.
« Objection » first opens a form for its reason (`projet:objection:<validation id>`), which the bot then posts in the
project's post.

`/decision` and the buttons of its message go to `DecisionInteractionService`
(`core/services/decision_interaction.py`) in the same way, with `decision:<action>:<decision id>`. Closing or
cancelling asks for a confirmation only its author sees.

`/aide` and the **Réponse** buttons of the FAQ channel (`help:<article id>`) go to `HelpInteractionService`
(`core/services/help_interaction.py`), answered inline and seen by the asker only; an article unpublished since
answers that it is gone. The rules channel's **Détail** buttons (`rules:<article id>`) go to
`RulesInteractionService` (`core/services/rules_interaction.py`) the same way: the full text of the version in
force, seen by the reader only. So do its **J'accepte** buttons (`rules-accept:<document>`), which record that the
reader accepts the version in force; a reader without an account (a newcomer, before `/accueillir`) gets one on the
spot, named from the click, without waiting on Discord for their profile.

## Setup

### 1. Configuration

Two environment variables complement the existing Discord settings:

```ini
DISCORD_PUBLIC_KEY=""  # Developer Portal → your app → General Information → Public Key
DISCORD_APP_ID=""      # Application ID; defaults to DISCORD_CLIENT_ID when unset
```

### 2. Register the slash commands

Command definitions live in `qm/cli.py` (`SLASH_COMMANDS`). Register (or update) them
with the Flask CLI after each deploy that changes them:

```bash
uv run flask sync-discord-commands
```

This performs a **bulk overwrite** of the guild's application commands
(`PUT /applications/{app_id}/guilds/{guild_id}/commands`). Registration is guild-scoped on
purpose: it propagates instantly (global commands can take up to an hour) and QuestMaster
serves a single guild.

### 3. Set the Interactions Endpoint URL

In the [Discord Developer Portal](https://discord.com/developers/applications), open your
application → **General Information** → **Interactions Endpoint URL** and set it to:

```text
https://<your-host>/discord/interactions
```

Discord immediately sends a signed `PING` to validate the endpoint; QuestMaster answers with
`PONG`, so the URL is accepted as long as `DISCORD_PUBLIC_KEY` is configured and the app is
reachable over HTTPS.

!!! note "Local development"
    The endpoint must be publicly reachable for live testing — use a tunnel such as
    `cloudflared`. For everyday development the pipeline is covered by unit tests that POST
    payloads signed with a locally generated Ed25519 key
    (`tests/test_discord_interactions.py`).

## Security notes

- Every request is rejected (`401`) unless the Ed25519 signature over
  `timestamp + raw_body` verifies against `DISCORD_PUBLIC_KEY`.
- The bot trusts only the signed `member.user.id` for who calls; `/accueillir` (and its form) and `/role-mj` take
  their member only if Discord lists them among the server's (`resolved.members`).
- The endpoint is signature-protected.
- Mutating commands enforce the same authorization rules as the API; unauthorized
  callers get an ephemeral refusal and no action is taken.

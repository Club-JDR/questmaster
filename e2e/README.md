# Browser end-to-end tests

[Playwright](https://playwright.dev/) scenarios against the complete stack, run
by the `e2e` CI job on the image the tests job built.

## Running locally

```sh
docker compose -f docker-compose.yml -f docker-compose.e2e.yml up -d --build --wait front site
npx playwright install chromium   # once
npm run test:e2e
SITE_URL=http://localhost:8102 npm run test:e2e:site   # the public site, after: on the seeded content
docker compose -f docker-compose.yml -f docker-compose.e2e.yml down -v   # drop the E2E database
```

The stack (`docker-compose.e2e.yml`) is its own Compose project (`questmaster-e2e`):
own containers, a fresh database, only the `front` container published (http://localhost:8100: pages, and the API
and the live updates (`events`, which `front` waits for here) behind it)
and the public site's (http://localhost:8102),
so it runs next to the dev stack. Point the suite elsewhere with `E2E_BASE_URL`, and
change how `flask` commands run with `E2E_FLASK_COMMAND` (default: `docker compose ... exec back
flask --app qm`). Its gunicorn never recycles workers (`GUNICORN_MAX_REQUESTS=0`):
one suite is about 1000 requests per worker, and a recycle mid-run stalled pages past the
5 s expect timeout, failing a different test each run. `expectAccessible` waits for running
transitions first (a dialog fading in has half-transparent text).

## How logging in works without Discord

`global-setup.ts` runs `flask e2e-seed --sessions N` in the back container (registered
only with `QM_E2E=1`, see `qm/e2e.py`). It creates fixture users, badges, a special
event with an awarded game, an admins' project with a deadline and a dated task (the projects tour's card), primes the Discord role and profile caches for the fixture
users (so the app treats them as club players with a name, without asking Discord) and
opens N API sessions for the player (and `GM_SESSIONS` for the GM, `ADMIN_SESSIONS` for the
admin, `VOLUNTEER_SESSIONS` for the volunteer: a GM blocked from posting, holding two delegated
capabilities). Refresh tokens are single-use, so each test that sets `test.use({ loggedIn: true })`
(the player), `test.use({ asGm: true })` (the GM), `test.use({ asAdmin: true })` (the admin) or
`test.use({ asVolunteer: true })` (the volunteer) claims its own (`fixtures.ts`): its browser
starts with the refresh cookie a Discord login would have set; `inBrowserOf()` opens a second
one, as someone else. A scenario that changes data
works on fixtures nobody else reads: the GM's campaign (`gmGame`) and the roster and lifecycle
scenarios' games (`lifeGames`, one per scenario) are reset on each seed, and the rows the
scenarios create (`E2E Annonce …`, `E2E Admin …`) are deleted by it.

## Discord

The stack's Discord is a fake (`fake_discord/server.py`, standard library only, port 8101 on the
host). The app calls it in place of `discord.com` (`QM_E2E_DISCORD_URL`, only read with `QM_E2E=1`).
It refuses what Discord refuses (unknown channel, role, member…), keeps the resulting server and a journal of the bot's requests,
and starts over with each seed. A new Discord call in `core/client/` needs its route there.

`discord.spec.ts` covers the journeys that touch Discord: publish (from a draft, from the new-game
form with a past date, after a silent opening), sessions, sign-up, notification, report,
access reconcile, rename, archive, refusals, the admins' todo (page, buttons, forms, a member's message and its answer, a template and the system it creates, reminder), the roleless mode, categories, messages, the login. `discord.ts` reads the
server (`discordState()`), runs the outbox (`drain()`: the stack has no scheduler) or the daily access check
(`reconcile()`), and makes the next requests fail (`failNext()`).

It is its own Playwright project, one test at a time, after the others (draining runs every due task, theirs
included). Alone: `npx playwright test -c e2e --project discord --no-deps`.

## HelloAsso

HelloAsso is a fake too (`fake_helloasso/server.py`, standard library only, port 8103 on the
host): the back calls it as HelloAsso's API (`HELLOASSO_API_BASE=http://helloasso:8300`), and the
browser pays on its page, which returns to `/adherer/merci/` as HelloAsso does. `helloasso.ts`
reads the checkout intents (`intents()`) and refunds one, then notifies the app's webhook
(`refund()`). The seed deletes every season, membership and payment: joining starts closed.

`membership.spec.ts` runs serially (the season is shared): the closed page, an admin opening the
season, a player joining with a donation, the role, a refund taking it back, then the admin's
correction and manual entry, with axe on each step.

## Projects

`chromium` runs every scenario but the Discord ones. The journeys tagged `@smoke`
(`test("…", { tag: "@smoke" }, …)`) run again in `phone` (Pixel 7), `firefox` and `webkit`
(Safari's engine): tag a journey there only if it can run in parallel with itself (unique
names, nothing shared it changes). `kudos` (`kudos.spec.ts`) runs after them, alone: the thumbs-up
it leaves shows the GM a toast on every page, which would cover what the GM's scenarios click.
`discord` runs last (see above), on its own.
Locally, 4 workers: more starve the stack and tests chaining accessibility checks time out.

## Slash commands and the scheduler

`discord.ts` signs interactions as Discord does (`interact()`, `slashCommand()`), with a test key
whose public half is `DISCORD_PUBLIC_KEY` in `docker-compose.e2e.yml`; a deferred command's
answer is in the fake's `followups`. The stack has no scheduler: `runJob()` runs one of its jobs
(`flask e2e-run-job`, the jobs in `E2E_JOBS`), and `sessionSoon()` brings a game's next session
two hours ahead, inside the reminder horizon.

## Writing a scenario

- Import `test` and `expect` from `./fixtures`, not from `@playwright/test`.
- Read fixture names and ids with `seed()`; never depend on data a test creates
  elsewhere (tests run in parallel).
- End each page state worth checking with `expectAccessible(page)` (axe-core, WCAG 2.2
  A/AA rules), in both themes (`useTheme(page, "dark")`).
- Prefer roles and accessible names (`getByRole`) to CSS selectors: they double as an
  accessibility check.

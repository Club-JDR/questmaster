# Browser end-to-end tests

[Playwright](https://playwright.dev/) scenarios against the complete stack, run
by the `e2e` CI job on the image the tests job built.

## Running locally

```sh
docker compose -f docker-compose.yml -f docker-compose.e2e.yml up -d --build --wait front
npx playwright install chromium   # once
npm run test:e2e
docker compose -f docker-compose.yml -f docker-compose.e2e.yml down -v   # drop the E2E database
```

The stack (`docker-compose.e2e.yml`) is its own Compose project (`questmaster-e2e`):
own containers, a fresh database, only the `front` container published (http://localhost:8100: pages, and the API behind it),
so it runs next to the dev stack. Point the suite elsewhere with `E2E_BASE_URL`, and
change how the seed runs with `E2E_SEED_COMMAND` (default: `docker compose ... exec back
flask --app qm e2e-seed`). Its gunicorn never recycles workers (`GUNICORN_MAX_REQUESTS=0`):
one suite is about 1000 requests per worker, and a recycle mid-run stalled pages past the
5 s expect timeout, failing a different test each run. `expectAccessible` waits for running
transitions first (a dialog fading in has half-transparent text).

## How logging in works without Discord

`global-setup.ts` runs `flask e2e-seed --sessions N` in the back container (registered
only with `QM_E2E=1`, see `qm/e2e.py`). It creates fixture users, badges and a special
event with an awarded game, primes the Discord role and profile caches for the fixture
users (so the app treats them as club players with a name, without asking Discord) and
opens N API sessions for the player (and `GM_SESSIONS` for the GM, `ADMIN_SESSIONS` for the
admin). Refresh tokens are single-use, so each test that sets `test.use({ loggedIn: true })`
(the player), `test.use({ asGm: true })` (the GM) or `test.use({ asAdmin: true })` (the admin)
claims its own (`fixtures.ts`): its browser starts with the refresh cookie a Discord login
would have set. A scenario that changes data
works on fixtures nobody else reads: the GM's campaign (`gmGame`) is reset on each seed, and
the rows the admin scenarios create (`E2E Admin …`) are deleted by it.

## Writing a scenario

- Import `test` and `expect` from `./fixtures`, not from `@playwright/test`.
- Read fixture names and ids with `seed()`; never depend on data a test creates
  elsewhere (tests run in parallel).
- End each page state worth checking with `expectAccessible(page)` (axe-core, WCAG 2.2
  A/AA rules), in both themes (`useTheme(page, "dark")`).
- Prefer roles and accessible names (`getByRole`) to CSS selectors: they double as an
  accessibility check.

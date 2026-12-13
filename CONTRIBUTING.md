# Contributing to QuestMaster

Thanks for your interest in contributing! Here's how to get started.

## Getting started

1. Fork the repo and create a branch from `main`.
2. Set up your local environment — see the [Getting Started Guide](docs/getting-started.md) for instructions.
3. Make your changes, following the guidelines below.
4. Open a pull request against `main`.

## Commit messages

All commits must follow the [Conventional Commits](https://www.conventionalcommits.org/) format. Examples:

- `feat: add trophy leaderboard`
- `fix: prevent duplicate session registrations`
- `refactor: extract game validation into service layer`
- `docs: update local setup instructions`
- `test: add unit tests for UserService`

## Code style

- Format with [Ruff](https://docs.astral.sh/ruff/): `uv run ruff format core/ qm/ config/ tests/`
- Lint and sort imports with [Ruff](https://docs.astral.sh/ruff/): `uv run ruff check core/ qm/ config/ tests/`
- Lint docstrings (google-style) with [pydoclint](https://github.com/jsh9/pydoclint): `uv run pydoclint core/ qm/`

These are the paths CI and pre-commit check (`migrations/` and `docs/` are left out). `pre-commit run --all-files` runs all three at once.

A [pre-commit](https://pre-commit.com/) configuration is provided. Install the hooks to run these checks automatically before each commit:

```sh
uv tool install pre-commit
pre-commit install
```

### Frontend

Both fronts use [DaisyUI v5](https://daisyui.com/) + [Tailwind v4](https://tailwindcss.com/). Stylesheets, tokens and shared images live in `assets/`. QuestMaster's Vue front is built by [Vite](https://vitejs.dev/) (`vite.config.js`) into `front/qm/dist/` (gitignored); the public site (`front/vitrine/`, Nuxt, stylesheet in `assets/vitrine/`) by `npm run build:site` (see `front/vitrine/README.md`).

```sh
npm install
npm run dev           # QuestMaster's front, hot reload on port 8000 (API: `uv run flask run --debug`)
npm run build         # production build (runs tokens:check first)
npm run dev:site      # the public site (Nuxt dev server, port 8080)
```

The Docker build does it for the `front` image.

#### Club JDR design system

Colours, fonts and contrast rules shared by every club app (QuestMaster, the public site, future apps) live in a single file: `assets/brand/tokens.json`.

- **`brand`**: the club palette (Nuit, Violet, Or, Orange, Ivoire…); **`semantic`**: fixed, theme-independent colours (one-shot, campagne, 16+, 18+, info); **`font`**: Bebas Neue and Atkinson Hyperlegible.
- **`themes`**: the DaisyUI roles (`primary`, `base-100`…) of QuestMaster's toggled `light`/`dark` themes and of the fixed `nuit` theme (the public site, and the club header in every app). A value can reference another token, e.g. `"{brand.violet}"`.
- **`contrast`**: the colour pairs that must stay readable, and the ones to avoid.

After editing it, run `npm run tokens` and commit the regenerated files:

| Generated file | Used by |
| --- | --- |
| `assets/brand/generated/tokens.css` | `:root { --cj-* }` custom properties, imported by both stylesheets |
| `assets/brand/generated/daisyui-themes.css` | The `light`, `dark` and `nuit` DaisyUI themes, imported by both stylesheets |
| `assets/public/brand/tokens.json` | Resolved tokens + measured contrasts, served at `/brand/tokens.json` and shown on the admin **Charte graphique** page (`/admin/charte/`) |

`npm run build` first runs `npm run tokens:check`, which fails when a generated file is stale or when a contrast pair drops below its WCAG minimum (theme pairs such as `primary-content` on `primary` or `*-accent` on `base-100` are checked automatically).

In CSS, never hardcode a brand colour: use `var(--cj-…)` for fixed colours, or the DaisyUI roles (`--color-primary`…) when the colour should follow the theme.

**Glass surfaces (QuestMaster, light and dark themes).** Pages sit on a backdrop (a banner-colour haze and faint dice, `AppBackdrop.vue`), and page surfaces are liquid glass over it: every `bg-base-100` card, `collapse` and bordered `rounded-box` panel shows base-100 at 50% with little blur (3px), strong saturation, a gradient rim that catches the light, a top-left sheen (light only) and a deep drop shadow. Navigation surfaces (the admin sidebar, the game search panel) add `glass-nav`: a clearer tint (`glass`, 35% light, 40% dark) that holds only `base-content`, `/70` and `primary`, never `*-accent`. Buttons get a lit top edge and outline buttons a glass fill; the game hero's info bar is dark glass (`hero-glass`). Inside the glass, `base-200` (header/footer bands, hover rows, dividers) becomes a veil that darkens it, and zebra stripes a lighter one: Nuit at 5% / 4% in light, Ombre at 22% / 14% in dark (where base-200 is darker than the card). These values and the haze live in `themes.light.frost` and `themes.dark.frost` of `tokens.json` (generated as `--cj-<theme>-frost-*` / `--cj-<theme>-backdrop-haze`, mapped to `--frost-*` per theme in `assets/css/main.css`), next to `worst-backdrop`: the colour a card can sit on that is closest to the text (darkest in light, lightest in dark), after the glass filters. The build checks `base-content`, its `/70` floor, `primary` and every `*-accent` on the glass, the veil and the zebra, and the three navigation texts on the `glass-nav` tint, over that colour; the results are on the charte page (*Surfaces givrées*). Recompute `worst-backdrop` whenever the haze gradient, its opacity, the dice inks or the glass filters change. `prefers-reduced-transparency` turns every glass surface opaque. The fixed `nuit` theme (public site, club header) is not frosted. When building UI:

- Surfaces laid *over* content (menus, typeahead lists, popovers, modals, inputs) stay opaque: don't give them the frosted classes.
- Secondary text never goes below `text-base-content/70`.
- A band flush with a card's edge has no radius of its own; the card (`overflow-hidden`) clips it. Exception: a card whose tooltips must overlap its edges (the game page's player roster) drops `overflow-hidden`, and its flush bands take `rounded-t-box` / `rounded-b-box` instead.
- Decorative icon discs (free seat, empty state, stat) use the `stat-icon` utility, not a faded grey icon.
- To bring a surface forward, set `z-index` only, never `position` (a `sticky` card would lose its stickiness).
- The glass draws its own rim and shadow: don't add `shadow-*` or `border border-base-300` to a glass surface.
- Tables sit in a `card bg-base-100 overflow-x-auto`, `table-zebra` by default; admin lists use `table-sm` when rows are dense (several dates, ids or actions per row). `table-xs` is for tables nested in another panel (the charte, a help popover).

**Search bars.** Every list searches through `front/shared/components/SmartSearch.vue`: one field for free text and `clé:valeur` filters (`-clé:` to exclude, `clé:a,b` for either, dates as `AAAA-MM-JJ`, `aujourdhui`, `-7j`), coloured as typed, with suggestions (WAI-ARIA combobox), a correction for a mistyped key or value, the active filters as removable chips and quick queries instead of rows of filter buttons. The language lives in `front/shared/search/` (pure, tested). A page declares its fields as a `SearchSchema` (keys in French, aliases, values with labels, what may be excluded or combined) and converts the parsed clauses to and from the query string it already had, so links and the API don't change (examples: `games.ts`, `ModerationAdminPage.vue`, `AppLogsAdminPage.vue`). Numbers take `3`, `>3`, `<=3` (`tentatives:>3`, `seo:<50`). An admin list passes its fields to `AdminSearchBar.vue`, which keeps the whole query in `?q=`; `front/qm/admin/search.ts` reads it back: `matchesFilters` for a list loaded whole, `pickedOf`/`flagParam`/`boundsParams`/`periodParams` for the API's parameters (`yesNoField` for an `oui`/`non` filter). Without fields, everything is text.

With `quick-toggles` (the game list), each quick query is one clause added to the search, or taken out when it is there, its button pressed meanwhile (`toggleQuick`, `quickApplied` in `query.ts`): values of one key join (`moi:joueur` + `moi:mj` = `moi:joueur,mj`), a `-clé:` quick query reads as "all but" (`-statut:brouillon`), different keys combine. An enum choice is written back the shorter way (`enumClause`): `statut:ouverte`, or `-statut:brouillon` for all but one; nothing when every value is kept, unless the field says every value still filters (`everyValueFilters`: `moi:`, `événement:`). The game list's field shows every filter that applies, the default `statut:ouverte` of a bare `/annonces/` included. The header's quick search (`PowerBar.vue`) reads the same fields and starts a new search.

Both apps use the same stack (Tailwind v4 + DaisyUI v5) and share, besides the tokens:

- `assets/brand/fonts.css`: the self-hosted brand fonts;
- `assets/brand/components.css`: the club header styles, the `btn-orange` call-to-action and the `nav:` breakpoint (1100px, where the header switches to its hamburger menu);
- `front/shared/components/ClubHeader.vue`: the club header. Each app fills its slots (desktop menu, hamburger menu, actions) and picks its placement (sticky bar for QuestMaster, overlay on the hero for the site).

### Vue front (`front/`)

QuestMaster's pages are a [Vue 3](https://vuejs.org/) + TypeScript front that only talks to the REST API (`/api/v1/`), served by the `front` container (nginx, `docker/front/`): the static build for every page path, `/api/` and `/discord/` passed to `back` (one origin, no CORS), `/api/v1/events/` (live game updates, server-sent events) to `events`, `/config.json` for the deployment's values (version, public site URL).

```text
front/
  shared/          # shared by every front app
    api/client.ts  #   typed fetch wrapper: access token in memory, renewed by POST /auth/refresh/
    api/schema.d.ts#   GENERATED from docs/api/openapi.yml (npm run front:types), committed
    components/    #   ClubHeader.vue, LoadStatus.vue, ModalDialog.vue...
    composables/   #   useSession (current user, login URL, logout)
    a11y.ts        #   per-route <title>, focus on the new page's h1, live announcement
  qm/              # QuestMaster: index.html, App.vue (the page shell), routes.ts, pages/
```

```sh
npm run dev             # Vite dev server on port 8000; API calls go to QM_API_URL (default http://127.0.0.1:5000)
npm run build:front     # types vs the spec (--check), vue-tsc, then Vite → front/qm/dist/ (gitignored)
npm run test:front      # Vitest (unit + component tests, *.test.ts next to the code)
npm run front:types     # regenerate front/shared/api/schema.d.ts after editing docs/api/openapi.yml
```

Running everything locally: see [Getting started](https://club-jdr.github.io/questmaster/getting-started/#local-development-recommended).

Adding a page:

1. Every call the page makes exists in the API, with tests and `docs/api/openapi.yml` paths (precise response schemas, `required` fields: the TypeScript types come from them).
   A public page's endpoints are `api_login_optional` (documented `security: [{}, {bearerAuth: []}]`), and expose users through `User.to_public_dict()` only.
2. Add the route to `front/qm/routes.ts` (with `meta.title`); links between pages are `RouterLink`s. A path never changes without a redirect: game URLs live in Discord embeds. A path must not end in an extension (nginx answers 404 to those), nor start with `/api/`, `/discord/`, `/assets/`, `/brand/` or `/static/`.
3. Add Vitest tests and a Playwright scenario with an axe check in both themes (`e2e/`).

Login: `loginUrl(route.fullPath)` navigates to `/api/v1/auth/discord/login/?next=…`, which comes back with the refresh cookie set, or with `?auth_error=<code>` (shown and dropped by `front/qm/authError.ts`). Logout: `POST /api/v1/auth/logout/`. There is no Flask session.

## Architecture

The codebase follows a layered architecture. When adding or modifying code, respect these boundaries:

| Layer | Location | Responsibility | Rules |
|---|---|---|---|
| **Models** | `core/models/` | SQLAlchemy models, relationships, constraints | No business logic, no Flask imports |
| **Repositories** | `core/repositories/` | Data access (queries, CRUD) | No validation, no business rules, no Flask context |
| **Services** | `core/services/` | Business logic, validation, transactions | No direct Flask request/session access |
| **API** | `qm/api/` | HTTP handling (parse input, call services, return response) | No business logic |

`core/` never imports from `qm/`. The public site (`front/vitrine/`) has no Python: it reads the API.

New logic should go in the **service layer**. API endpoints should stay thin.

## Tests

- Use `pytest`
- Add or update tests when changing service logic
- Mock external services (Discord, VTT APIs)
- Run the test suite before pushing:

  ```sh
  uv run pytest tests/ -m "not integration"
  ```

- Front: `npm run test:front` (Vitest, see "Vue front" above)

### Browser end-to-end tests (Playwright)

`e2e/` drives a real browser against the complete stack (Flask, PostgreSQL, Redis, built front) started with `docker-compose.e2e.yml`, an isolated project (`questmaster-e2e`: own containers and a fresh database, `front` on port 8100). It needs no Discord account: Discord is a fake (`e2e/fake_discord/`), and `flask e2e-seed` (only registered with `QM_E2E=1`, see `qm/e2e.py`) creates fixture users with primed role/profile caches and opens their API sessions. See [e2e/README.md](https://github.com/Club-JDR/questmaster/blob/main/e2e/README.md).

```sh
docker compose -f docker-compose.yml -f docker-compose.e2e.yml up -d --build --wait front
npx playwright install chromium   # once
npm run test:e2e
docker compose -f docker-compose.yml -f docker-compose.e2e.yml down -v
```

### Live Discord tests

The `integration` tests call the real Discord test server (credentials in `.env`). What they create there
is named with the run's tag (`tests/discord_live.py`: start a name with `PREFIX` or `SLUG_PREFIX`) and deleted at the end
of the session, pass or fail; the next session sweeps what an interrupted run left. Messages may stay.

### Test database lifecycle

Tests run against a real (PostgreSQL) database. Reference data is seeded
idempotently, so the suite can run safely against a database that already
contains data — re-runs won't fail on duplicate keys.

By default, tables are **not** dropped on teardown, so your local test
database is left intact between runs. Pass `--drop-db` to wipe all tables
after the run (used by CI for a guaranteed clean slate):

```sh
uv run pytest tests/ --drop-db
```

Setting the `CI` environment variable has the same effect as `--drop-db`.

## CI Pipeline

Every pull request is checked by the CI pipeline which runs:

- **Conventional commit check** — all commits must follow the [conventional commits](https://www.conventionalcommits.org/) format.
- **Linting** — formatting, import ordering, and static analysis with [Ruff](https://docs.astral.sh/ruff/) and docstring lint with [pydoclint](https://github.com/jsh9/pydoclint).
- **Frontend build** — `npm ci && npm run build` runs in a dedicated Docker stage; the result is the `front` image (nginx).
- **Front tests** — Vitest with coverage (`npm run test:front -- --coverage`, LCOV in `test-results/front-coverage/`); the Docker build also checks the generated API types against `docs/api/openapi.yml` and type-checks the front (`vue-tsc`).
- **Tests and coverage** — pytest (structural validation of `docs/api/openapi.yml` included) runs with coverage.
- **SonarCloud** — once both test jobs pass, one [SonarCloud](https://sonarcloud.io/dashboard?id=Club-JDR_questmaster) analysis covers the Python and the TypeScript/Vue code (`sonar-project.properties`) with both coverage reports.
- **Live Discord tests** — the `integration` tests, on the real Discord test server. Non-blocking: nothing waits for them.
- **E2E tests** — after the tests job, Playwright runs against the images it built (`docker-compose.e2e.yml`, no secrets needed). Releases and image pushes wait for it.

On merge to `main`, [release-please](https://github.com/googleapis/release-please) creates or updates a release PR. It bumps the version in `pyproject.toml` and `uv.lock` (`release-please-config.json`, `.release-please-manifest.json`). Merging that PR creates a GitHub release and a version tag automatically, the CI also pushes the Docker images (`questmaster`, `questmaster-front`, `club-jdr-site`) to GHCR.

Dependencies are kept up to date by [Renovate](https://docs.renovatebot.com/), which opens PRs for new versions of Python packages, Docker base images, and GitHub Actions.

## Reporting issues

- [Bug report](https://github.com/Club-JDR/questmaster/issues/new?template=bug_report.md)
- [Feature request](https://github.com/Club-JDR/questmaster/issues/new?template=feature_request.md)

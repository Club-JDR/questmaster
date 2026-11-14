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

- Format with [Ruff](https://docs.astral.sh/ruff/): `uv run ruff format core/ qm/ vitrine/ config/ tests/`
- Lint and sort imports with [Ruff](https://docs.astral.sh/ruff/): `uv run ruff check core/ qm/ vitrine/ config/ tests/`
- Lint docstrings (google-style) with [pydoclint](https://github.com/jsh9/pydoclint): `uv run pydoclint core/ qm/ vitrine/`

These are the paths CI and pre-commit check (`migrations/` and `docs/` are left out). `pre-commit run --all-files` runs all three at once.

A [pre-commit](https://pre-commit.com/) configuration is provided. Install the hooks to run these checks automatically before each commit:

```sh
uv tool install pre-commit
pre-commit install
```

### Frontend

Templates use [DaisyUI v5](https://daisyui.com/) + [Tailwind v4](https://tailwindcss.com/), built with [Vite](https://vitejs.dev/). Source lives in `assets/`; built output goes to `qm/static/dist/` for QuestMaster (`vite.config.js`) and `vitrine/static/dist/` for the public site (`vite.vitrine.config.js`, entry points in `assets/vitrine/`), both gitignored.

```sh
npm install
npm run build         # production build of both apps (runs tokens:check first)
npm run dev           # watch mode for QuestMaster
npm run dev:vitrine   # watch mode for the public site
```

Docker Compose users don't need to run this locally — the Docker build handles it automatically in a dedicated `frontend-builder` stage.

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
| `assets/public/brand/tokens.json` | Resolved tokens + measured contrasts, served at `/static/dist/brand/tokens.json` and shown on the admin **Charte graphique** page (`/admin/charte/`) |

`npm run build` first runs `npm run tokens:check`, which fails when a generated file is stale or when a contrast pair drops below its WCAG minimum (theme pairs such as `primary-content` on `primary` or `*-accent` on `base-100` are checked automatically).

In CSS, never hardcode a brand colour: use `var(--cj-…)` for fixed colours, or the DaisyUI roles (`--color-primary`…) when the colour should follow the theme.

**Frosted surfaces (QuestMaster, light and dark themes).** Pages sit on a backdrop (a banner-colour haze and faint dice, `qm/templates/_backdrop.j2`), and page surfaces are frosted glass over it: every `bg-base-100` card, `collapse` and bordered `rounded-box` panel shows base-100 at 55% with a blur and a thin rim. Inside them, `base-200` (header/footer bands, hover rows, dividers) becomes a veil that darkens the glass, and zebra stripes a lighter one: Nuit at 7% / 4% in light, Ombre at 22% / 14% in dark (where base-200 is darker than the card). These values and the haze live in `themes.light.frost` and `themes.dark.frost` of `tokens.json` (generated as `--cj-<theme>-frost-*` / `--cj-<theme>-backdrop-haze`, mapped to `--frost-*` per theme in `assets/css/main.css`), next to `worst-backdrop`: the colour a card can sit on that is closest to the text (darkest in light, lightest in dark). The build checks `base-content`, its `/70` floor, `primary` and every `*-accent` on the glass, the veil and the zebra over that colour; the results are on the charte page (*Surfaces givrées*). Recompute `worst-backdrop` whenever the haze gradient, its opacity or the dice inks change. The fixed `nuit` theme (public site, club header) is not frosted. When building UI:

- Surfaces laid *over* content (menus, typeahead lists, popovers, modals, inputs) stay opaque: don't give them the frosted classes.
- Secondary text never goes below `text-base-content/70`.
- A band flush with a card's edge has no radius of its own; the card (`overflow-hidden`) clips it. Exception: a card whose tooltips must overlap its edges (the game page's player roster) drops `overflow-hidden`, and its flush bands take `rounded-t-box` / `rounded-b-box` instead.
- Decorative icon discs (free seat, empty state, stat) use the `stat-icon` utility, not a faded grey icon.
- To bring a surface forward, set `z-index` only, never `position` (a `sticky` card would lose its stickiness).

Both apps use the same stack (Tailwind v4 + DaisyUI v5) and share, besides the tokens:

- `assets/brand/fonts.css`: the self-hosted brand fonts;
- `assets/brand/components.css`: the club header styles, the `btn-orange` call-to-action and the `nav:` breakpoint (1100px, where the header switches to its hamburger menu);
- `core/web/templates/club/_header.j2`: the `club_header` macro, the header markup. Each app fills its slots (desktop menu, hamburger menu, actions) and picks its placement (sticky bar for QuestMaster, overlay on the hero for the site). Apps load the shared templates with `register_shared_templates(app)` (`core/web/templates.py`).

### Vue front (`front/`)

QuestMaster is moving page by page from Jinja to a [Vue 3](https://vuejs.org/) + TypeScript front that only talks to the REST API (`/api/v1/`). The badge leaderboard (`/badges/classement/`) is the first page served by it.

```text
front/
  shared/          # shared by every front app
    api/client.ts  #   typed fetch wrapper: access token in memory, renewed by POST /auth/refresh/
    api/schema.d.ts#   GENERATED from docs/api/openapi.yml (npm run front:types), committed
    components/    #   ClubHeader.vue (twin of core/web/templates/club/_header.j2)
    composables/   #   useSession (current user, login/logout URLs)
    a11y.ts        #   per-route <title>, focus on the new page's h1, live announcement
  qm/              # QuestMaster: index.html, App.vue (the base.j2 shell), routes.ts, pages/
```

```sh
npm run build:front     # types vs the spec (--check), vue-tsc, then Vite → qm/static/front/ (gitignored)
npm run dev:front       # watch mode
npm run test:front      # Vitest (unit + component tests, *.test.ts next to the code)
npm run front:types     # regenerate front/shared/api/schema.d.ts after editing docs/api/openapi.yml
```

`npm run build` builds the front too. Flask serves the front's `index.html` for the paths in `FRONT_PATHS` (`qm/views/front.py`), which must match `front/qm/routes.ts` (a test checks it); everything else, `/api/v1/` included, is unchanged. Migrating a page:

1. Every call the page makes exists in the API, with tests and `docs/api/openapi.yml` paths (precise response schemas, `required` fields: the TypeScript types come from them).
   A page anonymous visitors can read in Jinja stays public: the endpoints it calls are `api_login_optional` (documented `security: [{}, {bearerAuth: []}]`), and expose users through `User.to_public_dict()` only.
2. Add the route to `front/qm/routes.ts` (with `meta.title`) and the path to `FRONT_PATHS`; delete the Jinja route, its template and its scripts.
3. Reuse the Jinja markup and classes: the front imports `assets/css/main.css`, so tokens, themes and frosted surfaces carry over unchanged. Links to pages not migrated yet stay plain `<a href>`; links between migrated pages are `RouterLink`s (`NavEntries.vue` picks automatically).
4. Add Vitest tests and a Playwright scenario with an axe check in both themes (`e2e/`).

Login and logout go through the Jinja routes (`/login/`, `/logout/`) while both UIs coexist: the Jinja login also opens the front's API session (refresh cookie), and the Jinja logout closes both. The front never reads the QuestMaster session cookie.

## Architecture

The codebase follows a layered architecture. When adding or modifying code, respect these boundaries:

| Layer | Location | Responsibility | Rules |
|---|---|---|---|
| **Models** | `core/models/` | SQLAlchemy models, relationships, constraints | No business logic, no Flask imports |
| **Repositories** | `core/repositories/` | Data access (queries, CRUD) | No validation, no business rules, no Flask context |
| **Services** | `core/services/` | Business logic, validation, transactions | No direct Flask request/session access |
| **Views** | `qm/views/`, `qm/api/`, `vitrine/views.py` | HTTP handling (parse input, call services, return response) | No business logic |

`core/` is shared by both apps (QuestMaster in `qm/`, the public site in `vitrine/`) and never imports from them; the two apps never import from each other.

New logic should go in the **service layer**. Views should stay thin.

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

`e2e/` drives a real browser against the complete stack (Flask, PostgreSQL, Redis, built front) started with `docker-compose.e2e.yml`, an isolated project (`questmaster-e2e`: own containers and a fresh database, app on port 8100). It needs no Discord account: `flask e2e-seed` (only registered with `QM_E2E=1`, see `qm/e2e.py`) creates fixture users with primed role/profile caches and opens their API sessions. See [e2e/README.md](e2e/README.md).

```sh
docker compose -f docker-compose.yml -f docker-compose.e2e.yml up -d --build --wait app
npx playwright install chromium   # once
npm run test:e2e
docker compose -f docker-compose.yml -f docker-compose.e2e.yml down -v
```

As pages move to the front, their scenarios move from `tests/views/test_e2e.py` to `e2e/`.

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
- **Frontend build** — `npm ci && npm run build` runs in a dedicated Docker stage; built assets (Jinja bundles and the Vue front) are copied into the app image.
- **Front tests** — Vitest (`npm run test:front`); the Docker build also checks the generated API types against `docs/api/openapi.yml` and type-checks the front (`vue-tsc`).
- **Tests and coverage** — pytest runs with coverage reported to [SonarCloud](https://sonarcloud.io/dashboard?id=Club-JDR_questmaster) for code quality analysis.
- **E2E tests** — after the tests job, Playwright runs against the image it built (`docker-compose.e2e.yml`, no secrets needed). Releases and image pushes wait for it.

On merge to `main`, [release-please](https://github.com/googleapis/release-please) creates or updates a release PR. Merging that PR creates a GitHub release and a version tag automatically, the CI also pushes the Docker image to GHCR.

Dependencies are kept up to date by [Renovate](https://docs.renovatebot.com/), which opens PRs for new versions of Python packages, Docker base images, and GitHub Actions.

## Reporting issues

- [Bug report](https://github.com/Club-JDR/questmaster/issues/new?template=bug_report.md)
- [Feature request](https://github.com/Club-JDR/questmaster/issues/new?template=feature_request.md)

# Fronts

Two browser apps share `front/`, the stylesheets of `assets/` and one npm project
(`package.json` at the root):

| App | Code | Built by | Served by | Reads |
| --- | --- | --- | --- | --- |
| QuestMaster | `front/qm/` | Vite (`vite.config.js`) → `front/qm/dist/` | the `front` container (nginx), static | the whole API, with the member's token |
| Public site (club-jdr.fr) | `front/vitrine/` | Nuxt (`nuxt.config.ts`) | the `site` container (Node), server-rendered | `/api/v1/public/` only, anonymous |

Both use Vue 3 + TypeScript, Tailwind v4 and DaisyUI v5, the club's design tokens
(`assets/brand/tokens.json`) and the club header (`front/shared/components/ClubHeader.vue`).
The styling rules (tokens, themes, frosted surfaces, contrast) are in
[Contributing](../contributing.md#frontend).

```mermaid
flowchart LR
    spec["docs/api/openapi.yml"] -- "npm run front:types" --> schema["front/shared/api/schema.d.ts"]
    schema --> shared["front/shared/<br/>API client, composables, components"]
    shared --> qmapp["front/qm/<br/>QuestMaster pages"]
    schema --> vitrine["front/vitrine/<br/>public site"]
    shared -. "ClubHeader.vue" .-> vitrine
```

## Shared code (`front/shared/`)

| Path | What |
| --- | --- |
| `api/schema.d.ts` | **Generated** from `docs/api/openapi.yml` (`npm run front:types`) and committed. The builds run it with `--check`: an API change that breaks a page fails the build |
| `api/client.ts` | Typed `fetch` wrapper over `/api/v1/`: `apiGet`, `apiSend(method, path, params, body)`. Owns the access token (memory only), renews it through `POST /auth/refresh/` (one request shared by concurrent callers), and clears the read cache on every write |
| `resourceCache.ts` | The read cache (memory only): what a page loaded in the last 5 minutes shows at once, then reloads (not under 10 s) |
| `composables/` | `useResource` (load through the cache) with `LoadStatus.vue`; `useAction` (a write: `busy`, one send at a time, errors to `onError`); `useOptimistic` (a patch shown while a write is in flight); `useAutoRefresh` (periodic reload, paused in a hidden tab) and `useLiveUpdates` on top of it (server-sent events); `useSession` (current user, login URL, logout); `useHints` (guided tours answered per account) |
| `components/` | `ClubHeader.vue`, `LoadStatus.vue` + `PageSkeleton.vue`, `ModalDialog.vue` (native `<dialog>`), `UserTypeahead.vue`, `GuidedTour.vue` / `PageTour.vue` |
| `a11y.ts` | Per-route `<title>`, focus moved to the new page's `h1`, live announcement |
| `config.ts` | The deployment's runtime values, read from `/config.json` (version, public site URL) |
| `errors.ts`, `format.ts` | Logging what is not an API answer (a bug, the network); dates shown and typed in Europe/Paris |

## QuestMaster (`front/qm/`)

| Path | What |
| --- | --- |
| `index.html`, `main.ts`, `App.vue` | Entry point and page shell (header, flash messages, view-as banner, admin shell) |
| `routes.ts`, `router.ts` | Every page is a route with `meta.title`; members-only ones set `meta.requiresAuth`, admin ones `meta.admin`. A catch-all route renders the 404 |
| `pages/` | One component per route (`GamePage.vue`, `GamesPage.vue`, `DashboardPage.vue`…); `pages/admin/` for the admin panel |
| `components/` | By area: `game/`, `games/`, `dashboard/`, `forms/` (the game form's field blocks, `MarkdownEditor.vue`), `admin/`, `stats/`, `help/` |
| `admin/` | Admin helpers: `sections.json` (menu, sidebar, dashboard), `lists.ts` (`useListQuery`, `paginate`, `useDeletion`), `forms.ts` (`useAdminForm`, `adminError`) |
| `gameDetails.ts`, `gamePage.ts`, `gameEditor.ts`, `gameForm.ts`, `gameDraft.ts`, `sessionForm.ts` | The game page and form logic: French wording of API errors (`actionError`), prefetch on hover, in-place edition, unsaved drafts |
| `navigation.ts` + `navigation.menus.json` | The menus (change both together) |
| `authError.ts`, `sessionEnd.ts`, `unsaved.ts`, `errorHandler.ts`, `flash.ts`, `scroll.ts` | Refused logins, a session ending while a page is open, leave-without-saving guard, uncaught errors, messages for the next page, scroll positions |
| `tours.ts` | Guided tour steps, pointing at `data-tour` elements (`e2e/tours.spec.ts` fails when one moves) |
| `calendrier/widget/` | A second Vite entry: the embeddable, always-anonymous calendar (`/calendrier/widget/`) |

Rules a page follows:

- Data loads through `useResource` + `LoadStatus`; writes go through `apiSend` run by
  `useAction`. An API error is worded in French from its `code`; the API's English message is
  never shown.
- Member-written Markdown arrives rendered and sanitised (a `*_html` field) and is shown with
  `v-html`; it is never parsed in the browser.
- A public page calls only endpoints that accept an anonymous caller.
- A page path never changes without a redirect (game URLs live in Discord embeds), and never
  starts with `/api/`, `/discord/`, `/assets/`, `/brand/` or `/static/`.
- No front i18n yet: French strings live in the components.

Adding a page, logging in and out: see [Contributing](../contributing.md#vue-front-front).

### Build and bundle budget

`npm run build` checks the design tokens, then `npm run build:front` checks `schema.d.ts`
against the spec, type-checks with `vue-tsc` and builds with Vite. Pages are lazy-loaded; the
`bundleBudget` plugin (`front/bundleBudget.js`, set in `vite.config.js`) fails the build when what
an entry loads before anything else grows past its budget, gzipped: 80 KiB for `app` and for
`widget`. The margin is wide on purpose: it is an alarm, not a target. Over budget usually means
a dependency slipped out of the lazy-loaded pages into the entry chunk.

The `front` image (`docker/front/`) serves the build with a history fallback and passes the
API's paths on (see [Overview](overview.md#containers)).

### Tests

- `npm run test:front`: Vitest, `*.test.ts` next to the code (both apps).
- `npm run lint:front`: ESLint, no warning allowed.
- `npm run test:e2e`: Playwright against the built stack with a fake Discord, with an axe check
  in both themes (`e2e/README.md` in the repository).

## Accessibility

Every page meets WCAG 2.2 AA, in both themes, before UI work is called done: focus visible and
moved on navigation (`a11y.ts`), dialogs through `ModalDialog.vue`, secondary text never below
`text-base-content/70`, no hard-coded brand colour. The token build fails when a colour pair
drops below its contrast minimum, and the e2e scenarios run axe on every page they visit.

## Public site (`front/vitrine/`)

{%
include-markdown "../../front/vitrine/README.md"
heading-offset=1
start="# Club JDR public site (Nuxt)"
%}

# Club JDR public site (Nuxt)

The club-jdr.fr site, server-rendered by Nuxt 4 (SEO, social previews, JS-less crawlers), on
Node 26. It replaced the Flask `vitrine/` app (removed; see git history for the reference).

## Data

Only QuestMaster's **anonymous, read-only** API, `/api/v1/public/` (`qm/api/public_site.py`,
over `ContentService` and `ShowcaseService`; the admin CMS is `/api/v1/site/`):

| Path | Used by |
| --- | --- |
| `layout/` | menu, Discord, QuestMaster and donation links (every page) |
| `home/` | texts written in the admin (Site > Accueil), figures, running special events, open games with a seat left, next sessions (one per game), latest news |
| `home/preview/<token>/` | the home page with the unsaved texts of an admin's preview |
| `posts/`, `posts/<slug>/` | news list, article (+ related) |
| `pages/<slug>/`, `pages/<parent>/<slug>/` | editable pages (+ table of contents, sub-pages) |
| `preview/<token>/` | signed admin preview of any page or article |
| `redirect/?path=` | moved URLs, asked on a 404 (each answer counts a hit, in Redis, stored by the scheduler) |
| `rules/<document>/` | `/reglement/` and `/reglement/mj/`: the club's rules as QuestMaster's `/reglement/` shows them (the site's pages are their canonical address) |
| `sitemap/` | `/sitemap.xml` (the rules published first) |

Markdown arrives rendered and sanitized (`body_html`), media with absolute URLs
(`PublicImage`). The site never touches the database or Redis. The reverse proxy serves
`/media/`; without one (local stack, CI), `NUXT_MEDIA_ROOT` (the volume, mounted
read-only) lets the site serve it (`server/routes/media/`, WebP and PDF only).

- `usePublicApi<Site["…"]>(path)` fetches server-side from `NUXT_API_BASE` (the `back`
  container) and, in the browser, through the same-origin proxy `/_api/public/…`
  (`server/routes/_api/`: GET on `/public/` only, cookies dropped), so no CORS.
- A failed read goes through `answerMissing(error)`: a CMS redirection if one matches the path,
  the French 404 otherwise.
- Types are the OpenAPI schemas (`front/shared/api/schema.d.ts`): an API change that breaks a
  page fails `npm run site:typecheck`.

## Page cache

Pages are cached by Nitro (`swr: 60` in `routeRules`, an in-memory LRU of 32 MB): served from
the cache, refreshed in the background after a minute. Errors, previews, `/_api/`, `/media/`
and the probe are never cached. QuestMaster keeps a version of the site's pages
(`/api/v1/public/cache-version/`, `no-store`), changed by a content edit, a membership tier
change or the admin cache panel. `server/plugins/page-cache-version.ts` reads it before
answering a page, at most every 5 s (1 s timeout), and drops every cached page when it moved
(`server/utils/pageCacheVersion.ts`). An unreachable API keeps the pages as they are.

## Pages and head

- `app/pages/`: `index`, `reglement/` and `reglement/mj` (`RulesView`, two tabs), `actualites/` (12 a page, `?page=`: own canonical, `prev`/`next`),
  `actualites/[slug]`, `apercu/[token]` and `apercu/accueil/[token]` (noindex, `no-store`, banner) and the catch-all
  `[...path]` (pages, then redirections, then 404).
  `public/img/`: the site's own images; `/brand/` comes from `assets/public/brand/`.
- Head: `useSiteSeo`, `usePageHead`, `usePostHead` (canonical from `NUXT_PUBLIC_SITE_URL`,
  `og:*`, robots, Article JSON-LD); `app.vue` sets the title template and Organization JSON-LD.
- Stylesheet `assets/vitrine/css/main.css` (which `@source`s
  `front/vitrine/app`) and the shared `ClubHeader.vue` (`overlay`, `nav-position="end"`).
- Links inside `body_html` are routed by `useProseLinks` (media files, other sites, anchors and
  new-tab clicks left to the browser).
- An address pointing into a closed `<details>` of a page (old sub-pages folded into one,
  redirected to `#their-id`) opens it and scrolls to it: `utils/revealAnchor.ts`,
  `plugins/reveal-anchor.client.ts`. Without JavaScript, the block stays closed.
- Accessibility: route changes move focus to `main h1` and announce the page
  (`plugins/route-a11y.client.ts`); `SiteLink` marks a link current only when told so.
- Audience: GA4 only after the visitor accepts the cookie banner (CNIL). `CookieBanner.vue`
  (client-only, fixed at the bottom, "Refuser" styled as "Accepter", reopened by the footer's
  "Gérer les cookies"), `useConsent` (cookie `cj_cookies`, six months),
  `plugins/analytics.client.ts` + `utils/analytics.ts` (Consent Mode v2, everything denied by
  default, analytics alone granted, GA cookies 13 months, deleted on withdrawal). Off without
  `NUXT_PUBLIC_GA_ID` (`GA_MEASUREMENT_ID` in production's `.env`). The CSP has no `script-src`;
  adding one must allow `www.googletagmanager.com` and `connect-src` `*.google-analytics.com`.
- Server routes: `/sitemap.xml`, `/robots.txt`, `/healthz`. A page path without its trailing
  slash is redirected (301) to it (`server/middleware/trailing-slash.ts`).

## Commands

```sh
npm run dev:site                  # http://localhost:8080, API on 127.0.0.1:5000 (uv run flask run)
npm run build:site                # API types --check + nuxt typecheck + build
npm run start:site                # the built server, port 3000 (PORT)
npm run test:front                # includes test/ (dates, prose links)
SITE_URL=http://localhost:3000 npm run test:e2e:site            # e2e/site/, desktop + phone
SITE_SWEEP=1 SITE_URL=http://localhost:3000 npm run test:e2e:site  # axe on every sitemap page
```

`dev:site` and `start:site` read the repository's root `.env`: set `NUXT_API_BASE`,
`NUXT_MEDIA_ROOT` or `NUXT_PUBLIC_SITE_URL` there to change the defaults (`nuxt.config.ts`).

Docker: target `site` (`node:26-alpine`, port 3000), image `ghcr.io/club-jdr/club-jdr-site`,
compose service `site` (host port 8080).

## Pitfalls

- Nuxt auto-imports everything in `app/composables/` and `app/utils/`: keep tests in `test/`.
- In a composable, take what needs the Nuxt context (`useNuxtApp()`, `useRoute()`) **before**
  any `await`, and call `navigateTo` through `nuxtApp.runWithContext` after one.
- Node 26 (`engines`, Docker, CI).

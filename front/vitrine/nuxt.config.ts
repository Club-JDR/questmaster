import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";

const here = (path: string) => fileURLToPath(new URL(path, import.meta.url));

// Club JDR public site (club-jdr.fr), server-rendered, reading QuestMaster's
// anonymous `/api/v1/public/`.
//
// Data: pages fetch through `usePublicApi`, from the API directly when
// rendering on the server (`NUXT_API_BASE`, the `back` container) and through
// the same-origin `/_api/public/` proxy (server/routes/_api/) once hydrated:
// the browser never calls questmaster.club-jdr.fr, so still no CORS.
export default defineNuxtConfig({
  compatibilityDate: "2026-11-01",
  devtools: { enabled: false },
  telemetry: false,

  // Tailwind v4 + DaisyUI v5 on the club tokens, like QuestMaster.
  css: [here("../../assets/vitrine/css/main.css")],
  vite: {
    plugins: [tailwindcss()],
    // The fonts sit in the repository's node_modules, above this folder (dev server).
    server: { fs: { allow: [here("../..")] } },
  },
  alias: { "@shared": here("../shared") },

  // public/: the site's own images (illustration, seal, sharing image), /img/…
  nitro: {
    // Brand images shared with QuestMaster (logo, favicons): /brand/…
    publicAssets: [{ dir: here("../../assets/public/brand"), baseURL: "/brand", maxAge: 2592000 }],
  },

  runtimeConfig: {
    // Server-side only: where the API answers inside the stack (NUXT_API_BASE).
    apiBase: "http://localhost:8000/api/v1",
    // Media volume, served at /media/ when no reverse proxy does (NUXT_MEDIA_ROOT).
    mediaRoot: "",
    public: {
      // Canonical and sharing URLs (NUXT_PUBLIC_SITE_URL).
      siteUrl: "https://club-jdr.fr",
      // GA4 measurement id (NUXT_PUBLIC_GA_ID, `G-…`): empty, no banner and no tag.
      // Loaded only after the visitor accepts (plugins/analytics.client.ts).
      gaId: "",
    },
  },

  // Defaults of `npm run dev:site`, overridden by NUXT_* in the root .env: the local
  // API (`uv run flask run`), media folder (MEDIA_ROOT) and origin.
  $development: {
    runtimeConfig: {
      apiBase: "http://127.0.0.1:5000/api/v1",
      mediaRoot: here("../../media"),
      public: { siteUrl: "http://localhost:8080" },
    },
  },

  app: {
    head: {
      htmlAttrs: { lang: "fr", "data-theme": "nuit" },
      link: [
        { rel: "icon", href: "/brand/favicon.ico", sizes: "48x48" },
        { rel: "icon", type: "image/png", href: "/brand/favicon.png" },
        { rel: "apple-touch-icon", href: "/brand/apple-touch-icon.png" },
      ],
      meta: [
        { property: "og:site_name", content: "Club JDR" },
        { property: "og:locale", content: "fr_FR" },
        { name: "twitter:card", content: "summary_large_image" },
      ],
    },
  },

  routeRules: {
    // Every answer: no framing by another site, no MIME sniffing, no full URL in the
    // Referer. No script-src: Nuxt inlines its own bootstrap script in each page.
    "/**": {
      headers: {
        "content-security-policy": "frame-ancestors 'self'; base-uri 'self'; object-src 'none'",
        "x-content-type-options": "nosniff",
        "referrer-policy": "strict-origin-when-cross-origin",
      },
    },
    // Fingerprinted build files never change.
    "/_nuxt/**": { headers: { "cache-control": "public, max-age=31536000, immutable" } },
  },

  typescript: { strict: true },
});

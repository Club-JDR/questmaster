import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import tailwindcss from "@tailwindcss/vite";

import { bundleBudget } from "./front/bundleBudget.js";

const here = (path) => fileURLToPath(new URL(path, import.meta.url));
// For globs (forward slashes, also on Windows).
const front = here("./front").replaceAll("\\", "/");
// Where `npm run dev` sends the API calls (`uv run flask run`).
const api = process.env.QM_API_URL ?? "http://127.0.0.1:5000";
// The live updates (`uv run uvicorn asgi_events:app --port 5001`); not running, the pages poll.
const events = process.env.QM_EVENTS_URL ?? "http://127.0.0.1:5001";

// The dev server's `/config.json` (the front container's nginx serves it once built).
const devConfig = {
  name: "qm-dev-config",
  configureServer(server) {
    server.middlewares.use("/config.json", (_request, response) => {
      response.setHeader("Content-Type", "application/json");
      response.end(JSON.stringify({ version: "dev", siteUrl: process.env.SITE_BASE_URL ?? "http://localhost:8080" }));
    });
  },
};

// QuestMaster's Vue front (front/qm/), a static build served by the `front`
// container (docker/front/). The public site is front/vitrine/ (Nuxt).
export default defineConfig({
  root: here("./front/qm"),
  plugins: [
    // Absolute URLs (/brand/..., /static/img/...) are public files: keep them as is.
    vue({ template: { transformAssetUrls: { includeAbsolute: false } } }),
    tailwindcss(),
    devConfig,
    // First load, gzipped (2026-11-23: app 52 KiB, widget 70). An alarm for a library that slips
    // into the first load, not a target: the margin is for code every page needs.
    // 2026-12-19: app 65 KiB, with the error pages (ErrorState.vue): they must show offline.
    bundleBudget({ app: 80, widget: 80 }),
  ],
  resolve: {
    alias: { "@shared": here("./front/shared") },
  },
  // /brand/ (logo, favicons, resolved tokens) and /static/img/ (default avatar,
  // badges: these URLs are stored in the database).
  publicDir: here("./assets/public"),
  build: {
    outDir: here("./front/qm/dist"),
    emptyOutDir: true,
    rollupOptions: {
      input: {
        app: here("./front/qm/index.html"),
        widget: here("./front/qm/calendrier/widget/index.html"),
      },
    },
  },
  server: {
    // QuestMaster's local origin: QUESTMASTER_BASE_URL, the registered Discord callback.
    port: 8000,
    strictPort: true,
    // The first matching prefix wins.
    proxy: { "/api/v1/events/": events, "/api/": api, "/discord/": api },
    // assets/ and the specs sit above the root.
    fs: { allow: [here(".")] },
  },
  test: {
    dir: here("./front"),
    environment: "jsdom",
    restoreMocks: true,
    setupFiles: [here("./front/vitest.setup.ts")],
    // `npm run test:front -- --coverage`: the LCOV report SonarCloud reads (sonar-project.properties).
    coverage: {
      provider: "v8",
      // Paths from the repo root, where SonarCloud looks for them.
      reporter: [["lcovonly", { projectRoot: here(".") }], "text-summary"],
      reportsDirectory: here("./test-results/front-coverage"),
      // Globs start at Vite's root (front/qm/); the rest of front/ sits above it.
      allowExternal: true,
      include: ["**/*.{ts,vue,js}", `${front}/**/*.{ts,vue,js}`],
      exclude: [
        "**/node_modules/**",
        "**/*.test.{ts,js}",
        "**/*.d.ts",
        "**/testing.ts", // test helpers
        `${front}/vitest.setup.ts`,
        `${front}/qm/dist/**`,
        `${front}/vitrine/.nuxt/**`,
        `${front}/vitrine/.output/**`,
      ],
    },
  },
});

import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import tailwindcss from "@tailwindcss/vite";

import { bundleBudget } from "./front/bundleBudget.js";

const here = (path) => fileURLToPath(new URL(path, import.meta.url));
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
    // First load, gzipped (2026-11-23: app 52 KiB, widget 70). Raise only for code every page needs.
    bundleBudget({ app: 60, widget: 80 }),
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
  },
});

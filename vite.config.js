import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import tailwindcss from "@tailwindcss/vite";

const here = (path) => fileURLToPath(new URL(path, import.meta.url));
// Where `npm run dev` sends the API calls (the compose stack's front, or `flask run`).
const api = process.env.QM_API_URL ?? "http://localhost:8000";

// QuestMaster's Vue front (front/qm/), a static build served by the `front`
// container (docker/front/). The public site is front/vitrine/ (Nuxt).
export default defineConfig({
  root: here("./front/qm"),
  plugins: [
    // Absolute URLs (/brand/..., /static/img/...) are public files: keep them as is.
    vue({ template: { transformAssetUrls: { includeAbsolute: false } } }),
    tailwindcss(),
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
      input: [here("./front/qm/index.html"), here("./front/qm/calendrier/widget/index.html")],
    },
  },
  server: {
    port: 5173,
    strictPort: true,
    proxy: { "/api": api, "/config.json": api },
    // assets/ and the specs sit above the root.
    fs: { allow: [here(".")] },
  },
  test: {
    dir: here("./front"),
    environment: "jsdom",
    restoreMocks: true,
  },
});

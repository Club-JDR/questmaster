import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import tailwindcss from "@tailwindcss/vite";

const here = (path) => fileURLToPath(new URL(path, import.meta.url));

// QuestMaster's Vue front (front/qm/), served by Flask for the migrated paths
// (qm/views/front.py) and, at the cut-over, by a static container.
export default defineConfig({
  root: here("./front/qm"),
  base: "/static/front/",
  plugins: [
    // Absolute URLs (/static/dist/brand/...) are the main build's files: keep them as is.
    vue({ template: { transformAssetUrls: { includeAbsolute: false } } }),
    tailwindcss(),
  ],
  resolve: {
    alias: { "@shared": here("./front/shared") },
  },
  // Brand images (logo, favicons) come from the main build (/static/dist/brand/).
  publicDir: false,
  build: {
    outDir: here("./qm/static/front"),
    emptyOutDir: true,
  },
  test: {
    dir: here("./front"),
    environment: "jsdom",
    restoreMocks: true,
  },
});

import { defineConfig } from "vite";

// Build for the public Club JDR site (vitrine/). Kept separate from the
// QuestMaster build (vite.config.js): different entry points, output folder
// and no Tailwind — the public site uses its own hand-written stylesheet.
export default defineConfig({
  base: "/static/dist/",
  // Brand images shared with QuestMaster (logo, favicons): single source in
  // assets/public/, copied as-is into static/dist/ by both builds.
  publicDir: "assets/public",
  build: {
    outDir: "vitrine/static/dist",
    manifest: true,
    rollupOptions: {
      input: {
        site: "assets/vitrine/css/main.css",
      },
    },
    emptyOutDir: true,
  },
});

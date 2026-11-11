import { defineConfig } from "vite";
import tailwindcss from "@tailwindcss/vite";

// Build for the public Club JDR site (vitrine/). Kept separate from the
// QuestMaster build (vite.config.js): different entry points and output
// folder, same stack (Tailwind v4 + DaisyUI v5 on the Club JDR design tokens).
export default defineConfig({
  plugins: [tailwindcss()],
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

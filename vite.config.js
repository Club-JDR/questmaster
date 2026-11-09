import { defineConfig } from "vite";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [tailwindcss()],
  base: "/static/dist/",
  // Brand images shared with the public site (logo, favicons): single source in
  // assets/public/, copied as-is into static/dist/ by both builds.
  publicDir: "assets/public",
  build: {
    outDir: "qm/static/dist",
    manifest: true,
    rollupOptions: {
      input: {
        main: "assets/js/main.js",
        style: "assets/css/main.css",
        introManager: "assets/js/intro-manager.js",
        calendar: "assets/js/calendar.js",
        markdownEditor: "assets/js/markdown-editor.js",
        siteEditor: "assets/js/site-editor.js",
      },
    },
    emptyOutDir: true,
  },
});

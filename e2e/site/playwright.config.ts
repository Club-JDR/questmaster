/**
 * Browser suite of the public site (Nuxt, front/vitrine/), against a running
 * site and its API: `SITE_URL=http://localhost:3000 npm run test:e2e:site`.
 * No seed of its own: the scenarios find their pages and articles through the
 * public API, so any database holding site content will do. In the E2E Docker
 * stack (`site`, http://localhost:8102), the content `flask e2e-seed` publishes:
 * run QuestMaster's suite first (as CI does).
 */
import { defineConfig, devices } from "@playwright/test";

export const SITE_URL = process.env.SITE_URL ?? "http://localhost:3000";

export default defineConfig({
  testDir: ".",
  outputDir: "../../test-results/e2e-site",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: "list",
  use: { baseURL: SITE_URL, locale: "fr-FR", trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "phone", use: { ...devices["Pixel 7"] } },
  ],
});

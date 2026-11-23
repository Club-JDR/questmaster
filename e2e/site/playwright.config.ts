/**
 * Browser suite of the public site (Nuxt, front/vitrine/), against a running
 * site and its API: `SITE_URL=http://localhost:3000 npm run test:e2e:site`.
 * No seed: the scenarios find their pages and articles through the public API,
 * so any database holding site content will do. Not in the E2E Docker stack yet.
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

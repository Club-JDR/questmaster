/**
 * Browser end-to-end suite, against the running stack (docker-compose.e2e.yml):
 * the front container, real Flask, PostgreSQL and Redis. See e2e/README.md.
 */
import { defineConfig, devices } from "@playwright/test";

export const BASE_URL = process.env.E2E_BASE_URL ?? "http://localhost:8100";

export default defineConfig({
  testDir: ".",
  // The public site has its own suite (npm run test:e2e:site).
  testIgnore: "site/**",
  outputDir: "../test-results/e2e",
  globalSetup: "./global-setup.ts",
  fullyParallel: true,
  // Locally, more workers than this starve the stack: tests chaining accessibility checks
  // pass the 30 s timeout. CI keeps Playwright's default (half its cores).
  workers: process.env.CI ? undefined : 4,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI
    ? [["list"], ["html", { outputFolder: "../test-results/e2e-report", open: "never" }]]
    : "list",
  use: {
    baseURL: BASE_URL,
    locale: "fr-FR",
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium",
      testIgnore: ["site/**", "discord.spec.ts"],
      use: { ...devices["Desktop Chrome"] },
    },
    {
      // After the others: draining the outbox also runs the tasks they leave in it.
      name: "discord",
      testMatch: "discord.spec.ts",
      dependencies: ["chromium"],
      fullyParallel: false, // one outbox, one Discord
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});

import { closeSync, mkdirSync, openSync, readFileSync } from "node:fs";

import AxeBuilder from "@axe-core/playwright";
import { test as base, expect, type Page } from "@playwright/test";

export const STATE_DIR = `${import.meta.dirname}/../test-results/e2e-state`;
export const SEED_FILE = `${STATE_DIR}/seed.json`;
// Refresh tokens are single-use: global-setup asks for this many sessions, one per test.
export const SESSIONS = 40;

export interface Seed {
  cookie: { name: string; path: string; secure: boolean };
  tokens: string[];
  /** The GM's sessions (`asGm` tests): `GM_SESSIONS` in qm/e2e.py. */
  gmTokens: string[];
  player: { id: string; name: string };
  gm: { id: string; name: string };
  event: { id: number; name: string };
  system: { id: number; name: string };
  game: { slug: string; name: string };
  /** Open, a month ahead, outside the event; the player is registered. */
  openGame: { slug: string; name: string };
  /** The GM's open campaign, no player nor session, reset on each seed (game page). */
  gmGame: { slug: string; name: string };
}

/** What `flask e2e-seed` created (written by global-setup.ts). */
export function seed(): Seed {
  return JSON.parse(readFileSync(SEED_FILE, "utf-8")) as Seed;
}

/** Take a session no other test has used (exclusive-create claim files: safe across workers). */
function claimToken(tokens: string[], kind: "player" | "gm"): string {
  mkdirSync(`${STATE_DIR}/claims/${kind}`, { recursive: true });
  for (const [index, token] of tokens.entries()) {
    try {
      closeSync(openSync(`${STATE_DIR}/claims/${kind}/${index}`, "wx"));
      return token;
    } catch {
      // Taken by another test: try the next one.
    }
  }
  throw new Error(
    `All ${tokens.length} E2E ${kind} sessions are used: raise SESSIONS (fixtures.ts) or GM_SESSIONS (qm/e2e.py)`,
  );
}

/**
 * `loggedIn` tests start with the player's refresh cookie, as after a Discord
 * login; `asGm` ones with the GM's.
 */
export const test = base.extend<{ loggedIn: boolean; asGm: boolean }>({
  loggedIn: [false, { option: true }],
  asGm: [false, { option: true }],
  context: async ({ context, loggedIn, asGm, baseURL }, use) => {
    if (loggedIn || asGm) {
      const data = seed();
      await context.addCookies([
        {
          name: data.cookie.name,
          value: asGm ? claimToken(data.gmTokens, "gm") : claimToken(data.tokens, "player"),
          domain: new URL(baseURL ?? "http://localhost:8100").hostname,
          path: data.cookie.path,
          httpOnly: true,
          secure: data.cookie.secure,
          sameSite: "Strict",
        },
      ]);
    }
    await use(context);
  },
});

export { expect };

/** No WCAG 2.2 A/AA violation on the page as it is now (axe-core rules). */
export async function expectAccessible(page: Page): Promise<void> {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(
    results.violations.map((v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target).join(", ")})`),
  ).toEqual([]);
}

/** Switch the theme the way a returning visitor would have it (localStorage). */
export async function useTheme(page: Page, theme: "light" | "dark"): Promise<void> {
  await page.addInitScript((value) => localStorage.setItem("theme", value), theme);
}

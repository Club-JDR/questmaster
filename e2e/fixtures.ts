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
  /** The admin's sessions (`asAdmin` tests): `ADMIN_SESSIONS` in qm/e2e.py. */
  adminTokens: string[];
  player: { id: string; name: string };
  gm: { id: string; name: string };
  admin: { id: string; name: string };
  event: { id: number; name: string };
  system: { id: number; name: string };
  game: { slug: string; name: string };
  /** Open, a month ahead, outside the event; the player is registered. */
  openGame: { slug: string; name: string };
  /** The GM's open campaign, no player nor session, reset on each seed (game page). */
  gmGame: { slug: string; name: string };
  /** A failed Discord outbox task on `game`, new on each seed (admin tasks page). */
  outboxTask: { id: number };
  /** A tracked Discord category, its type and size reset on each seed (admin categories page). */
  category: { id: string; type: string; size: number };
  /** A Discord user with no account, granted a capability by the permissions scenario (grants deleted on each seed). */
  grantee: { id: string };
  /** A member with no session, renamed and marked inactive by the users scenario (reset on each seed). */
  member: { id: string; name: string; username: string };
}

/** What `flask e2e-seed` created (written by global-setup.ts). */
export function seed(): Seed {
  return JSON.parse(readFileSync(SEED_FILE, "utf-8")) as Seed;
}

type Profile = "player" | "gm" | "admin";

/** Take a session no other test has used (exclusive-create claim files: safe across workers). */
function claimToken(tokens: string[], kind: Profile): string {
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
    `All ${tokens.length} E2E ${kind} sessions are used: raise SESSIONS (fixtures.ts), GM_SESSIONS or ADMIN_SESSIONS (qm/e2e.py)`,
  );
}

/** A session of the profile a test asked for. */
function sessionToken(data: Seed, profile: Profile): string {
  const tokens = { player: data.tokens, gm: data.gmTokens, admin: data.adminTokens }[profile];
  return claimToken(tokens, profile);
}

/**
 * `loggedIn` tests start with the player's refresh cookie, as after a Discord
 * login; `asGm` ones with the GM's, `asAdmin` ones with the admin's.
 */
export const test = base.extend<{ loggedIn: boolean; asGm: boolean; asAdmin: boolean }>({
  loggedIn: [false, { option: true }],
  asGm: [false, { option: true }],
  asAdmin: [false, { option: true }],
  context: async ({ context, loggedIn, asGm, asAdmin, baseURL }, use) => {
    if (loggedIn || asGm || asAdmin) {
      const data = seed();
      const profile: Profile = asAdmin ? "admin" : asGm ? "gm" : "player";
      await context.addCookies([
        {
          name: data.cookie.name,
          value: sessionToken(data, profile),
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
  // A dialog is "visible" as soon as it starts fading in: let the running,
  // finite transitions end first, or axe measures half-transparent text
  // (contrast). Paused or infinite ones (spinners) never finish: skipped, and
  // the wait is capped.
  await page.evaluate(() => {
    const running = document
      .getAnimations()
      .filter(
        (animation) =>
          animation.playState === "running" && animation.effect?.getTiming().iterations !== Infinity,
      )
      .map((animation) => animation.finished.catch(() => undefined));
    const cap = new Promise((resolve) => setTimeout(resolve, 2000));
    return Promise.race([Promise.all(running), cap]);
  });
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    // The charte's samples of colour pairs to avoid fail contrast on purpose (decorative, aria-hidden).
    .exclude("[data-contrast-sample]")
    .analyze();
  expect(
    results.violations.map((v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target).join(", ")})`),
  ).toEqual([]);
}

/** Switch the theme the way a returning visitor would have it (localStorage). */
export async function useTheme(page: Page, theme: "light" | "dark"): Promise<void> {
  await page.addInitScript((value) => localStorage.setItem("theme", value), theme);
}

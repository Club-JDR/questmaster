import { closeSync, mkdirSync, openSync, readFileSync } from "node:fs";

import AxeBuilder from "@axe-core/playwright";
import { test as base, expect, type Browser, type BrowserContext, type Page } from "@playwright/test";

export const STATE_DIR = `${import.meta.dirname}/../test-results/e2e-state`;
export const SEED_FILE = `${STATE_DIR}/seed.json`;
// Refresh tokens are single-use: global-setup asks for this many sessions, one per test.
export const SESSIONS = 64;

export interface Seed {
  cookie: { name: string; path: string; secure: boolean };
  tokens: string[];
  /** The GM's sessions (`asGm` tests): `GM_SESSIONS` in qm/e2e.py. */
  gmTokens: string[];
  /** The admin's sessions (`asAdmin` tests): `ADMIN_SESSIONS` in qm/e2e.py. */
  adminTokens: string[];
  /** The volunteer's sessions (`asVolunteer` tests): `VOLUNTEER_SESSIONS` in qm/e2e.py. */
  volunteerTokens: string[];
  player: { id: string; name: string };
  gm: { id: string; name: string };
  admin: { id: string; name: string };
  event: { id: number; name: string };
  system: { id: number; name: string };
  game: { slug: string; name: string };
  /** Open, a month ahead, outside the event, on the `E2E VTT`; the player is registered. */
  openGame: { slug: string; name: string };
  /** The GM's open campaign, no player nor session, reset on each seed (game page). */
  gmGame: { slug: string; name: string };
  /** A failed Discord outbox task on `game`, new on each seed (admin tasks page). */
  outboxTask: { id: number };
  /** A tracked Discord category, its type and size reset on each seed (admin categories page). */
  category: { id: string; type: string; size: number };
  /** A Discord user with no account, granted a capability by the permissions scenario (grants deleted on each seed). */
  grantee: { id: string };
  /** Members the fake Discord knows and the app does not: one is a player, the other is not. */
  newcomer: { id: string; name: string };
  stranger: { id: string; name: string; username: string };
  /** The GM's drafts the Discord scenarios publish, made again on each seed. */
  discordGames: Record<"journey" | "failure" | "direct", { slug: string; name: string }>;
  /** The Discord categories their channels go to. */
  discordCategories: { oneshot: string; campaign: string };
  discordChannels: { helpline: string; posts: string; admin: string; decisions: string; news: string };
  /** A member with no session, renamed and marked inactive by the users scenario (reset on each seed). */
  member: { id: string; name: string; username: string };
  /** A GM blocked from posting, granted "moderation.manage" and "site.edit" only (reset on each seed). */
  volunteer: { id: string; name: string };
  /** The games the roster and lifecycle scenarios change (game-life.spec.ts), reset on each seed. */
  lifeGames: Record<
    | "sameEvening"
    | "lastSeat"
    | "toBranch"
    | "toArchive"
    | "hiddenDraft"
    | "adminRoster"
    | "adminEdit"
    | "watched"
    | "toSchedule"
    | "flaky"
    | "live"
    | "thanked"
    | "agenda",
    { slug: string; name: string }
  >;
}

/** What `flask e2e-seed` created (written by global-setup.ts). */
export function seed(): Seed {
  return JSON.parse(readFileSync(SEED_FILE, "utf-8")) as Seed;
}

type Profile = "player" | "gm" | "admin" | "volunteer";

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
    `All ${tokens.length} E2E ${kind} sessions are used: raise SESSIONS (fixtures.ts), GM_SESSIONS, ADMIN_SESSIONS or VOLUNTEER_SESSIONS (qm/e2e.py)`,
  );
}

/** A session of the profile a test asked for. */
function sessionToken(data: Seed, profile: Profile): string {
  const tokens = {
    player: data.tokens,
    gm: data.gmTokens,
    admin: data.adminTokens,
    volunteer: data.volunteerTokens,
  }[profile];
  return claimToken(tokens, profile);
}

/** Give a browser the refresh cookie a Discord login would have set. */
export async function logIn(
  context: BrowserContext,
  profile: Profile,
  baseURL = "http://localhost:8100",
): Promise<void> {
  const data = seed();
  await context.addCookies([
    {
      name: data.cookie.name,
      value: sessionToken(data, profile),
      domain: new URL(baseURL).hostname,
      path: data.cookie.path,
      httpOnly: true,
      secure: data.cookie.secure,
      sameSite: "Strict",
    },
  ]);
}

/**
 * `loggedIn` tests start with the player's refresh cookie, as after a Discord
 * login; `asGm` ones with the GM's, `asAdmin` ones with the admin's,
 * `asVolunteer` ones with the volunteer's.
 */
export const test = base.extend<{
  loggedIn: boolean;
  asGm: boolean;
  asAdmin: boolean;
  asVolunteer: boolean;
}>({
  loggedIn: [false, { option: true }],
  asGm: [false, { option: true }],
  asAdmin: [false, { option: true }],
  asVolunteer: [false, { option: true }],
  context: async ({ context, loggedIn, asGm, asAdmin, asVolunteer, baseURL }, use) => {
    // The first that applies, in this order.
    const profiles: [boolean, Profile][] = [
      [asVolunteer, "volunteer"],
      [asAdmin, "admin"],
      [asGm, "gm"],
      [loggedIn, "player"],
    ];
    const profile = profiles.find(([wanted]) => wanted)?.[1] ?? null;
    if (profile) await logIn(context, profile, baseURL);
    await use(context);
  },
});

export { expect, type Browser, type Page };

/** Act as someone else, in a browser of their own (closed afterwards). */
export async function inBrowserOf(
  browser: Browser,
  profile: Profile,
  run: (page: Page) => Promise<void>,
): Promise<void> {
  const { baseURL, locale } = test.info().project.use;
  const context = await browser.newContext({ baseURL, locale });
  await logIn(context, profile, baseURL);
  try {
    await run(await context.newPage());
  } finally {
    await context.close();
  }
}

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

/** Pick a system in the game form's searchable select: type its name, then click it in the list. */
export async function pickSystem(page: Page, name: string): Promise<void> {
  await page.getByLabel("Système", { exact: true }).fill(name);
  await page.getByRole("option", { name, exact: true }).click();
}

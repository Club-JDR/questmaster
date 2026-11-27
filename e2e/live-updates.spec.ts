/**
 * Live game updates (server-sent events, the `events` container): a sign-up made
 * in one browser shows in another, on the game page and on the list, without
 * reloading nor polling; without the stream, the pages poll as before and say
 * nothing about it. On its own game (`lifeGames.live`, reset by each seed).
 */
import { expect, expectAccessible, seed, test, type Page } from "./fixtures";

const LIVE = '[data-tip="Actualisation automatique : en direct"]';

async function loaded(page: Page): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: "Chargement" })).toHaveCount(0);
}

/** The game reads (`/page/` on the game page, the list's search) a page sends from now on. */
function reads(page: Page): string[] {
  const seen: string[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (request.method() === "GET" && url.pathname.startsWith("/api/v1/games/")) seen.push(url.pathname);
  });
  return seen;
}

test.describe("a visitor watching a game", () => {
  test.use({ loggedIn: true });

  test("sees a member sign up within a second, on the game and on the list", async ({ page, browser }) => {
    test.slow(); // the sign-up button waits 10 seconds
    const { lifeGames, player } = seed();
    const { slug, name } = lifeGames.live;
    const { baseURL, locale } = test.info().project.use;
    // Anonymous: the stream needs no session. Two browsers: each page its own visible tab.
    const watchers = [await browser.newContext({ baseURL, locale }), await browser.newContext({ baseURL, locale })];
    try {
      const gamePage = await watchers[0].newPage();
      await gamePage.goto(`/annonces/${slug}/`);
      await loaded(gamePage);
      const listPage = await watchers[1].newPage();
      await listPage.goto(`/annonces/?name=${encodeURIComponent(name)}`);
      await loaded(listPage);
      const card = listPage.locator(`a[href="/annonces/${slug}/"]`);
      await expect(card).toContainText("0/4");
      await expect(gamePage.locator(LIVE)).toHaveCount(1);
      await expect(listPage.locator(LIVE)).toHaveCount(1);
      const gameReads = reads(gamePage);

      await page.goto(`/annonces/${slug}/`);
      await loaded(page);
      const button = page.locator("#signup-btn");
      await expect(button).toBeEnabled({ timeout: 15_000 });
      // The 10-second wait: no poll meanwhile (the game page follows its own game only; the
      // list reloads on any game's change, which the scenarios running in parallel make).
      expect(gameReads).toEqual([]);
      await button.click();
      await expect(page.getByRole("status").filter({ hasText: "Vous êtes inscrit·e." })).toBeVisible();

      const roster = gamePage.getByRole("region", { name: "Joueur·euses" });
      await expect(roster).toContainText(player.name, { timeout: 1_000 });
      await expect(card).toContainText("1/4", { timeout: 1_000 });
      await expect(gamePage.locator('p.sr-only[aria-live="polite"]')).toHaveText(
        `${player.name} s'est inscrit·e à la partie.`,
      );
      expect(gameReads.filter((path) => path.endsWith("/page/"))).toHaveLength(1);
      for (const theme of ["dark", "light"]) {
        await gamePage.evaluate((value) => (document.documentElement.dataset.theme = value), theme);
        await expectAccessible(gamePage);
      }
    } finally {
      await Promise.all(watchers.map((context) => context.close()));
    }
  });
});

test.describe("without the live updates", () => {
  test("the list polls, and nothing says so", async ({ page }) => {
    test.slow();
    const { name } = seed().lifeGames.live;
    // As when `events` or Redis is down.
    await page.route("**/api/v1/events/**", (route) =>
      route.fulfill({ status: 503, body: "Live updates unavailable." }),
    );
    await page.goto(`/annonces/?name=${encodeURIComponent(name)}`);
    await loaded(page);
    await expect(page.locator('[data-tip="Actualisation automatique : toutes les 10 secondes"]')).toHaveCount(1);
    const listReads = reads(page);

    await expect.poll(() => listReads.length, { timeout: 15_000 }).toBeGreaterThan(0);
    await expect(page.getByRole("alert")).toHaveCount(0);
    await expect(page.getByText("connexion perdue")).toHaveCount(0);
  });
});

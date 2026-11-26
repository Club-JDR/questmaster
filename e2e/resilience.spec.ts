/**
 * When the network or the session fails under an action: a sign-up lost on the
 * way is taken back and said, an access token refused in flight is renewed and
 * the action goes through once. Each on its own game (`lifeGames`).
 */
import { expect, seed, test, type Page } from "./fixtures";

async function openGame(page: Page, slug: string): Promise<void> {
  await page.goto(`/annonces/${slug}/`);
  await expect(page.getByRole("status").filter({ hasText: "Chargement" })).toHaveCount(0);
}

test.describe("a player who loses the network", () => {
  test.use({ loggedIn: true });

  test("is told the sign-up failed, and is not shown signed up", async ({ page, context }) => {
    test.slow(); // the sign-up button waits 10 seconds
    const { lifeGames, player } = seed();
    await openGame(page, lifeGames.sameEvening.slug);
    const signUp = page.locator("#signup-btn");
    await expect(signUp).toBeEnabled({ timeout: 15_000 });

    await context.setOffline(true);
    await signUp.click();
    await expect(page.getByRole("alert")).toContainText("Une erreur est survenue pendant l'inscription.");
    const roster = page.getByRole("region", { name: "Joueur·euses" });
    await expect(roster).not.toContainText(player.name);
    await expect(signUp).toHaveText(/S'inscrire/);

    // Back online, the page answers again.
    await context.setOffline(false);
    await page.reload();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(lifeGames.sameEvening.name);
  });
});

test.describe("a GM whose access token expired", () => {
  test.use({ asGm: true });

  test("adds a session all the same: the token is renewed, the request sent again", async ({ page }) => {
    const { slug } = seed().lifeGames.flaky;
    await openGame(page, slug);
    let refused = 0;
    let sent = 0;
    let renewed = 0;
    await page.route(`**/api/v1/games/${slug}/sessions/`, async (route) => {
      if (route.request().method() !== "POST") return route.continue();
      sent += 1;
      if (refused === 0) {
        refused += 1;
        return route.fulfill({ status: 403, json: { code: "TOKEN_EXPIRED", error: "Token expired" } });
      }
      return route.continue();
    });
    page.on("request", (request) => {
      if (request.url().endsWith("/api/v1/auth/refresh/")) renewed += 1;
    });

    await page.getByRole("button", { name: "Ajouter une session" }).click();
    const form = page.getByRole("form", { name: "Ajouter une session" });
    await form.getByLabel("Date").fill("2099-07-01");
    await form.getByLabel("Début").fill("20:30");
    await form.getByLabel("Durée").fill("3h");
    await form.getByRole("button", { name: "Ajouter" }).click();

    await expect(page.getByRole("status").filter({ hasText: "Session ajoutée." })).toBeVisible();
    await expect(page.getByRole("button", { name: "Supprimer la session 1" })).toBeVisible();
    expect([refused, sent, renewed]).toEqual([1, 2, 1]);
    // Added once, not twice.
    await expect(page.getByRole("button", { name: "Supprimer la session 2" })).toHaveCount(0);
  });
});

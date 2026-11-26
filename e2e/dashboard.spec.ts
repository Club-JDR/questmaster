/**
 * The dashboard (`/`) on the Vue front: the open games for everyone, the
 * agenda and statistics for members (period in the query string, the network
 * dialog), checked against WCAG 2.2 AA in both themes.
 */
import { expect, expectAccessible, seed, test, useTheme, type Page } from "./fixtures";

/** Wait for the open games and, for a member, the panels. */
async function loaded(page: Page): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: "Chargement" })).toHaveCount(0);
}

test.describe("anonymous visitor", () => {
  test("sees the open games, not the member's panels", { tag: "@smoke" }, async ({ page }) => {
    const { openGame } = seed();
    await page.goto("/");
    await expect(page).toHaveTitle("QuestMaster - Tableau de bord");
    await loaded(page);

    await expect(page.getByRole("heading", { level: 2, name: "Annonces ouvertes" })).toBeVisible();
    await expect(page.locator(`a[href="/annonces/${openGame.slug}/"]`)).toBeVisible();
    await expect(page.getByRole("heading", { name: "Mon agenda" })).toHaveCount(0);

    await page.getByRole("link", { name: /Voir toutes les annonces/ }).click();
    await expect(page).toHaveURL("/annonces/");
    await expect(page.getByRole("heading", { level: 1, name: "Annonces" })).toBeFocused();
  });
});

test.describe("logged-in player", () => {
  test.use({ loggedIn: true });

  test("sees their agenda and statistics, and switches the period", async ({ page }) => {
    const { player } = seed();
    await page.goto("/");
    await loaded(page);

    await expect(page.getByText(`Bonjour ${player.name}`)).toBeVisible();
    await expect(page.getByRole("heading", { level: 2, name: "Mon agenda" })).toBeVisible();
    const stats = page.getByRole("region", { name: "Mes statistiques" });
    await expect(stats).toContainText("depuis le début");

    const year = stats.getByRole("link", { name: "Année" });
    await year.click();
    await expect(page).toHaveURL("/?period=year");
    await expect(stats).toContainText("sur les 12 derniers mois");
    await expect(year).toHaveAttribute("aria-current", "page");
    await expect(year).toBeFocused(); // a query-only change keeps the focus

    await page.reload();
    await expect(stats).toContainText("sur les 12 derniers mois");
  });
});

for (const theme of ["light", "dark"] as const) {
  test.describe(`accessibility (${theme})`, () => {
    test("the dashboard, anonymous", async ({ page }) => {
      await useTheme(page, theme);
      await page.goto("/");
      await loaded(page);
      await expectAccessible(page);
    });

    test.describe("as a player", () => {
      test.use({ loggedIn: true });

      test("the dashboard and its network dialog", async ({ page }) => {
        await useTheme(page, theme);
        await page.goto("/");
        await loaded(page);
        await expect(page.getByRole("heading", { level: 2, name: "Mon agenda" })).toBeVisible();
        await expectAccessible(page);

        // The player is in the GM's open game: one GM at least.
        const gms = page.getByRole("button", { name: /MJ différents/ });
        await gms.click();
        await expect(page.getByRole("dialog", { name: "MJ avec qui j'ai joué" })).toBeVisible();
        await expectAccessible(page);
        await page.keyboard.press("Escape");
        await expect(gms).toBeFocused();
      });
    });
  });
}

/**
 * The badge leaderboard, the first page served by the Vue front
 * (`/badges/classement/`): auth through the refresh cookie, both tabs, the
 * event query parameter, and WCAG 2.2 AA in both themes.
 */
import { expect, expectAccessible, seed, test, useTheme } from "./fixtures";

const PATH = "/badges/classement/";

test.describe("anonymous visitor", () => {
  test("sees the leaderboards: the page stays public", async ({ page }) => {
    const { player, event } = seed();
    await page.goto(PATH);

    await expect(page).toHaveTitle("QuestMaster - Classement des badges");
    await expect(page.locator("#loginButton")).toHaveAttribute(
      "href",
      "/api/v1/auth/discord/login/?next=%2Fbadges%2Fclassement%2F",
    );
    await expect(page.getByRole("table", { name: "Top 10 joueurs — OS" })).toContainText(
      player.name,
    );
    await expectAccessible(page);

    await page.goto(`${PATH}?event=${event.id}`);
    await expect(page.getByRole("table", { name: "Top 10 joueurs" })).toContainText(player.name);
    // Active events are on a band under the header, for everyone.
    const band = page.getByRole("region", { name: `Événement en cours : ${event.name}` });
    await expect(band.getByRole("link", { name: "Voir ses annonces" })).toHaveAttribute(
      "href",
      `/annonces/?event=${event.id}`,
    );
  });
});

test.describe("logged-in player", () => {
  test.use({ loggedIn: true });

  test("sees the global leaderboards", { tag: "@smoke" }, async ({ page }) => {
    const { player, gm } = seed();
    await page.goto(PATH);

    const oneshotPlayers = page.getByRole("table", { name: "Top 10 joueurs — OS" });
    await expect(oneshotPlayers.getByRole("row", { name: new RegExp(player.name) })).toContainText(
      "7",
    );
    const oneshotGms = page.getByRole("table", { name: "Top 10 MJs — OS" });
    await expect(oneshotGms.getByRole("row", { name: new RegExp(gm.name) })).toContainText("5");
    // The header knows who is logged in (from /users/me/), the page keeps its URL.
    await expect(page.getByRole("button", { name: "Menu utilisateur" })).toBeVisible();
    await expect(page).toHaveURL(PATH);
  });

  test("picks a special event", async ({ page }) => {
    const { player, gm, event } = seed();
    await page.goto(PATH);

    const scope = page.getByRole("navigation", { name: "Portée du classement" });
    await scope.getByRole("link", { name: "Événements" }).click();
    await expect(page).toHaveURL(`${PATH}?scope=events`);
    await expect(scope.getByRole("link", { name: "Événements" })).toHaveAttribute("aria-current", "page");
    await page.getByLabel("Évènement").selectOption(String(event.id));
    await page.getByRole("button", { name: "Afficher" }).click();

    await expect(page).toHaveURL(`${PATH}?event=${event.id}`);
    await expect(page.getByRole("heading", { level: 2, name: event.name })).toBeVisible();
    await expect(page.getByRole("table", { name: "Top 10 joueurs" })).toContainText(player.name);
    await expect(page.getByRole("table", { name: "Top 10 MJs" })).toContainText(gm.name);
  });

  test("opens straight on an event from its link, and reports unknown ones", async ({ page }) => {
    const { event } = seed();
    await page.goto(`${PATH}?event=${event.id}`);
    await expect(page.getByRole("heading", { level: 2, name: event.name })).toBeVisible();

    await page.goto(`${PATH}?event=999999`);
    await expect(page.getByRole("alert").getByRole("heading", { name: "Événement introuvable" })).toBeVisible();
  });

  test("keeps the session across reloads (refresh cookie, token in memory)", async ({ page }) => {
    await page.goto(PATH);
    await expect(page.getByRole("table", { name: "Top 10 joueurs — OS" })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("table", { name: "Top 10 joueurs — OS" })).toBeVisible();
    // The access token never reaches storage.
    const stored = await page.evaluate(() => JSON.stringify({ ...localStorage, ...sessionStorage }));
    expect(stored).not.toContain("eyJ");
  });

  test("skip link moves focus to the main content", async ({ page }) => {
    await page.goto(PATH);
    await expect(page.getByRole("table", { name: "Top 10 joueurs — OS" })).toBeVisible();
    await page.keyboard.press("Tab");
    const skip = page.getByRole("link", { name: "Aller au contenu principal" });
    await expect(skip).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.locator("main")).toBeFocused();
  });

  for (const theme of ["light", "dark"] as const) {
    test(`meets WCAG 2.2 AA in the ${theme} theme`, async ({ page }) => {
      const { event } = seed();
      await useTheme(page, theme);
      await page.goto(PATH);
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      await expect(page.getByRole("table", { name: "Top 10 joueurs — OS" })).toBeVisible();
      await expectAccessible(page);

      await page.goto(`${PATH}?event=${event.id}`);
      await expect(page.getByRole("table", { name: "Top 10 joueurs" })).toBeVisible();
      await expectAccessible(page);
    });
  }
});

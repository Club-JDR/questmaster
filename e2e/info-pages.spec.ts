/**
 * The "Informations" pages on the Vue front: badges, calendar, statistics,
 * systems and VTTs. Public pages stay public; the badges are members only.
 * Each is checked against WCAG 2.2 AA in both themes.
 */
import { expect, expectAccessible, seed, test, useTheme, type Page } from "./fixtures";

/** Wait for a page's data: its loading message gone. */
async function loaded(page: Page): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: "Chargement" })).toHaveCount(0);
}

test.describe("anonymous visitor", () => {
  test("browses the systems and opens one", { tag: "@smoke" }, async ({ page }) => {
    const { system, gm } = seed();
    await page.goto("/systemes/");
    await expect(page).toHaveTitle("QuestMaster - Systèmes");

    await page.getByRole("link", { name: system.name }).click();
    await expect(page).toHaveURL(`/systemes/${system.id}/`);
    await expect(page.getByRole("heading", { level: 1, name: system.name })).toBeVisible();
    await expect(page).toHaveTitle(`QuestMaster - ${system.name}`);
    // The GM of the seeded game ran it; anonymous visitors are invited to log in.
    await expect(page.getByText(gm.name)).toBeVisible();
    await expect(page.getByRole("link", { name: "Connectez-vous" })).toHaveAttribute(
      "href",
      `/api/v1/auth/discord/login/?next=${encodeURIComponent(`/systemes/${system.id}/`)}`,
    );
    await expect(page.getByRole("button", { name: /Je veux jouer/ })).toHaveCount(0);
  });

  test("reads the statistics and switches periods", async ({ page }) => {
    await page.goto("/stats/");
    await loaded(page);
    const periods = page.getByRole("navigation", { name: "Période des statistiques" });
    await expect(periods.getByRole("link", { name: "Depuis le début" })).toHaveAttribute(
      "aria-current",
      "page",
    );

    await periods.getByRole("link", { name: "Mois" }).click();
    await expect(page).toHaveURL("/stats/?period=month");
    await expect(periods.getByRole("link", { name: "Mois" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    // The seeded session is this month's: the month view lists its game.
    await expect(page.getByRole("cell", { name: seed().game.name })).toBeVisible();
  });

  test("sees this month's sessions on the calendar", async ({ page }) => {
    const { game } = seed();
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto("/calendrier/");
    const event = page.getByRole("link", { name: new RegExp(game.name) });
    await expect(event.first()).toHaveAttribute("href", `/annonces/${game.slug}/`);
  });

  test("finds the Konami code's easter egg", async ({ page }) => {
    await page.goto("/systemes/");
    await loaded(page);
    for (const key of ["ArrowUp", "ArrowUp", "ArrowDown", "ArrowDown", "ArrowLeft", "ArrowRight"]) {
      await page.keyboard.press(key);
    }
    for (const key of ["ArrowLeft", "ArrowRight", "b", "a"]) await page.keyboard.press(key);
    // A decorative overlay plays one effect, then removes itself (every effect is under 5 s).
    const overlay = page.locator("body > div[aria-hidden=true]").filter({ has: page.locator("img") });
    await expect(overlay).toHaveCount(1);
    await expect(overlay).toHaveCount(0, { timeout: 6000 });
  });

  test("lists the VTTs", async ({ page }) => {
    await page.goto("/vtts/");
    await expect(page.getByRole("heading", { level: 1, name: "Virtual TableTops" })).toBeVisible();
    await loaded(page);
    await expect(page.getByRole("alert")).toHaveCount(0);
  });

  test("is sent to the login page by the badges", async ({ page }) => {
    // The login would go on to Discord: stop there.
    await page.route("**/auth/discord/login/*", (route) => route.fulfill({ body: "login" }));
    await page.goto("/badges/");
    await expect(page).toHaveURL("/api/v1/auth/discord/login/?next=%2Fbadges%2F");
  });
});

test.describe("logged-in player", () => {
  test.use({ loggedIn: true });

  test("sees their badges and looks up someone else's", { tag: "@smoke" }, async ({ page }) => {
    const { player, gm } = seed();
    await page.goto("/badges/");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(`Badges de ${player.name}`);
    await expect(page.getByRole("listitem").filter({ hasText: "×7" })).toBeVisible();

    const search = page.getByRole("combobox", { name: "Rechercher un·e utilisateur·rice" });
    await search.fill(gm.name.slice(0, 6));
    await expect(page.getByRole("option", { name: new RegExp(gm.name) })).toBeVisible();
    await search.press("ArrowDown");
    await page.getByRole("option", { name: new RegExp(gm.name) }).click();
    await page.getByRole("button", { name: "Rechercher" }).click();

    await expect(page).toHaveURL(`/badges/?user_id=${gm.id}`);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(`Badges de ${gm.name}`);
  });

  test("declares and withdraws an interest in a system", async ({ page }) => {
    const { system, player } = seed();
    await page.goto(`/systemes/${system.id}/`);
    const toggle = page.getByRole("button", { name: /jouer/ });
    const players = page.getByRole("region", { name: "Joueur·euses intéressé·es" });
    await expect(toggle).toHaveAttribute("aria-pressed", "false");

    await toggle.click();
    await expect(toggle).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByRole("status").filter({ hasText: "Intérêt enregistré." })).toBeVisible();
    await expect(players).toContainText(player.name);

    await toggle.click();
    await expect(toggle).toHaveAttribute("aria-pressed", "false");
    await expect(page.getByRole("status").filter({ hasText: "Intérêt retiré." })).toBeVisible();
    await expect(players).not.toContainText(player.name);
  });

  test("moves between front pages without reloading, focus on the new heading", async ({
    page,
  }) => {
    await page.goto("/badges/classement/");
    await expect(page.getByRole("table", { name: "Top 10 joueurs — OS" })).toBeVisible();
    await page.locator("#infoMenu").click();
    await page.locator("#statsLink").click();

    await expect(page).toHaveURL("/stats/");
    await expect(page).toHaveTitle("QuestMaster - Statistiques");
    await expect(page.getByRole("heading", { level: 1, name: "Statistiques" })).toBeFocused();
  });

  for (const theme of ["light", "dark"] as const) {
    test(`meets WCAG 2.2 AA in the ${theme} theme`, async ({ page }) => {
      test.slow(); // seven accessibility checks
      const { system } = seed();
      await useTheme(page, theme);
      for (const path of [
        "/badges/",
        "/calendrier/",
        "/stats/",
        "/stats/?period=month",
        "/systemes/",
        `/systemes/${system.id}/`,
        "/vtts/",
      ]) {
        await page.goto(path);
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
        await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
        await loaded(page);
        await expectAccessible(page);
      }
    });
  }
});

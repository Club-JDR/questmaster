/**
 * The game lists on the Vue front: every announcement, a special event's,
 * "Mes parties" and "Mes annonces". Public lists stay public; each state is
 * checked against WCAG 2.2 AA in both themes.
 */
import { expect, expectAccessible, seed, test, useTheme, type Page } from "./fixtures";

/** Wait for the cards: the loading status gone. */
async function loaded(page: Page): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: "Chargement" })).toHaveCount(0);
}

function card(page: Page, slug: string) {
  return page.locator(`a[href="/annonces/${slug}/"]`);
}

test.describe("anonymous visitor", () => {
  test("sees the open games and searches the archived ones", async ({ page }) => {
    const { openGame, game } = seed();
    await page.goto("/annonces/");
    await expect(page).toHaveTitle("QuestMaster - Annonces");
    await loaded(page);
    await expect(card(page, openGame.slug).getByRole("heading")).toHaveText(openGame.name);
    await expect(card(page, game.slug)).toHaveCount(0); // archived: not by default

    await page.getByText("Recherche avancée").click();
    await page.getByRole("textbox", { name: "Nom de l'annonce" }).fill("E2E Partie");
    await page.getByText("Archivées", { exact: true }).click();
    await page.getByRole("button", { name: "Rechercher" }).click();

    await expect(page).toHaveURL(/\/annonces\/\?name=E2E\+Partie&open=on&archived=on$/);
    await expect(card(page, game.slug)).toBeVisible();
    await expect(card(page, openGame.slug)).toBeVisible();
    // Reloading the URL gives the same search (the filters live in the query string).
    await page.reload();
    await expect(page.getByRole("textbox", { name: "Nom de l'annonce" })).toHaveValue("E2E Partie");
    await expect(card(page, game.slug)).toBeVisible();
  });

  test("opens a special event's list", async ({ page }) => {
    const { event, game } = seed();
    await page.goto(`/annonces/evenement/${event.id}/`);
    await expect(
      page.getByRole("heading", { level: 1, name: `Annonces – ${event.name}` }),
    ).toBeVisible();
    await expect(page).toHaveTitle(`QuestMaster - Annonces – ${event.name}`);
    await loaded(page);
    // Its only game is archived: shown once "Archivées" is ticked.
    await expect(page.getByRole("alert")).toContainText("Aucune annonce");
    await page.goto(`/annonces/evenement/${event.id}/?archived=on`);
    await expect(card(page, game.slug)).toBeVisible();
  });

  test("is told an unknown event does not exist", async ({ page }) => {
    await page.goto("/annonces/evenement/999999/");
    await expect(page.getByRole("alert")).toContainText("L'événement demandé n'existe pas.");
  });

  test("follows a system's link to its games, in the app", async ({ page }) => {
    const { system, openGame } = seed();
    await page.goto(`/systemes/${system.id}/`);
    await page.getByRole("link", { name: "Voir les annonces pour ce système" }).click();

    await expect(page).toHaveURL(`/annonces/?system=${system.id}`);
    const heading = page.getByRole("heading", { level: 1, name: "Annonces" });
    await expect(heading).toBeFocused();
    await expect(card(page, openGame.slug)).toBeVisible();
    await expect(page.getByRole("combobox", { name: "Système" })).toHaveValue(String(system.id));
  });

  test("is sent to the login page by the personal lists", async ({ page }) => {
    await page.route("**/auth/discord/login/*", (route) => route.fulfill({ body: "login" }));
    await page.goto("/mes_parties/");
    await expect(page).toHaveURL("/api/v1/auth/discord/login/?next=%2Fmes_parties%2F");
  });
});

test.describe("logged-in player", () => {
  test.use({ loggedIn: true });

  test("lists their games, archived included", async ({ page }) => {
    const { openGame, game } = seed();
    await page.goto("/mes_parties/");
    await expect(
      page.getByRole("heading", { level: 1, name: "Mes parties en cours" }),
    ).toBeVisible();
    await loaded(page);
    await expect(card(page, openGame.slug)).toBeVisible();
    await expect(card(page, game.slug)).toBeVisible();
  });

  test("is told that “Mes annonces” is for GMs", async ({ page }) => {
    await page.goto("/mes_annonces/");
    await expect(page.getByRole("alert")).toHaveText("Cette page est réservée aux MJ.");
  });
});

for (const theme of ["light", "dark"] as const) {
  test.describe(`accessibility (${theme})`, () => {
    test("the game list and its search", async ({ page }) => {
      await useTheme(page, theme);
      await page.goto("/annonces/");
      await loaded(page);
      await expectAccessible(page);
      await page.getByText("Recherche avancée").click();
      await expectAccessible(page);
    });

    test.describe("as a player", () => {
      test.use({ loggedIn: true });

      test("their games", async ({ page }) => {
        await useTheme(page, theme);
        await page.goto("/mes_parties/");
        await loaded(page);
        await expectAccessible(page);
      });
    });
  });
}

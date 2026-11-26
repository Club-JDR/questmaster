/**
 * The game lists on the Vue front: every announcement, a special event's,
 * "Mes parties" and "Mes annonces", the search's filters (a GM's drafts
 * included). Public lists stay public; each state is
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
  test("sees the open games and searches the archived ones", { tag: "@smoke" }, async ({ page }) => {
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

  test("narrows the list by VTT, type and public, through the URL", async ({ page }) => {
    const { openGame, lifeGames } = seed();
    const campaign = lifeGames.toBranch.slug;
    const toggle = (group: string, label: string) =>
      page.getByRole("group", { name: group }).getByText(label, { exact: true }).click();
    const search = async (change: () => Promise<void>) => {
      await page.goto("/annonces/");
      await loaded(page);
      await page.getByText("Recherche avancée").click();
      await change();
      await page.getByRole("button", { name: "Rechercher" }).click();
      await loaded(page);
    };

    await search(async () => {
      await page.getByRole("combobox", { name: "VTT" }).selectOption({ label: "E2E VTT" });
    });
    await expect(page).toHaveURL(/vtt=\d+/);
    await expect(card(page, openGame.slug)).toBeVisible();
    await expect(card(page, campaign)).toHaveCount(0);

    await search(() => toggle("Type", "One-shots"));
    await expect(card(page, campaign)).toBeVisible();
    await expect(card(page, openGame.slug)).toHaveCount(0);

    await search(async () => {
      await toggle("Public", "Tout public");
      await toggle("Public", "18+");
    });
    await expect(page).toHaveURL(/\?16%2B=on$/); // only the ticked public
    await expect(card(page, openGame.slug)).toBeVisible(); // 16+
    await expect(card(page, campaign)).toHaveCount(0);
    // The URL holds the search: reloaded, the same filters.
    await page.reload();
    await loaded(page);
    await expect(card(page, openGame.slug)).toBeVisible();
    await expect(card(page, campaign)).toHaveCount(0);
    // Drafts are no visitor's.
    await expect(page.getByRole("group", { name: "Statut" }).getByText("Brouillons")).toHaveCount(0);
  });

  for (const theme of ["light", "dark"] as const) {
    test(`no card is hidden behind the pager, whose links start over from the top (${theme})`, async ({
      page,
    }) => {
      await useTheme(page, theme);
      // Three pages of twelve: more games than the seed has.
      await page.route(/\/api\/v1\/games\/\?/, async (route) => {
        const answer = await route.fetch();
        const body = await answer.json();
        const items = Array.from({ length: 12 }, (_, index) => ({
          ...body.items[0],
          id: 1000 + index,
          slug: `e2e-page-${index}`,
        }));
        const current = Number(new URL(route.request().url()).searchParams.get("page") ?? 1);
        await route.fulfill({ response: answer, json: { ...body, items, page: current, pages: 3, total: 36 } });
      });
      await page.goto("/annonces/");
      await loaded(page);
      const last = card(page, "e2e-page-11");
      const next = page.getByRole("link", { name: "Suivantes" });
      await next.scrollIntoViewIfNeeded();
      await page.evaluate(() => window.scrollTo(0, 0));
      for (let index = 0; index < 12; index++) {
        const each = card(page, `e2e-page-${index}`);
        await each.focus();
        // Nothing lies over the focused card, at its centre and along its bottom edge.
        const covered = await each.evaluate((element) => {
          const box = element.getBoundingClientRect();
          const inView = (y: number) => y >= 0 && y < window.innerHeight;
          return [box.top + box.height / 2, box.bottom - 12]
            .filter(inView)
            .some((y) => !element.contains(document.elementFromPoint(box.left + box.width / 2, y)));
        });
        expect(covered, `card ${index}`).toBe(false);
      }
      await expect(last).toBeFocused();
      await page.keyboard.press("Tab");
      await expect(next).toBeFocused();
      await expectAccessible(page);

      await page.keyboard.press("Enter");
      await expect(page).toHaveURL(/page=2/);
      await expect(page.getByRole("heading", { level: 1, name: "Annonces" })).toBeFocused();
      expect(await page.evaluate(() => window.scrollY)).toBe(0);
      // The handler may still be answering for the second page.
      await page.unrouteAll({ behavior: "wait" });
    });
  }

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

test.describe("a GM", () => {
  test.use({ asGm: true });

  test("finds their drafts", async ({ page }) => {
    const { openGame, lifeGames } = seed();
    await page.goto("/annonces/");
    await loaded(page);
    await page.getByText("Recherche avancée").click();
    const statuses = page.getByRole("group", { name: "Statut" });
    await statuses.getByText("Ouvertes", { exact: true }).click();
    await statuses.getByText("Brouillons", { exact: true }).click();
    await page.getByRole("button", { name: "Rechercher" }).click();
    await loaded(page);
    await expect(card(page, lifeGames.hiddenDraft.slug)).toBeVisible();
    await expect(card(page, openGame.slug)).toHaveCount(0);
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

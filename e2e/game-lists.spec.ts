/**
 * The game list on the Vue front and its search: the filters (an event's
 * games, one's own as player or GM, a GM's drafts), the quick queries that add
 * up, the saved searches, and the header's quick search. The list stays
 * public; each state is checked against WCAG 2.2 AA in both themes.
 */
import { expect, expectAccessible, seed, test, useTheme, type Page } from "./fixtures";

/** Wait for the cards: the loading status gone. */
async function loaded(page: Page): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: "Chargement" })).toHaveCount(0);
}

/** The lists' search field. */
function searchBox(page: Page) {
  return page.getByRole("combobox", { name: "Rechercher des annonces" });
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

    await searchBox(page).fill("E2E Partie statut:ouverte,archivée");
    await page.getByRole("button", { name: "Rechercher" }).click();

    await expect(page).toHaveURL(/\/annonces\/\?name=E2E\+Partie&open=on&archived=on$/);
    await expect(card(page, game.slug)).toBeVisible();
    await expect(card(page, openGame.slug)).toBeVisible();
    // Reloading the URL gives the same search (the filters live in the query string).
    await page.reload();
    // Two of the three statuses: the one left out reads as an exclusion.
    await expect(searchBox(page)).toHaveValue("-statut:complète type:one-shot,campagne public:tout-public,16+,18+ E2E Partie");
    await expect(card(page, game.slug)).toBeVisible();
  });

  test("narrows the list by VTT, type and public, through the URL", async ({ page }) => {
    const { openGame, lifeGames } = seed();
    const campaign = lifeGames.toBranch.slug;
    const search = async (query: string) => {
      await page.goto("/annonces/");
      await loaded(page);
      await searchBox(page).fill(query);
      await page.getByRole("button", { name: "Rechercher" }).click();
      await loaded(page);
    };

    await search('vtt:"E2E VTT"');
    await expect(page).toHaveURL(/vtt=\d+/);
    await expect(card(page, openGame.slug)).toBeVisible();
    await expect(card(page, campaign)).toHaveCount(0);

    await search("type:campagne");
    await expect(card(page, campaign)).toBeVisible();
    await expect(card(page, openGame.slug)).toHaveCount(0);

    await search("public:16+");
    // Only the ticked public; no statut: typed, so the open games.
    await expect(page).toHaveURL(/[?&]16%2B=on$/);
    await expect(card(page, openGame.slug)).toBeVisible(); // 16+
    await expect(card(page, campaign)).toHaveCount(0);
    // The URL holds the search: reloaded, the same filters.
    await page.reload();
    await loaded(page);
    await expect(card(page, openGame.slug)).toBeVisible();
    await expect(card(page, campaign)).toHaveCount(0);
    // Drafts are no visitor's.
    await searchBox(page).fill("statut:brouillon");
    await page.getByRole("button", { name: "Rechercher" }).click();
    await expect(page.getByRole("alert")).toContainText("valeur inconnue");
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

  test("lists a special event's games", async ({ page }) => {
    const { event, game } = seed();
    await page.goto(`/annonces/?event=${event.id}`);
    await loaded(page);
    await expect(searchBox(page)).toHaveValue(/^statut:ouverte type:one-shot,campagne public:tout-public,16\+,18\+ événement:/);
    // Its only game is archived: shown once the archived games are picked.
    await expect(page.getByRole("status").filter({ hasText: "Aucune annonce" })).toBeVisible();
    const filters = page.getByRole("group", { name: /^Filtres rapides/ });
    await filters.getByRole("button", { name: /^Statut/ }).click();
    await filters.getByRole("button", { name: "Archivées" }).click();
    await expect(searchBox(page)).toHaveValue(/^-statut:complète type:one-shot,campagne public:tout-public,16\+,18\+ événement:/);
    await expect(card(page, game.slug)).toBeVisible();
  });

  test("shows a system's open games on its page and links to the search", async ({ page }) => {
    const { system, openGame } = seed();
    await page.goto(`/systemes/${system.id}/`);
    await expect(card(page, openGame.slug)).toBeVisible();
    // "Voir les N annonces ouvertes" past the few shown, as with the seeded games.
    const search = /^(Voir les \d+ annonces ouvertes|Rechercher les annonces de ce système)$/;
    await page.getByRole("link", { name: search }).click();

    await expect(page).toHaveURL(`/annonces/?system=${system.id}`);
    const heading = page.getByRole("heading", { level: 1, name: "Annonces" });
    await expect(heading).toBeFocused();
    await expect(card(page, openGame.slug)).toBeVisible();
    await expect(searchBox(page)).toHaveValue(/^statut:ouverte type:one-shot,campagne public:tout-public,16\+,18\+ système:/);
  });

  test("finds a game from the header's quick search", async ({ page }) => {
    const { openGame } = seed();
    await page.goto("/calendrier/");
    await page.keyboard.press("ControlOrMeta+k");
    const dialog = page.getByRole("dialog", { name: "Rechercher" });
    await expect(dialog).toBeVisible();
    await dialog.getByRole("combobox").fill(openGame.name);
    // The game itself, not "Chercher « … » dans les annonces".
    const option = dialog.getByRole("option", { name: new RegExp(`^${openGame.name}`) });
    await expect(option).toBeVisible();
    await option.click();
    await expect(page).toHaveURL(`/annonces/${openGame.slug}/`);
  });
});

test.describe("logged-in player", () => {
  test.use({ loggedIn: true });

  test("lists their games, archived included, and saves the search", async ({ page }) => {
    const { openGame, game } = seed();
    await page.goto("/annonces/");
    await loaded(page);
    const quick = page.getByRole("group", { name: "Requêtes rapides" });
    await quick.getByRole("button", { name: "Je joue" }).click();
    // One's own games: every status, spelt out in the field.
    await expect(page).toHaveURL("/annonces/?mine=player&open=on&closed=on&archived=on&draft=on");
    await loaded(page);
    await expect(searchBox(page)).toHaveValue("statut:ouverte,complète,archivée type:one-shot,campagne public:tout-public,16+,18+ moi:joueur·euse");
    const statuses = page.getByRole("group", { name: /^Filtres rapides/ }).getByRole("button", { name: /^Statut/ });
    await statuses.click();
    await expectAccessible(page); // the drop-down open
    await statuses.click();
    await expect(card(page, openGame.slug)).toBeVisible();
    await expect(card(page, game.slug)).toBeVisible();
    await expect(quick.getByRole("button", { name: "Je mène" })).toHaveCount(0);

    const saved = page.getByRole("group", { name: "Mes recherches enregistrées" });
    await saved.getByRole("button", { name: "Enregistrer cette recherche" }).click();
    await page.getByLabel("Nom de la recherche").fill(`Mes tables ${Date.now()}`);
    await saved.getByRole("button", { name: "Enregistrer", exact: true }).click();
    const link = saved.getByRole("link", { name: /^Mes tables/ });
    await expect(link).toHaveAttribute("aria-current", "true");
    await expectAccessible(page);

    // The profile lists it, spelt out; deleting it there cleans up (the next run starts without one).
    await page.goto("/profil/?onglet=recherches");
    const row = page.getByRole("listitem").filter({ hasText: /^Mes tables/ });
    await expect(row).toContainText("moi:joueur·euse");
    await expectAccessible(page);
    await row.getByRole("button", { name: /^Supprimer Mes tables/ }).click();
    await expect(page.getByText("Aucune recherche enregistrée.")).toBeVisible();
  });
});

test.describe("a GM", () => {
  test.use({ asGm: true });

  test("finds their drafts", async ({ page }) => {
    const { openGame, lifeGames } = seed();
    await page.goto("/annonces/");
    await loaded(page);
    await searchBox(page).fill("statut:brouil");
    await page.getByRole("option", { name: /brouillon/ }).click();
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
      await searchBox(page).fill("sta");
      await expect(page.getByRole("listbox", { name: "Suggestions" })).toBeVisible();
      await expectAccessible(page);
    });

    test.describe("as a player", () => {
      test.use({ loggedIn: true });

      test("their games", async ({ page }) => {
        await useTheme(page, theme);
        await page.goto("/annonces/?mine=player");
        await loaded(page);
        await expectAccessible(page);
      });

      test("the header's quick search", async ({ page }) => {
        await useTheme(page, theme);
        await page.goto("/annonces/");
        await page.locator("#powerbarTrigger").click();
        const dialog = page.getByRole("dialog", { name: "Rechercher" });
        await expect(dialog.getByRole("option").first()).toBeVisible();
        await expectAccessible(page);
        await dialog.getByRole("combobox").fill("sta");
        await expect(dialog.getByRole("option", { name: /Statistiques/ })).toBeVisible();
        await expectAccessible(page);
      });
    });
  });
}

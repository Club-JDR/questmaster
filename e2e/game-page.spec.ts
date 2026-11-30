/**
 * A game's page on the Vue front: public, a player's view, and its GM's panel
 * (sessions, registrations). The GM scenario works on its own campaign, reset
 * by each seed, so no other scenario sees what it changes. Every state is
 * checked against WCAG 2.2 AA in both themes, dialogs included.
 */
import { expect, expectAccessible, seed, test, useTheme, type Page } from "./fixtures";

async function loaded(page: Page): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: "Chargement" })).toHaveCount(0);
}

test.describe("anonymous visitor", () => {
  test("reads a game and is offered to log in to sign up", { tag: "@smoke" }, async ({ page }) => {
    const { openGame, gm } = seed();
    await page.goto(`/annonces/${openGame.slug}/`);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(openGame.name);
    await expect(page).toHaveTitle(`QuestMaster - ${openGame.name}`);
    await expect(page.getByText(gm.name).first()).toBeVisible();
    await expect(page.getByRole("link", { name: "Connectez-vous pour vous inscrire" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Gérer l'annonce" })).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "Activité" })).toHaveCount(0);
  });

  test("opens a game from the list, in the app", { tag: "@smoke" }, async ({ page }) => {
    const { openGame } = seed();
    await page.goto("/annonces/");
    await loaded(page);
    await page.locator(`a[href="/annonces/${openGame.slug}/"]`).click();

    await expect(page).toHaveURL(`/annonces/${openGame.slug}/`);
    await expect(page.getByRole("heading", { level: 1, name: openGame.name })).toBeFocused();
  });

  test("loads a game pointed at ahead, once", async ({ page }) => {
    const { openGame } = seed();
    await page.goto("/annonces/");
    await loaded(page);
    let asked = 0;
    page.on("request", (request) => {
      if (request.url().endsWith(`/games/${openGame.slug}/page/`)) asked += 1;
    });
    const link = page.locator(`a[href="/annonces/${openGame.slug}/"]`);
    const ahead = page.waitForResponse(`**/games/${openGame.slug}/page/`);
    await link.hover();
    await ahead;
    await link.click();
    await expect(page.getByRole("heading", { level: 1, name: openGame.name })).toBeFocused();
    expect(asked).toBe(1);
  });

  test("goes back to the list where it was", async ({ page }) => {
    const { openGame } = seed();
    // Long enough to scroll.
    await page.route(/\/api\/v1\/games\/\?/, async (route) => {
      const answer = await route.fetch();
      const body = await answer.json();
      const items = [
        ...Array.from({ length: 11 }, (_, i) => ({ ...body.items[0], id: 1000 + i, slug: `e2e-back-${i}` })),
        { ...body.items[0], slug: openGame.slug, name: openGame.name },
      ];
      await route.fulfill({ response: answer, json: { ...body, items, pages: 1, total: 12 } });
    });
    await page.goto("/annonces/");
    await loaded(page);
    const link = page.locator(`a[href="/annonces/${openGame.slug}/"]`);
    await link.scrollIntoViewIfNeeded();
    const before = await page.evaluate(() => window.scrollY);
    expect(before).toBeGreaterThan(100);
    await link.click();
    await expect(page.getByRole("heading", { level: 1, name: openGame.name })).toBeFocused();
    expect(await page.evaluate(() => window.scrollY)).toBe(0);

    await page.goBack();
    await expect(page).toHaveTitle("QuestMaster - Annonces");
    await expect(page.getByRole("heading", { level: 1, name: "Annonces" })).toBeFocused();
    await expect
      .poll(async () => Math.abs((await page.evaluate(() => window.scrollY)) - before))
      .toBeLessThan(5);
  });

  test("sees the page's shape while a game loads", async ({ page }) => {
    const { openGame } = seed();
    let answer = (): void => undefined;
    const held = new Promise<void>((resolve) => (answer = resolve));
    await page.route(`**/api/v1/games/${openGame.slug}/page/`, async (route) => {
      await held;
      await route.continue();
    });
    await page.goto(`/annonces/${openGame.slug}/`);
    await expect(page.locator(".skeleton-page")).toBeVisible();
    await expect(page.getByRole("status").filter({ hasText: "Chargement de l'annonce" })).toBeAttached();
    for (const theme of ["dark", "light"]) {
      await page.evaluate((value) => (document.documentElement.dataset.theme = value), theme);
      await expectAccessible(page);
    }
    await page.emulateMedia({ reducedMotion: "reduce" });
    const animation = await page
      .locator(".skeleton")
      .first()
      .evaluate((element) => getComputedStyle(element).animationName);
    expect(animation).toBe("none");
    answer();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(openGame.name);
    await expect(page.locator(".skeleton-page")).toHaveCount(0);
  });

  test("is told an unknown game does not exist", async ({ page }) => {
    await page.goto("/annonces/e2e-pas-de-partie/");
    await expect(page.getByRole("heading", { level: 1, name: "Annonce introuvable" })).toBeVisible();
  });
});

test.describe("registered player", () => {
  test.use({ loggedIn: true });

  test("can report a problem, from a dialog that gives focus back", { tag: "@smoke" }, async ({ page }) => {
    const { openGame } = seed();
    await page.goto(`/annonces/${openGame.slug}/`);
    await loaded(page);
    await expect(page.getByRole("button", { name: "S'inscrire" })).toHaveCount(0);
    await expect(page.getByText("Pas de salon Discord pour cette annonce.")).toBeVisible();

    const report = page.getByRole("button", { name: "Signaler" });
    // From the keyboard: Safari does not focus a clicked button, so it has no focus to give back.
    await report.focus();
    await page.keyboard.press("Enter");
    const dialog = page.getByRole("dialog", { name: "Signalement" });
    await expect(dialog).toBeVisible();
    // The templates come first: the focus is on the first one.
    await expect(dialog.getByRole("button", { name: "Problème avec le MJ" })).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(report).toBeFocused();
  });
});

test.describe("a member signing up", () => {
  test.use({ loggedIn: true });

  test("is shown at once, and taken back when refused", async ({ page }) => {
    const { gmGame, player } = seed();
    // Both answered here: the GM's scenario changes the same roster meanwhile.
    const body = {
      ...((await (await page.request.get(`/api/v1/games/${gmGame.slug}/page/`)).json()) as object),
      status: "open",
      players: [],
    };
    await page.route(`**/api/v1/games/${gmGame.slug}/page/`, (route) => route.fulfill({ json: body }));
    let refuse = (): void => undefined;
    const asked = new Promise<void>((resolve) => (refuse = resolve));
    await page.route(`**/api/v1/games/${gmGame.slug}/register/`, async (route) => {
      await asked;
      await route.fulfill({ status: 409, json: { code: "SCHEDULE_CONFLICT", error: "conflict" } });
    });
    await page.goto(`/annonces/${gmGame.slug}/`);
    await loaded(page);
    const roster = page.getByRole("region", { name: "Joueur·euses" });
    const signUp = page.locator("#signup-btn");
    await expect(signUp).toBeEnabled({ timeout: 15_000 });
    await signUp.click();

    await expect(roster).toContainText(player.name);
    await expect(signUp).toHaveText("Inscription…");
    await expect(page.getByRole("button", { name: "Signaler" })).toHaveCount(0);
    for (const theme of ["dark", "light"]) {
      await page.evaluate((value) => (document.documentElement.dataset.theme = value), theme);
      await expectAccessible(page);
    }

    refuse();
    await expect(page.getByRole("alert")).toContainText("Vous avez déjà une partie prévue");
    await expect(roster).not.toContainText(player.name);
    await expect(signUp).toBeEnabled({ timeout: 1_000 });
  });

  test("never sees the old seat count on going back to the list", async ({ page }) => {
    const { gmGame, player } = seed();
    // Answered here, as above: nothing is written, the GM's scenario goes on undisturbed.
    let signedUp = false;
    let list = Promise.resolve();
    let answerList = (): void => undefined;
    await page.route(/\/api\/v1\/games\/\?/, async (route) => {
      await list;
      const answer = await route.fetch();
      const body = await answer.json();
      const card = { ...body.items[0], slug: gmGame.slug, party_size: 7, player_count: signedUp ? 1 : 0 };
      await route.fulfill({ response: answer, json: { ...body, items: [card], pages: 1, total: 1 } });
    });
    const game = (await (await page.request.get(`/api/v1/games/${gmGame.slug}/page/`)).json()) as object;
    await page.route(`**/api/v1/games/${gmGame.slug}/page/`, (route) =>
      route.fulfill({
        json: {
          ...game,
          status: "open",
          players: signedUp ? [{ ...player, avatar: "/static/img/default_avatar.png" }] : [],
        },
      }),
    );
    await page.route(`**/api/v1/games/${gmGame.slug}/register/`, async (route) => {
      signedUp = true;
      await route.fulfill({ json: game });
    });

    await page.goto("/annonces/");
    await loaded(page);
    const link = page.locator(`a[href="/annonces/${gmGame.slug}/"]`);
    await expect(link).toContainText("0/7");
    await link.click();
    const signUp = page.locator("#signup-btn");
    await expect(signUp).toBeEnabled({ timeout: 15_000 });
    await signUp.click();
    await expect(page.getByRole("status").filter({ hasText: "Vous êtes inscrit·e." })).toBeVisible();

    // The list's answer is held: what shows meanwhile could only come from the cache.
    list = new Promise<void>((resolve) => (answerList = resolve));
    await page.goBack();
    await expect(page.getByRole("status").filter({ hasText: "Chargement des annonces" })).toBeAttached();
    await expect(link).toHaveCount(0);
    answerList();
    await expect(link).toContainText("1/7");
  });
});

test.describe("the game's GM", () => {
  test.use({ asGm: true });

  test("schedules and cancels a session, closes and reopens registrations", async ({ page }) => {
    test.slow(); // seven accessibility checks
    const { gmGame } = seed();
    await page.goto(`/annonces/${gmGame.slug}/`);
    await loaded(page);
    await expect(page.getByRole("button", { name: "Gérer l'annonce" })).toBeVisible();
    await expect(page.getByText("Aucune session planifiée")).toBeVisible();

    await page.getByRole("button", { name: "Ajouter une session" }).click();
    const form = page.getByRole("form", { name: "Ajouter une session" });
    await expect(form.getByLabel("Date")).not.toHaveValue("");
    await form.getByLabel("Durée").fill("longue");
    await expect(form.getByText("Durée illisible")).toBeVisible();
    await form.getByLabel("Durée").fill("2h30");
    await expect(form.getByText("(2h30)")).toBeVisible();
    for (const theme of ["dark", "light"]) {
      await page.evaluate((value) => (document.documentElement.dataset.theme = value), theme);
      await expectAccessible(page);
    }
    await form.getByRole("button", { name: "Ajouter" }).click();
    const said = page.getByRole("status").filter({ hasText: "Session ajoutée." });
    await expect(said).toBeInViewport();
    await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
    await expect(said).toBeInViewport();
    await expectAccessible(page);
    await expect(page.getByText("1/3 sessions renseignées — pensez à planifier")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Activité" })).toBeVisible();
    await expect(page.getByText("Session ajoutée", { exact: true }).last()).toBeVisible();

    await form.getByRole("button", { name: "Fermer" }).click();
    await expect(page.getByRole("button", { name: "Ajouter une session" })).toBeFocused();

    await page.getByRole("button", { name: "Supprimer la session 1" }).click();
    const asked = page.getByRole("group", { name: "Annuler la session 1" });
    await expect(asked.getByRole("button", { name: "Garder" })).toBeFocused();
    await expectAccessible(page);
    await asked.getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Session supprimée." })).toBeVisible();
    await expect(page.getByText("Aucune session planifiée")).toBeVisible();

    // Add the player from the card, then mark and remove them.
    const { player } = seed();
    const roster = page.getByRole("region", { name: "Joueur·euses" });
    await roster.getByRole("button", { name: "Ajouter un·e joueur·euse" }).click();
    const field = roster.getByRole("combobox");
    await field.fill(player.id);
    await page.keyboard.press("Enter");
    const mark = roster.getByRole("button", { name: `Retirer ${player.name}` });
    await expect(mark).toBeVisible();
    await expect(field).toHaveValue("");
    await expect(field).toBeFocused();
    await roster.getByRole("button", { name: "Fermer" }).click();

    for (const theme of ["dark", "light"]) {
      await page.evaluate((value) => (document.documentElement.dataset.theme = value), theme);
      await expectAccessible(page);
      await mark.click();
      await expect(mark).toHaveAttribute("aria-pressed", "true");
      await expectAccessible(page);
      if (theme === "dark") await mark.click();
    }
    await roster.getByRole("button", { name: "Retirer", exact: true }).click();
    await expect(mark).toHaveCount(0);
    await expect(roster.getByRole("button", { name: "Ajouter un·e joueur·euse" })).toBeFocused();

    const registrations = page.getByRole("switch", { name: "Inscriptions ouvertes" });
    await registrations.click();
    await expect(
      page.getByRole("status").filter({ hasText: `Annonce ${gmGame.name} fermée.` }),
    ).toBeVisible();
    await expect(registrations).not.toBeChecked();
    await registrations.click();
    await expect(
      page.getByRole("status").filter({ hasText: `Annonce ${gmGame.name} ouverte.` }),
    ).toBeVisible();
  });
});

for (const theme of ["light", "dark"] as const) {
  test.describe(`accessibility (${theme})`, () => {
    test("a game's public page", async ({ page }) => {
      const { openGame } = seed();
      await useTheme(page, theme);
      await page.goto(`/annonces/${openGame.slug}/`);
      await loaded(page);
      await expectAccessible(page);
    });

    test.describe("as a player", () => {
      test.use({ loggedIn: true });

      test("the report dialog", async ({ page }) => {
        const { openGame } = seed();
        await useTheme(page, theme);
        await page.goto(`/annonces/${openGame.slug}/`);
        await loaded(page);
        await page.getByRole("button", { name: "Signaler" }).click();
        await expect(page.getByRole("dialog", { name: "Signalement" })).toBeVisible();
        await expectAccessible(page);
      });
    });

    test.describe("as the GM", () => {
      test.use({ asGm: true });

      test("the GM's panel and its dialogs", async ({ page }) => {
        const { gmGame } = seed();
        await useTheme(page, theme);
        await page.goto(`/annonces/${gmGame.slug}/`);
        await loaded(page);
        await expect(page.getByRole("heading", { name: "Activité" })).toBeVisible();
        await expectAccessible(page);

        await page.getByRole("button", { name: "Ajouter un·e joueur·euse" }).click();
        await expect(page.getByRole("combobox", { name: "Rechercher un·e joueur·euse" })).toBeFocused();
        await expectAccessible(page);
        await page.keyboard.press("Escape");
        await expect(page.getByRole("button", { name: "Ajouter un·e joueur·euse" })).toBeFocused();

        await page.getByRole("button", { name: "Gérer l'annonce" }).click();
        await expectAccessible(page);
        await page.getByRole("button", { name: "Archiver" }).click();
        await expect(page.getByRole("dialog", { name: "Partie terminée ?" })).toBeVisible();
        await expectAccessible(page);
      });

      test("the archive dialog of a game without sessions", async ({ page }) => {
        // No scenario adds a session to it (the GM's campaign gets one meanwhile).
        const { lastSeat } = seed().lifeGames;
        await useTheme(page, theme);
        await page.goto(`/annonces/${lastSeat.slug}/`);
        await loaded(page);
        await page.getByRole("button", { name: "Gérer l'annonce" }).click();
        await page.getByRole("button", { name: "Archiver" }).click();
        const dialog = page.getByRole("dialog", { name: "Partie terminée ?" });
        await expect(dialog).toBeVisible();
        // No badge to hand out, and the GM is told.
        await expect(dialog.getByLabel("Distribuer les badges")).toBeDisabled();
        await expect(dialog.getByText("aucun badge ne sera distribué")).toBeVisible();
        await expectAccessible(page);
      });

      test("the edition in place", async ({ page }) => {
        const { gmGame } = seed();
        await useTheme(page, theme);
        await page.goto(`/annonces/${gmGame.slug}/editer/`);
        await expect(page).toHaveURL(`/annonces/${gmGame.slug}/?edition=1`);
        await expect(page.locator(".CodeMirror").first()).toBeVisible();
        await expectAccessible(page);

        const edition = page.getByRole("switch", { name: "Édition" });
        await page.getByLabel("Thèmes").fill("brume");
        await edition.click();
        await expect(page.getByText("avant de repasser en lecture ?")).toBeVisible();
        await expect(page.getByRole("button", { name: "Enregistrer" })).toBeFocused();
        await expectAccessible(page);
        await page.getByRole("button", { name: "Abandonner" }).click();
        await expect(edition).not.toBeChecked();
        await expect(edition).toBeFocused();
        await expect(page).toHaveURL(`/annonces/${gmGame.slug}/`);
        await expect(page).toHaveTitle(`QuestMaster - ${gmGame.name}`);
      });
    });
  });
}

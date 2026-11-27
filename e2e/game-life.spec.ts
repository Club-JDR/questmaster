/**
 * What changes a game's roster and its life, through the pages: the last seat,
 * a sign-up refused for a double-booked evening, a spectator, a clone, a
 * one-shot branched off a campaign with its players carried over, a draft
 * deleted, a campaign archived with its badges; sessions refused then
 * scheduled, a sign-up seen on coming back to the tab (live updates off), an admin editing a GM's
 * game and its roster, a session added to an agenda. Each works on its own game
 * (`lifeGames`, reset by each seed); what it creates is named `E2E Annonce …`
 * and deleted by the seed. The Discord side of these is in discord.spec.ts.
 */
import { expect, expectAccessible, inBrowserOf, seed, test, type Page } from "./fixtures";

async function loaded(page: Page): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: "Chargement" })).toHaveCount(0);
}

async function openGame(page: Page, slug: string): Promise<void> {
  await page.goto(`/annonces/${slug}/`);
  await loaded(page);
}

async function status(page: Page, text: string): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: text })).toBeVisible();
}

/** Sign up once the button is free (it waits 10 seconds: "read the announcement first"). */
async function signUp(page: Page): Promise<void> {
  const button = page.locator("#signup-btn");
  await expect(button).toBeEnabled({ timeout: 15_000 });
  await button.click();
}

/** Unfold the GM's actions. */
async function manage(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Gérer l'annonce" }).click();
}

function uniqueName(): string {
  return `E2E Annonce ${Date.now().toString(36)}${Math.floor(Math.random() * 1000)}`;
}

test.describe("a player", () => {
  test.use({ loggedIn: true });

  test("takes the last seat: the game is full, nobody else can sign up", async ({ page, browser }) => {
    test.slow(); // the sign-up button waits 10 seconds
    const { lifeGames, player } = seed();
    const { slug } = lifeGames.lastSeat;
    await openGame(page, slug);
    await signUp(page);
    await status(page, "Vous êtes inscrit·e.");
    await expect(page.getByRole("region", { name: "Joueur·euses" })).toContainText(player.name);
    await expect(page.getByText("Complet", { exact: true })).toBeVisible();

    await inBrowserOf(browser, "volunteer", async (other) => {
      await openGame(other, slug);
      await expect(other.getByText("Complet", { exact: true })).toBeVisible();
      await expect(other.locator("#signup-btn")).toHaveCount(0);
      await expectAccessible(other);
    });
  });

  test("is refused a game on an evening they already play", async ({ page }) => {
    test.slow(); // the sign-up button waits 10 seconds
    const { lifeGames, openGame: booked, player } = seed();
    await openGame(page, lifeGames.sameEvening.slug);
    await signUp(page);
    await expect(page.getByRole("alert")).toContainText("Vous avez déjà une partie prévue");
    await expect(page.getByRole("region", { name: "Joueur·euses" })).not.toContainText(player.name);
    // The evening is the open game's, which the player is in.
    await page.goto("/mes_parties/");
    await loaded(page);
    await expect(page.locator(`a[href="/annonces/${booked.slug}/"]`)).toBeVisible();
    await expect(page.locator(`a[href="/annonces/${lifeGames.sameEvening.slug}/"]`)).toHaveCount(0);
  });
});

test.describe("a member who does not play", () => {
  test.use({ asVolunteer: true });

  test("follows a game as a spectator, then stops", async ({ page }) => {
    const { lifeGames, volunteer } = seed();
    await openGame(page, lifeGames.sameEvening.slug);
    const roster = page.getByRole("region", { name: "Joueur·euses" });

    await page.getByRole("button", { name: "Suivre en tant que spectateur·ice" }).click();
    await status(page, "Vous suivez maintenant cette annonce.");
    await expect(roster.getByText(/Spectateur·ices \(1\)/)).toBeVisible();
    await expect(roster.getByLabel(volunteer.name)).toBeVisible();
    await expectAccessible(page);

    await page.getByRole("button", { name: "Ne plus suivre" }).click();
    await status(page, "Vous ne suivez plus cette annonce.");
    await expect(roster.getByLabel(volunteer.name)).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Suivre en tant que spectateur·ice" })).toBeVisible();
  });
});

test.describe("a GM", () => {
  test.use({ asGm: true });

  test("clones a game into a new draft", async ({ page }) => {
    const { gmGame } = seed();
    const name = uniqueName();
    await openGame(page, gmGame.slug);
    await manage(page);
    await page.getByRole("link", { name: "Cloner" }).click();

    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Cloner l'annonce");
    await loaded(page);
    await expect(page.getByLabel("Nom de l'annonce")).toHaveValue(gmGame.name);
    await expect(page.locator(".CodeMirror").first()).toContainText("Campagne de test (suite E2E)");
    await page.getByLabel("Nom de l'annonce").fill(name);
    await page.getByRole("button", { name: "Brouillon" }).click();

    await expect(page.getByRole("heading", { level: 1 })).toHaveText(name);
    await expect(page.getByText(`Annonce ${name} enregistrée.`)).toBeVisible();
    await expect(page).not.toHaveURL(new RegExp(gmGame.slug));
    await expect(page.getByText("Brouillon", { exact: true }).first()).toBeVisible();
  });

  test("deletes a draft, back on their games", async ({ page }) => {
    const { system, gmGame } = seed();
    const name = uniqueName();
    await page.goto("/annonce/");
    await loaded(page);
    await page.getByLabel("Nom de l'annonce").fill(name);
    await page.getByLabel("Système", { exact: true }).selectOption({ label: system.name });
    await page.getByText("Description du scénario", { exact: true }).click();
    await page.keyboard.type("Jamais jouée.");
    await page.getByRole("button", { name: "Brouillon" }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(name);

    await manage(page);
    await page.getByRole("button", { name: "Supprimer le brouillon" }).click();
    const dialog = page.getByRole("dialog", { name: "Supprimer ce brouillon ?" });
    await expect(dialog).toBeVisible();
    await expectAccessible(page);
    await dialog.getByRole("button", { name: "Supprimer" }).click();

    await expect(page).toHaveURL("/mes_annonces/");
    await expect(page.getByText("Annonce supprimée avec succès.")).toBeVisible();
    await loaded(page);
    await expect(page.locator(`a[href="/annonces/${gmGame.slug}/"]`)).toBeVisible();
    await expect(page.getByRole("heading", { name })).toHaveCount(0);
  });

  test("branches a one-shot off a campaign and carries a player over", async ({ page }) => {
    const { lifeGames, player } = seed();
    const name = uniqueName();
    await openGame(page, lifeGames.toBranch.slug);
    await manage(page);
    await page.getByRole("link", { name: "Proposer un one-shot ponctuel" }).click();

    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      `One-shot ponctuel pour « ${lifeGames.toBranch.name} »`,
    );
    await loaded(page);
    await page.getByLabel("Nom de l'annonce").fill(name);
    await page.getByText("Description du scénario", { exact: true }).click();
    await page.keyboard.type("Pour remplacer la session annulée.");
    await page.getByLabel("Date", { exact: true }).fill("2099-06-01T20:30");
    await page.getByRole("button", { name: "Créer le one-shot" }).click();

    const dialog = page.getByRole("dialog", { name: "Reporter les joueur·euses" });
    // After the creation, the silent opening and the game page's load: slow on a loaded stack.
    await expect(dialog).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(name);
    await expect(dialog.getByRole("checkbox", { name: player.name })).toBeChecked();
    await expectAccessible(page);
    await dialog.getByRole("button", { name: "Confirmer" }).click();

    await status(page, "Liste des joueur·euses reportée sur le one-shot.");
    await expect(page.getByRole("region", { name: "Joueur·euses" })).toContainText(player.name);
    await expect(page).not.toHaveURL(/branch_from/);
  });

  test("archives a campaign and hands out the badges", async ({ page }) => {
    test.slow(); // the archive button waits 10 seconds
    const { lifeGames, player, gm } = seed();
    const { slug, name } = lifeGames.toArchive;
    await openGame(page, slug);
    await manage(page);
    await page.getByRole("button", { name: "Archiver" }).click();
    const dialog = page.getByRole("dialog", { name: "Partie terminée ?" });
    await dialog.getByLabel("Distribuer les badges").check();
    await dialog.getByLabel("Je confirme que les sessions sont correctes").check();
    const confirm = dialog.getByRole("button", { name: "Archiver" });
    await expect(confirm).toBeEnabled({ timeout: 15_000 });
    await confirm.click();

    await status(page, `Annonce ${name} archivée.`);
    await expect(page.getByText("Archivée", { exact: true }).first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Gérer l'annonce" })).toBeVisible();
    await manage(page);
    await expect(page.getByRole("button", { name: "Archiver" })).toHaveCount(0);

    // The player has the campaign badge now; the GM theirs, once more (2 seeded).
    const badge = (badges: Page, title: string) =>
      badges.getByRole("listitem").filter({ has: badges.getByRole("heading", { name: title, exact: true }) });
    await page.goto(`/badges/?user_id=${player.id}`);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(`Badges de ${player.name}`);
    await expect(badge(page, "Badge Campagne")).toContainText("×1");
    await page.goto(`/badges/?user_id=${gm.id}`);
    await expect(badge(page, "Badge Campagne GM")).toContainText("×3");
  });
});

test.describe("a GM's sessions", () => {
  test.use({ asGm: true });

  test("refuses an overlapping session and an impossible length, then schedules the next", async ({
    page,
  }) => {
    await openGame(page, seed().lifeGames.toSchedule.slug);
    await page.getByRole("button", { name: "Ajouter une session" }).click();
    const form = page.getByRole("form", { name: "Ajouter une session" });
    const fill = async (date: string, start: string, duration: string) => {
      await form.getByLabel("Date").fill(date);
      await form.getByLabel("Début").fill(start);
      await form.getByLabel("Durée").fill(duration);
    };
    await fill("2099-05-10", "20:30", "2h");
    await form.getByRole("button", { name: "Ajouter" }).click();
    await status(page, "Session ajoutée.");

    await fill("2099-05-10", "21:00", "2h");
    await expect(form.getByText("Cette session chevauche une autre session de la partie.")).toBeVisible();
    await form.getByRole("button", { name: "Ajouter" }).click();
    await expect(form.getByLabel("Date")).toBeFocused();
    await expect(page.getByRole("button", { name: "Supprimer la session 2" })).toHaveCount(0);

    await fill("2099-05-11", "20:30", "30h");
    await expect(form.getByText("Dates de session invalides")).toBeVisible();
    await expectAccessible(page);

    await fill("2099-05-17", "20:30", "2h");
    await form.getByRole("button", { name: "Ajouter" }).click();
    await expect(page.getByRole("button", { name: "Supprimer la session 2" })).toBeVisible();
  });

  test("sees a sign-up made meanwhile once back on the tab", async ({ page, browser }) => {
    test.slow(); // the sign-up button waits 10 seconds
    const { lifeGames, player } = seed();
    const { slug } = lifeGames.watched;
    // Without the live updates (e2e/live-updates.spec.ts has them): as when `events` is down.
    await page.route("**/api/v1/events/**", (route) => route.fulfill({ status: 503, body: "" }));
    await openGame(page, slug);
    const roster = page.getByRole("region", { name: "Joueur·euses" });
    await expect(roster).not.toContainText(player.name);

    await inBrowserOf(browser, "player", async (other) => {
      await openGame(other, slug);
      await signUp(other);
      await status(other, "Vous êtes inscrit·e.");
    });
    await expect(roster).not.toContainText(player.name); // no periodic reload on a game page

    // The GM goes to another tab, then comes back.
    await page.evaluate(() => {
      const turn = (hidden: boolean) => {
        Object.defineProperty(document, "hidden", { configurable: true, get: () => hidden });
        document.dispatchEvent(new Event("visibilitychange"));
      };
      turn(true);
      turn(false);
    });
    await expect(roster).toContainText(player.name);
  });
});

test.describe("an admin, on a GM's game", () => {
  test.use({ asAdmin: true });

  test("edits it in place", async ({ page }) => {
    const { slug, name } = seed().lifeGames.adminEdit;
    await openGame(page, slug);
    await expect(page.getByRole("button", { name: "Gérer l'annonce" })).toBeVisible();
    await page.getByRole("switch", { name: "Édition" }).click();
    await expect(page.locator(".CodeMirror").first()).toBeVisible();
    const theme = `phare-${Date.now().toString(36)}`; // a change, whatever a former run left
    await page.getByLabel("Thèmes").fill(`brume, ${theme}`);
    await page.getByRole("button", { name: "Enregistrer" }).click();

    // Said once saved, the edition closed and the game reloaded: slow on a loaded stack.
    await expect(page.getByRole("status").filter({ hasText: "Annonce modifiée." })).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(name);
    await expect(page.getByText(theme).first()).toBeVisible();
  });

  test("adds a player from the raw editor, then removes them", async ({ page }) => {
    const { lifeGames, volunteer } = seed();
    const { slug, name } = lifeGames.adminRoster;
    await page.goto(`/admin/games/?q=${slug}`);
    await loaded(page);
    await page.getByRole("link", { name: `Éditer ${name}` }).click();
    await loaded(page);
    await expect(page.getByLabel("Slug")).toHaveValue(slug);

    await page.getByLabel("Joueur·euse à ajouter (nom ou ID Discord)").fill(volunteer.id);
    await page.getByRole("button", { name: "Ajouter" }).click();
    await expect(page.getByText("Joueur·euse ajouté·e.")).toBeVisible();
    await expect(page.getByText("Joueur·euses (1)")).toBeVisible();
    await expectAccessible(page);

    await page.getByRole("button", { name: `Retirer ${volunteer.name} de la partie` }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Retirer" }).click();
    await expect(page.getByText("Joueur·euse retiré·e.")).toBeVisible();
    await expect(page.getByText("Joueur·euses (0)")).toBeVisible();

    await openGame(page, slug);
    await expect(page.getByRole("region", { name: "Joueur·euses" })).not.toContainText(volunteer.name);
  });
});

test("a visitor adds a session to their agenda", async ({ page }) => {
  const { game } = seed();
  await openGame(page, game.slug);
  await page.getByLabel("Ajouter la session 1 à mon agenda").click();

  const google = page.getByRole("link", { name: /Google Agenda/ });
  await expect(google).toBeVisible();
  const googleUrl = new URL((await google.getAttribute("href"))!);
  expect(googleUrl.hostname).toBe("calendar.google.com");
  expect(googleUrl.searchParams.get("text")).toContain(game.name);
  expect(googleUrl.searchParams.get("dates")).toMatch(/^\d{8}T\d{6}Z\/\d{8}T\d{6}Z$/);
  const outlook = new URL((await page.getByRole("link", { name: /Outlook\.com/ }).getAttribute("href"))!);
  expect(outlook.hostname).toBe("outlook.live.com");
  expect(outlook.searchParams.get("subject")).toContain(game.name);

  const ics = page.getByRole("link", { name: /Fichier \.ics/ });
  await expect(ics).toHaveAttribute("download", "session.ics");
  const file = decodeURIComponent((await ics.getAttribute("href"))!.split(",")[1]);
  expect(file).toContain("BEGIN:VEVENT");
  expect(file).toContain(`/annonces/${game.slug}/`);
  expect(file).toMatch(/DTSTART:\d{8}T\d{6}Z/);
  await expectAccessible(page);
});

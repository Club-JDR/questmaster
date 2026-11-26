/**
 * What changes a game's roster and its life, through the pages: the last seat,
 * a sign-up refused for a double-booked evening, a spectator, a clone, a
 * one-shot branched off a campaign with its players carried over, a draft
 * deleted, a campaign archived with its badges. Each works on its own game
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
    await expect(dialog).toBeVisible();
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

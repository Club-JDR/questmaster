/**
 * Who may do what, beyond "player or admin": a GM blocked from posting, a GM
 * in front of another GM's game, someone else's draft, and a member holding
 * two delegated capabilities ("moderation.manage" and "site.edit", not
 * "site.publish"). The volunteer is that GM and that member (qm/e2e.py,
 * grants made again by each seed). Pages it drafts are named `E2E Admin …`
 * and deleted by the seed.
 */
import { expect, expectAccessible, seed, test, type Page } from "./fixtures";

async function loaded(page: Page): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: "Chargement" })).toHaveCount(0);
}

test.describe("someone else's draft", () => {
  test("does not exist for a visitor", async ({ page }) => {
    await page.goto(`/annonces/${seed().lifeGames.hiddenDraft.slug}/`);
    await expect(page.getByRole("heading", { level: 1, name: "Annonce introuvable" })).toBeVisible();
  });

  test.describe("as a player", () => {
    test.use({ loggedIn: true });

    test("does not exist either", async ({ page }) => {
      await page.goto(`/annonces/${seed().lifeGames.hiddenDraft.slug}/`);
      await expect(page.getByRole("heading", { level: 1, name: "Annonce introuvable" })).toBeVisible();
    });
  });

  test.describe("as its GM", () => {
    test.use({ asGm: true });

    test("is theirs to read", async ({ page }) => {
      const { hiddenDraft } = seed().lifeGames;
      await page.goto(`/annonces/${hiddenDraft.slug}/`);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(hiddenDraft.name);
      await expect(page.getByText("Brouillon", { exact: true }).first()).toBeVisible();
    });
  });
});

test.describe("the volunteer", () => {
  test.use({ asVolunteer: true });

  test("is told a GM blocked from posting cannot post", async ({ page }) => {
    await page.goto("/annonce/");
    await expect(page.getByRole("alert")).toContainText(
      "Vous n'êtes pas autorisé·e à poster des annonces.",
    );
    await expect(page.getByLabel("Nom de l'annonce")).toHaveCount(0);
  });

  test("cannot manage another GM's game, nor see their draft", async ({ page }) => {
    const { gmGame, lifeGames } = seed();
    await page.goto(`/annonces/${gmGame.slug}/`);
    await loaded(page);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(gmGame.name);
    await expect(page.getByRole("button", { name: "Gérer l'annonce" })).toHaveCount(0);
    await expect(page.getByRole("switch", { name: "Édition" })).toHaveCount(0);

    await page.goto(`/annonces/${gmGame.slug}/editer/`);
    await expect(page.getByRole("alert")).toContainText(
      "Seul·e le·a MJ de cette annonce ou un·e administrateur·rice peut la modifier.",
    );
    await expect(page.getByLabel("Nom de l'annonce")).toHaveCount(0);
    await page.goto(`/annonces/${gmGame.slug}/?edition=1`);
    await loaded(page);
    await expect(page.locator(".CodeMirror")).toHaveCount(0);

    await page.goto(`/annonces/${lifeGames.hiddenDraft.slug}/`);
    await expect(page.getByRole("heading", { level: 1, name: "Annonce introuvable" })).toBeVisible();
  });

  test("sees only the admin sections of their capabilities", async ({ page }) => {
    await page.goto("/admin/");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("QuestMaster Admin");
    const sidebar = page.getByRole("navigation", { name: "Administration" });
    await expect(sidebar.getByRole("link", { name: "Modération" })).toBeVisible();
    await expect(sidebar.getByRole("link", { name: "Pages", exact: true })).toBeVisible();
    for (const hidden of ["Annonces", "Systèmes", "Utilisateurs", "Permissions", "Paramètres"]) {
      await expect(sidebar.getByRole("link", { name: hidden, exact: true })).toHaveCount(0);
    }
    await expectAccessible(page);

    await sidebar.getByRole("link", { name: "Modération" }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Modération");
    await loaded(page);
    await expect(page.getByRole("alert")).toHaveCount(0);

    // The page's « Aide » leads to its article of the admins' guide, which a delegate reads.
    await page.locator("main").getByRole("link", { name: "Aide", exact: true }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Comment enregistrer une infraction ?");

    for (const path of ["/admin/systems/", "/admin/users/", "/admin/permissions/"]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 }), path).toHaveText("Cette porte est scellée");
      await expect(page.locator("main"), path).toContainText("n'est pas ouverte à votre compte");
      await expect(page.getByRole("table")).toHaveCount(0);
    }
  });

  test("drafts a site page, and may not publish it", async ({ page }) => {
    const title = `E2E Admin Page ${Date.now().toString(36)}`;
    await page.goto("/admin/site/pages/new");
    await loaded(page);
    const statusField = page.getByLabel("Statut");
    await expect(statusField).toBeDisabled();
    await expect(page.getByText("La publication est réservée aux personnes ayant le droit")).toBeVisible();

    await page.locator("#title").fill(title);
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Page créée.")).toBeVisible();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
    await expect(page.getByLabel("Statut")).toHaveValue("draft");
    await expect(page.getByRole("link", { name: /Aperçu sur le site/ })).toBeVisible();
    await expect(page.getByRole("link", { name: /Voir en ligne/ })).toHaveCount(0);
    await expectAccessible(page);
  });
});

/**
 * The game form and the preferences on the Vue front, as the GM: create a
 * draft then edit it, the past-date confirmation, "One-shot ponctuel"'s
 * starting values, the preferences prefilling a new game; a player is refused.
 * The games it creates are named `E2E Annonce …` and the GM's preferences are
 * reset by each seed (`qm/e2e.py`). Every state is checked against WCAG 2.2 AA
 * in both themes.
 */
import { expect, expectAccessible, pickSystem, seed, test, useTheme, type Page } from "./fixtures";

async function loaded(page: Page): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: "Chargement" })).toHaveCount(0);
}

/** Type into a Markdown editor (CodeMirror), by its label. */
async function typeMarkdown(page: Page, label: string, text: string): Promise<void> {
  await page.getByText(label, { exact: true }).click();
  await page.keyboard.press("Control+A");
  await page.keyboard.type(text);
}

/** Leave for another page of the app, from the header's menu. */
async function goToStats(page: Page): Promise<void> {
  await page.locator("#infoMenu").click();
  await page.locator("#statsLink").click();
}

function uniqueName(): string {
  return `E2E Annonce ${Date.now().toString(36)}${Math.floor(Math.random() * 1000)}`;
}

/** No violation in either theme, an open dialog included: a reload would close it. */
async function accessibleInBothThemes(page: Page): Promise<void> {
  await page.evaluate(() => scrollTo({ top: 0, behavior: "instant" }));
  for (const theme of ["dark", "light"]) {
    await page.evaluate((value) => (document.documentElement.dataset.theme = value), theme);
    await expectAccessible(page);
  }
}

test.describe("as a GM", () => {
  test.use({ asGm: true });

  test("creates a draft, then edits it", { tag: "@smoke" }, async ({ page }) => {
    const { system } = seed();
    const name = uniqueName();
    await page.goto("/annonce/");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Nouvelle annonce");
    await loaded(page);

    await page.getByLabel("Nom de l'annonce").fill(name);
    await pickSystem(page, system.name);
    await typeMarkdown(page, "Description du scénario", "Une enquête dans la brume.");
    await page.getByRole("button", { name: "Brouillon" }).click();

    await expect(page.getByRole("heading", { level: 1 })).toHaveText(name);
    await expect(page.getByText(`Annonce ${name} enregistrée.`)).toBeVisible();

    await page.getByRole("link", { name: "Éditer", exact: true }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Éditer l'annonce");
    await loaded(page);
    await expect(page.getByLabel("Nom de l'annonce")).toHaveValue(name);
    await page.getByLabel("Thèmes").fill("brume, folie");
    await page.getByRole("button", { name: "Enregistrer les modifications" }).click();

    await expect(page.getByRole("heading", { level: 1 })).toHaveText(name);
    await expect(page.getByText("Annonce modifiée.")).toBeVisible();
  });

  test("asks before losing what was typed", async ({ page }) => {
    await page.goto("/annonce/");
    await loaded(page);
    await expect(page.locator(".CodeMirror").first()).toBeVisible();
    await typeMarkdown(page, "Description du scénario", "Une enquête dans la brume.");

    await goToStats(page);
    const dialog = page.getByRole("dialog", { name: "Modifications non enregistrées" });
    await expect(dialog).toBeVisible();
    await expectAccessible(page);
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(page).toHaveURL("/annonce/");
    await expect(page.locator(".CodeMirror").first()).toContainText("Une enquête dans la brume.");

    // The logo is a full page load: the browser asks.
    const native = page.waitForEvent("dialog");
    const brand = page.getByRole("banner").getByRole("link", { name: "QuestMaster" });
    await Promise.all([
      native.then(async (asked) => {
        expect(asked.type()).toBe("beforeunload");
        await asked.dismiss();
      }),
      brand.click({ noWaitAfter: true }),
    ]);
    await expect(page).toHaveURL("/annonce/");

    await goToStats(page);
    await dialog.getByRole("button", { name: "Quitter sans enregistrer" }).click();
    await expect(page).toHaveURL("/stats/");
    await expect(page.getByRole("heading", { level: 1, name: "Statistiques" })).toBeFocused();
  });

  test("offers what was typed before the page closed", async ({ page }) => {
    const name = uniqueName();
    const offer = page.getByRole("region", { name: "Saisie non enregistrée" });
    page.on("dialog", (dialog) => void dialog.accept()); // the browser's "leave?"
    await page.goto("/annonce/");
    await loaded(page);
    await expect(page.locator(".CodeMirror").first()).toBeVisible();
    await page.getByLabel("Nom de l'annonce").fill(name);
    await typeMarkdown(page, "Description du scénario", "Une enquête dans la brume.");
    await page.reload();

    await loaded(page);
    await expect(offer).toContainText(name);
    for (const theme of ["dark", "light"]) {
      await page.evaluate((value) => (document.documentElement.dataset.theme = value), theme);
      await expectAccessible(page);
    }
    await offer.getByRole("button", { name: "Reprendre" }).click();
    await expect(page.getByLabel("Nom de l'annonce")).toHaveValue(name);
    await expect(page.getByLabel("Nom de l'annonce")).toBeFocused();
    await expect(page.locator(".CodeMirror").first()).toContainText("Une enquête dans la brume.");

    // Given up: not offered again.
    await goToStats(page);
    await page.getByRole("button", { name: "Quitter sans enregistrer" }).click();
    await expect(page).toHaveURL("/stats/");
    await page.goto("/annonce/");
    await loaded(page);
    await expect(offer).toHaveCount(0);
  });

  test("leaves an untouched form without asking", async ({ page }) => {
    const { gmGame } = seed();
    await page.goto(`/annonces/${gmGame.slug}/editer/`);
    await loaded(page);
    await expect(page.locator(".CodeMirror").first()).toBeVisible();
    await goToStats(page);
    await expect(page).toHaveURL("/stats/");
  });

  test("refuses an empty description", async ({ page }) => {
    const { system } = seed();
    await page.goto("/annonce/");
    await loaded(page);
    await page.getByLabel("Nom de l'annonce").fill(uniqueName());
    await pickSystem(page, system.name);
    await page.getByRole("button", { name: "Brouillon" }).click();

    await expect(page.getByText("Ce champ est requis.")).toBeVisible();
    await expect(page).toHaveURL("/annonce/");
  });

  for (const theme of ["light", "dark"] as const) {
    test(`form and past-date dialog are accessible (${theme} theme)`, async ({ page }) => {
      await useTheme(page, theme);
      const { system } = seed();
      await page.goto("/annonce/");
      await loaded(page);
      await expect(page.locator(".CodeMirror").first()).toBeVisible();
      await expectAccessible(page);

      await page.getByLabel("Nom de l'annonce").fill(uniqueName());
      await pickSystem(page, system.name);
      await typeMarkdown(page, "Description du scénario", "Déjà jouée.");
      await page.getByLabel("Date", { exact: true }).fill("2020-01-01T20:30");
      await page.getByRole("button", { name: "Publier sur Discord" }).click();

      const dialog = page.getByRole("dialog", { name: "Date dans le passé" });
      await expect(dialog).toBeVisible();
      await expectAccessible(page);
      await dialog.getByRole("button", { name: "Modifier la date" }).click();
      await expect(dialog).toBeHidden();
      await expect(page.getByLabel("Date", { exact: true })).toBeFocused();
    });
  }

  for (const theme of ["light", "dark"] as const) {
    test(`limits the applicants of a game on selection (${theme})`, async ({ page }) => {
      const name = uniqueName();
      await useTheme(page, theme);
      await page.goto("/annonce/");
      await loaded(page);
      await page.getByLabel("Nom de l'annonce").fill(name);
      await pickSystem(page, seed().system.name);
      await typeMarkdown(page, "Description du scénario", "Beaucoup de monde.");

      const limit = page.getByLabel("Candidatures max. (facultatif)");
      await expect(limit).toBeHidden();
      await page.getByRole("checkbox", { name: "Sur sélection" }).check();
      await limit.fill("20");
      await expectAccessible(page);
      await page.getByRole("button", { name: "Brouillon" }).click();

      await expect(page.getByRole("heading", { level: 1 })).toHaveText(name);
      await expect(page.getByText("20 candidatures max.")).toBeVisible();
      await expectAccessible(page);
    });
  }

  test("branches its campaign into a one-shot on selection", async ({ page }) => {
    const { gmGame } = seed();
    await page.goto(`/annonces/${gmGame.slug}/brancher/`);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(
      `One-shot ponctuel pour « ${gmGame.name} »`,
    );
    await loaded(page);
    await expect(page.getByRole("radio", { name: "One Shot" })).toBeChecked();
    await expect(page.getByRole("checkbox", { name: "Sur sélection" })).toBeChecked();
    await expect(page.getByLabel("Nom de l'annonce")).toHaveValue("");
    await expect(page.getByRole("button", { name: "Créer le one-shot" })).toBeVisible();
  });

  test("saves preferences that prefill a new game", async ({ page }) => {
    await page.goto("/profil/");
    await page.getByRole("navigation", { name: "Sections du profil" }).getByRole("link", { name: "Mes annonces par défaut" }).click();
    await expect(page).toHaveURL(/onglet=annonces/);
    await loaded(page);
    await expectAccessible(page);
    await page.getByLabel("Nombre de joueur·euses").fill("6");
    await page.getByRole("button", { name: "Enregistrer mes annonces par défaut" }).click();
    await expect(page.getByText("Annonces par défaut mises à jour.")).toBeVisible();

    await page.goto("/annonce/");
    await loaded(page);
    await expect(page.getByLabel("Nombre de joueurs")).toHaveValue("6");
  });

  test("their own settings are accessible in the dark theme", async ({ page }) => {
    await useTheme(page, "dark");
    await page.goto("/profil/?onglet=recherches");
    await expect(page.getByRole("heading", { name: "Mes recherches" })).toBeVisible();
    await loaded(page);
    await expectAccessible(page);
    // The old address.
    await page.goto("/preferences/?onglet=annonces");
    await expect(page).toHaveURL("/profil/?onglet=annonces");
    await loaded(page);
    await expect(page.locator(".CodeMirror").first()).toBeVisible();
    await expectAccessible(page);
  });

  test("gives their age bracket, gender and experience on their profile, shown only if they say so", async ({ page }) => {
    await page.goto("/profil/");
    await loaded(page);
    await page.getByRole("button", { name: "Modifier mes infos" }).click();
    const dialog = page.getByRole("dialog", { name: "Mes infos" });
    await dialog.getByLabel("Tranche d'âge", { exact: true }).selectOption({ label: "25-34 ans" });
    await dialog.getByLabel("Genre", { exact: true }).selectOption({ label: "Femme" });
    const experience = dialog.getByRole("slider", { name: "Expérience en JDR" });
    await experience.focus();
    for (let level = 0; level < 4; level++) await page.keyboard.press("ArrowRight");
    await expect(experience).toHaveAttribute("aria-valuetext", "Expérimenté·e");
    await dialog.getByLabel("Afficher mon expérience sur mon profil").check();
    await accessibleInBothThemes(page);
    await dialog.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Infos mises à jour.")).toBeVisible();
    const facts = page.getByRole("list", { name: "Rôles" });
    await expect(facts).toContainText("25-34 ans(non affiché aux membres)");
    await expect(facts).toContainText("Femme(non affiché aux membres)");
    await expect(facts.getByRole("listitem").filter({ hasText: "JDR : Expérimenté·e" })).not.toContainText("non affiché");
    await accessibleInBothThemes(page);
  });
});

test.describe("as a player", () => {
  test.use({ loggedIn: true });

  test("is told the form is for GMs", async ({ page }) => {
    await page.goto("/annonce/");
    await expect(page.getByRole("alert")).toContainText("Vous devez être MJ pour poster une annonce.");
  });

  test("saves what they like to play on their profile, then finds the games that fit", async ({ page }) => {
    // The old address of the form.
    await page.goto("/preferences/?onglet=envies");
    await expect(page).toHaveURL("/profil/?onglet=envies");
    await loaded(page);
    await expect(page.getByRole("link", { name: "Mes annonces par défaut" })).toHaveCount(0);
    await page.getByRole("button", { name: "Modifier mes envies de jeu" }).click();
    await page.getByRole("button", { name: "Ajouter un créneau le samedi" }).click();
    await expect(page.getByLabel("Samedi, créneau 1 : à partir de")).toHaveValue("20:00");
    await accessibleInBothThemes(page);
    await page.getByRole("button", { name: "Enregistrer mes envies de jeu" }).click();
    await expect(page.getByText("Envies de jeu mises à jour.")).toBeVisible();
    await expect(page.getByText("Samedi · 20h00 – 00h00")).toBeVisible();

    await page.goto("/annonces/");
    await loaded(page);
    await page.getByRole("button", { name: "Dans mes dispos" }).click();
    await expect(page).toHaveURL(/fit=availability/);
    await page.getByText("Selon vos préférences").getByRole("link", { name: "votre profil" }).click();
    await page.getByRole("button", { name: "Modifier mes envies de jeu" }).click();
    await page.getByRole("button", { name: "Retirer le créneau 1 du samedi" }).click();
    await page.getByRole("button", { name: "Enregistrer mes envies de jeu" }).click();
    await expect(page.getByText("Envies de jeu mises à jour.")).toBeVisible();
  });
});

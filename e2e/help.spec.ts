/**
 * The help centre (`/aide/`) on the Vue front: public, a question searched in the
 * guide copied at the back's start, an article and its « Cette réponse vous
 * a-t-elle aidé ? ». Checked against WCAG 2.2 AA in both themes.
 */
import { expect, expectAccessible, test, useTheme } from "./fixtures";

test("an anonymous visitor finds an answer and says it helped", async ({
  page,
}) => {
  await page.goto("/");
  await page.locator("#helpMenu").click();
  await page.getByRole("link", { name: "Centre d'aide" }).click();
  await expect(page).toHaveURL("/aide/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

  await page.getByRole("searchbox").fill("calendrier des sessions");
  await expect(page).toHaveURL(/q=calendrier/);
  await page
    .getByRole("link", { name: "Où voir toutes les sessions prévues ?" })
    .first()
    .click();
  await expect(page).toHaveURL("/aide/calendrier/");
  await expect(
    page.getByRole("heading", {
      level: 1,
      name: "Où voir toutes les sessions prévues ?",
    }),
  ).toBeVisible();
  await expectAccessible(page);

  await page.getByRole("button", { name: "Oui" }).click();
  await expect(page.getByRole("button", { name: "Oui" })).toHaveCount(0);
});

test("a question answered by the rules leads to the article on their page", async ({ page }) => {
  await page.goto("/aide/?q=gratuit%C3%A9%20des%20parties");
  const result = page.getByRole("link", { name: /^Article \d+ – Gratuité des parties$/ });
  await expect(result).toBeVisible();
  await expect(page.getByText("Règlement ·").first()).toBeVisible();
  await result.click();
  await expect(page).toHaveURL(/\/reglement\/#article-\d+$/);
});

for (const theme of ["light", "dark"] as const) {
  test(`the help centre passes WCAG 2.2 AA (${theme})`, async ({ page }) => {
    await useTheme(page, theme);
    for (const path of [
      "/aide/",
      "/aide/?q=inscription",
      "/aide/s-inscrire/",
      "/aide/nothing-here/",
    ]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expectAccessible(page);
    }
  });
}

test("a visitor reads the FAQ and the GMs' guide, never the admins'", async ({ page }) => {
  await page.goto("/aide/");
  const guides = page.getByRole("navigation", { name: "Guides" });
  await expect(guides.getByRole("link")).toHaveText(["FAQ", "Guide des MJ"]);
  await guides.getByRole("link", { name: "Guide des MJ" }).click();
  await expect(page).toHaveURL("/aide/?guide=mj");
  await expect(page.getByRole("link", { name: "Comment ajouter ou retirer un·e joueur·euse ?" })).toBeVisible();
  await page.goto("/aide/admin-todo/");
  await expect(page.getByRole("heading", { level: 1, name: "Comment fonctionne la todo des admins ?" })).toHaveCount(0);
  await page.goto("/aide/admin-prise-en-main/");
  await expect(page.getByRole("heading", { level: 1, name: "Par où commencer quand on est admin ?" })).toHaveCount(0);
});

test.describe("as an admin", () => {
  test.use({ asAdmin: true });

  test("the admins' guide is a tab of its own, in the dark theme", async ({ page }) => {
    await useTheme(page, "dark");
    await page.goto("/aide/");
    await page.getByRole("navigation", { name: "Guides" }).getByRole("link", { name: "Guide des admins" }).click();
    await expect(page).toHaveURL("/aide/?guide=admin");
    await page.getByRole("link", { name: "Comment fonctionne la todo des admins ?" }).click();
    await expect(page.getByRole("link", { name: "Guide des admins" })).toBeVisible();
    await expectAccessible(page);
  });

  test("the admins' guide starts with where to begin, whose links start the pages' tours", async ({ page }) => {
    await page.goto("/aide/?guide=admin");
    await page.getByRole("link", { name: "Par où commencer quand on est admin ?" }).first().click();
    await expect(page.getByRole("heading", { level: 1, name: "Par où commencer quand on est admin ?" })).toBeVisible();
    await expectAccessible(page);
    await page.locator("main").getByRole("link", { name: "À faire", exact: true }).click();
    await expect(page).toHaveURL("/admin/todo/?visite=1");
    await expect(page.getByRole("dialog")).toContainText("Étape 1 sur");
  });
});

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

/**
 * The club's rules on the Vue front: public at `/reglement/` and `/reglement/mj/`, reached from
 * the « Aide » menu; their admin page, which edits the draft. Checked against WCAG 2.2 AA in
 * both themes.
 */
import { expect, expectAccessible, test, useTheme } from "./fixtures";

test("an anonymous visitor reads the rules from the Aide menu", async ({
  page,
}) => {
  await page.goto("/");
  await page.locator("#helpMenu").click();
  await page.getByRole("link", { name: "Règlement" }).click();
  await expect(page).toHaveURL("/reglement/");
  await expect(
    page.getByRole("heading", { level: 1, name: "Règlement du Club JDR" }),
  ).toBeVisible();
  await expect(
    page.getByText(/Version \d+, en vigueur depuis le/),
  ).toBeVisible();
  await page.getByRole("link", { name: "Règlement des MJ" }).click();
  await expect(page).toHaveURL("/reglement/mj/");
  await expect(
    page.getByRole("heading", { level: 1, name: "Règlement des MJ" }),
  ).toBeVisible();
});

test("a command written in an article leads to its help, opened", async ({ page }) => {
  await page.goto("/reglement/");
  const command = page.locator("a.command-link", { hasText: "/signaler" }).first();
  await expect(command).toHaveAttribute("data-tip", "Aide de la commande /signaler");
  await command.click();
  await expect(page).toHaveURL("/aide/commandes-discord/#commande-signaler");
  await expect(page.locator("#commande-signaler")).toHaveAttribute("open", "");
});

for (const theme of ["light", "dark"] as const) {
  test(`the rules pass WCAG 2.2 AA (${theme})`, async ({ page }) => {
    await useTheme(page, theme);
    for (const path of ["/reglement/", "/reglement/mj/"]) {
      await page.goto(path);
      await expect(
        page.getByRole("heading", { level: 2, name: "Sommaire" }),
      ).toBeVisible();
      await expectAccessible(page);
    }
  });
}

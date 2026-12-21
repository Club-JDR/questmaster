/**
 * The club's rules on the Vue front: public at `/reglement/` and `/reglement/mj/`, reached from
 * the « Aide » menu; their admin page, which edits the draft. Checked against WCAG 2.2 AA in
 * both themes.
 */
import { expect, expectAccessible, seed, test, useTheme, type Page } from "./fixtures";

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
      // The sanctions tables, folded under their articles, are checked open.
      await page.locator("details").evaluateAll((all) => all.forEach((d) => ((d as HTMLDetailsElement).open = true)));
      await expectAccessible(page);
    }
  });
}

/** No WCAG 2.2 AA violation in either theme, as the page is now. */
async function accessibleInBothThemes(page: Page): Promise<void> {
  for (const theme of ["dark", "light"]) {
    await page.evaluate((value) => (document.documentElement.dataset.theme = value), theme);
    await expectAccessible(page);
  }
}

test.describe("a member who has still to accept the rules", () => {
  test.use({ loggedIn: true });

  test("is asked before signing up, and accepts them on their page", async ({ page }) => {
    // The seeded player accepted them: their session says otherwise.
    await page.route("**/api/v1/users/me/", async (route) => {
      const response = await route.fetch();
      await route.fulfill({ response, json: { ...(await response.json()), rules_to_accept: ["general"] } });
    });
    const { gmGame } = seed();
    await page.goto(`/annonces/${gmGame.slug}/`);
    const signUp = page.locator("#signup-btn");
    await expect(signUp).toBeEnabled({ timeout: 15_000 });
    await signUp.click();
    const dialog = page.getByRole("dialog", { name: "Règlement du Club JDR" });
    await expect(dialog).toContainText("Avant de vous inscrire à une partie");
    await accessibleInBothThemes(page);
    await dialog.getByRole("button", { name: "Annuler" }).click();
    await expect(dialog).toBeHidden();

    await page.goto("/reglement/");
    await expect(page.getByText("Vous n'avez pas encore accepté ce règlement.")).toBeVisible();
    await accessibleInBothThemes(page);
    await page.getByRole("button", { name: "J'accepte ce règlement" }).click();
    await expect(page.getByRole("status").filter({ hasText: "C'est noté" })).toBeVisible();
  });
});

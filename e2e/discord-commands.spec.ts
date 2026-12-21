/**
 * The Discord commands help (`/aide/commandes-discord/`) on the Vue front:
 * public, reached from the "Aide" menu, each command unfolding into its use and
 * its examples, the commands of the reader's role alone. Checked against WCAG 2.2 AA in both
 * themes.
 */
import { expect, expectAccessible, test, useTheme } from "./fixtures";

test("an anonymous visitor reaches the help from the Aide menu and unfolds a command", async ({
  page,
}) => {
  await page.goto("/");
  await page.locator("#helpMenu").click();
  await page.getByRole("link", { name: "Commandes Discord" }).click();
  await expect(page).toHaveURL("/aide/commandes-discord/");
  await expect(page).toHaveTitle("QuestMaster - Commandes Discord");
  await expect(page.getByRole("heading", { level: 1, name: "Commandes Discord" })).toBeVisible();

  const command = page.locator('[data-command="badges"]');
  const example = command.getByText("/badges membre: @Loulou");
  await expect(example).toBeHidden();
  await command.getByText("Affiche les badges d'un membre").click();
  await expect(example).toBeVisible();
  await expect(page.locator('[data-command="ajouter-session"]')).toHaveCount(0);
  await expect(page.locator('[data-command="avertir"]')).toHaveCount(0);
  await expectAccessible(page);
});

test.describe("as an admin", () => {
  test.use({ asAdmin: true });

  test("every command shows, and passes the accessibility checks in the dark theme", async ({ page }) => {
    await useTheme(page, "dark");
    await page.goto("/aide/commandes-discord/");
    await page.locator('[data-command="ajouter-session"]').getByText("Ajoute une session de jeu.").click();
    await page.locator('[data-command="avertir"]').getByText("Enregistre une infraction").click();
    await expectAccessible(page);
  });
});

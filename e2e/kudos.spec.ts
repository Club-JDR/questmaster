/**
 * Kudos ("Remerciements"): the player thanks the GM of a game they played
 * together (`lifeGames.thanked`, one session past), from the game page to the
 * GM's profile; the GM gets it as a toast on their next page, dismisses it, and
 * hides the message from their profile. Its own project, after the others: the
 * GM's toast would cover what their scenarios click. The seed deletes the kudos.
 */
import { expect, expectAccessible, inBrowserOf, seed, test, type Page } from "./fixtures";

async function loaded(page: Page): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: "Chargement" })).toHaveCount(0);
}

async function status(page: Page, text: string): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: text })).toBeVisible();
}

const MESSAGE = "Merci pour cette campagne, la scène du phare était incroyable !";

test.describe("a player thanking their GM", () => {
  test.use({ loggedIn: true });

  test("leaves a thumbs-up the GM sees once, then hides", async ({ page, browser }) => {
    const { gm, player, lifeGames } = seed();
    const game = lifeGames.thanked;

    // From the game page, the GM's name opens their profile.
    await page.goto(`/annonces/${game.slug}/`);
    await loaded(page);
    await page.getByRole("link", { name: `MJ : ${gm.name}` }).click();
    await expect(page).toHaveURL(`/membres/${gm.id}/`);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(gm.name);
    // This game and others of the seed.
    await expect(page.getByText(/Vous avez joué ensemble : \d+ annonces?,\s+\d+ sessions?\./)).toBeVisible();

    await page.getByRole("button", { name: "Laisser un pouce" }).click();
    const dialog = page.getByRole("dialog", { name: `Laisser un pouce à ${gm.name}` });
    await dialog.getByLabel("Pour quelle partie ?").selectOption({ label: game.name });
    await dialog.getByLabel(/Message/).fill(MESSAGE);
    await expectAccessible(page);
    await dialog.getByRole("button", { name: "Envoyer le pouce" }).click();

    await status(page, `Pouce envoyé à ${gm.name}. Merci !`);
    await expect(page.getByText(`Pouce laissé pour ${game.name}`)).toBeVisible();
    await page.getByRole("navigation", { name: "Sections du profil" }).getByRole("link", { name: /Remerciements/ }).click();
    const board = page.getByRole("region", { name: "Remerciements" });
    await expect(board.getByRole("listitem").filter({ hasText: player.name })).toContainText(MESSAGE);

    await inBrowserOf(browser, "gm", async (gmPage) => {
      // The toast, on whatever page comes next, until dismissed.
      await gmPage.goto("/stats/");
      const toasts = gmPage.getByRole("region", { name: "Remerciements reçus" });
      await expect(toasts).toContainText(`Message de ${player.name}`);
      await expect(toasts).toContainText(MESSAGE);
      await expectAccessible(gmPage);
      await toasts.getByRole("button", { name: `Fermer le message de ${player.name}` }).click();
      await expect(toasts).toHaveCount(0);
      await gmPage.goto("/");
      await loaded(gmPage);
      await expect(gmPage.getByRole("region", { name: "Remerciements reçus" })).toHaveCount(0);

      // Hidden from the GM's profile: still listed to them, the message gone for others.
      await gmPage.goto("/profil/?onglet=remerciements");
      await loaded(gmPage);
      await gmPage.getByRole("button", { name: `Masquer le message de ${player.name}` }).click();
      await status(gmPage, "Message masqué de votre profil.");
      await expect(gmPage.getByRole("button", { name: `Afficher le message de ${player.name}` })).toBeVisible();
    });

    await page.reload();
    await loaded(page);
    await expect(board.getByRole("listitem").filter({ hasText: player.name })).toHaveCount(0);
  });
});

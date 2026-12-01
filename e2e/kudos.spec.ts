/**
 * Kudos ("Remerciements"): the player thanks the GM of a game they played
 * together (`lifeGames.thanked`, one session past), from the game page to the
 * GM's profile. Kudos are private: the player sees the GM's count only; the GM
 * gets a toast on their next page, dismisses it, and reads the kudos on their
 * own profile, by game; the player rewrites theirs from the sent ones. Its own
 * project, after the others: the GM's toast would cover what their scenarios
 * click. The seed deletes the kudos.
 */
import { expect, expectAccessible, inBrowserOf, seed, test, type Page } from "./fixtures";

async function loaded(page: Page): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: "Chargement" })).toHaveCount(0);
}

async function status(page: Page, text: string): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: text })).toBeVisible();
}

/** Type into the message's Markdown editor (CodeMirror), replacing its text. */
async function typeMarkdown(page: Page, dialog: ReturnType<Page["getByRole"]>, text: string): Promise<void> {
  await dialog.locator(".CodeMirror").click();
  await page.keyboard.press("Control+A");
  await page.keyboard.type(text);
}

const MESSAGE = "Merci pour cette campagne, la scène du phare était incroyable !";
const REWRITTEN = "Merci pour cette campagne, et pour le phare !";

test.describe("a player thanking their GM", () => {
  test.use({ loggedIn: true });

  test("leaves a private thumbs-up the GM reads, then rewrites it", async ({ page, browser }) => {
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
    await typeMarkdown(page, dialog, MESSAGE);
    await expectAccessible(page);
    await dialog.getByRole("button", { name: "Envoyer le pouce" }).click();

    await status(page, `Pouce envoyé à ${gm.name}. Merci !`);
    await expect(page.getByText(`Pouce laissé pour ${game.name}`)).toBeVisible();
    // Private: the count only, never the message.
    await page.getByRole("navigation", { name: "Sections du profil" }).getByRole("link", { name: /Remerciements/ }).click();
    const board = page.getByRole("region", { name: "Remerciements" });
    await expect(board).toContainText(`seul·e ${gm.name} peut les lire`);
    await expect(board).not.toContainText(MESSAGE);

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

      // On their own profile, the received kudos, by game.
      await gmPage.goto("/profil/?onglet=remerciements");
      await loaded(gmPage);
      const received = gmPage.getByRole("region", { name: "Remerciements" });
      await expect(received.getByRole("listitem").filter({ hasText: player.name })).toContainText(MESSAGE);
      await received.getByLabel("Trier").selectOption({ label: "Par annonce" });
      await expect(received.getByRole("heading", { level: 3, name: game.name })).toBeVisible();
      await expectAccessible(gmPage);
    });

    // The player rewrites it from the kudos they sent.
    await page.goto("/profil/?onglet=remerciements&liste=envoyes");
    await loaded(page);
    await expect(page.getByRole("link", { name: "Envoyés" })).toHaveAttribute("aria-current", "page");
    await page.getByRole("button", { name: `Modifier le pouce laissé à ${gm.name} pour ${game.name}` }).click();
    const rewrite = page.getByRole("dialog", { name: "Modifier mon pouce" });
    await expect(rewrite).toContainText("Le message d'origine reste conservé pour la modération.");
    await typeMarkdown(page, rewrite, REWRITTEN);
    await rewrite.getByRole("button", { name: "Enregistrer" }).click();
    await status(page, "Pouce modifié.");
    const sent = page.getByRole("region", { name: "Remerciements" });
    await expect(sent.getByRole("listitem").filter({ hasText: gm.name })).toContainText(REWRITTEN);
    await expectAccessible(page);
  });
});

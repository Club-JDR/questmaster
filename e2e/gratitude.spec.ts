/**
 * Gratitude letters: an admin opens a campaign, the player writes the GM an
 * anonymous letter with a GIF from its page (the band under the header leads
 * there), the admin approves it, closes writing and delivers; the GM gets it
 * as a toast and reads it on their profile, under the campaign's band. Its own
 * project, after the kudos one: the GM's toast would cover what it checks. The
 * seed deletes the « E2E » campaigns.
 */
import { expect, expectAccessible, inBrowserOf, seed, test, type Page, useTheme } from "./fixtures";

const NAME = "E2E Lettres de gratitude";
const LETTER = "Merci pour cette année de jeu !";
const GIF = "https://media.giphy.com/media/e2e/giphy.gif";

/** A `datetime-local` value, in the club's time zone, `days` from now. */
function parisInput(days: number): string {
  const when = new Date(Date.now() + days * 86_400_000);
  return when.toLocaleString("sv-SE", { timeZone: "Europe/Paris" }).slice(0, 16).replace(" ", "T");
}

async function loaded(page: Page): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: "Chargement" })).toHaveCount(0);
}

/** Type into a Markdown editor (CodeMirror) of a part of the page. */
async function typeMarkdown(page: Page, scope: ReturnType<Page["locator"]>, text: string): Promise<void> {
  await scope.locator(".CodeMirror").click();
  await page.keyboard.press("Control+A");
  await page.keyboard.type(text);
}

test.describe("a gratitude campaign", () => {
  test.use({ asAdmin: true });

  test("is written to, moderated, delivered and read", async ({ page, browser }) => {
    const { gm } = seed();

    // The admin opens it from the admin section.
    await page.goto("/admin/gratitude/new");
    await loaded(page);
    await page.getByRole("button", { name: "Saint-Valentin (une seule lettre)" }).click();
    await page.getByLabel("Nom", { exact: true }).fill(NAME);
    await page.getByLabel("Ouverture de l'écriture", { exact: true }).fill(parisInput(-1));
    await page.getByLabel("Fin de l'écriture", { exact: true }).fill(parisInput(10));
    await page.getByLabel("Distribution", { exact: true }).fill(parisInput(11));
    await expectAccessible(page);
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page).toHaveURL("/admin/gratitude/");
    const row = page.getByRole("row").filter({ hasText: NAME });
    await expect(row).toContainText("Ouverte");
    await expectAccessible(page);
    const pageLink = await row.getByRole("link", { name: `Page de ${NAME}` }).getAttribute("href");

    await inBrowserOf(browser, "player", async (player) => {
      // The band under the header leads to the campaign's page.
      await player.goto("/stats/");
      const band = player.getByRole("region", { name: `Campagne en cours : ${NAME}` });
      await band.getByRole("link", { name: "Écrire une lettre" }).click();
      await expect(player).toHaveURL(pageLink!);
      await expect(player.getByRole("heading", { level: 1 })).toContainText(NAME);
      await expect(player.getByText("Une seule lettre, pour la personne de votre choix.")).toBeVisible();

      await player.getByRole("combobox", { name: "Pour qui ?" }).fill(gm.name);
      await player.getByRole("option", { name: new RegExp(gm.name) }).first().click();
      const form = player.getByRole("region", { name: "Écrire une lettre" });
      await typeMarkdown(player, form, `${LETTER}\n\n![danse](${GIF})`);
      await form.getByLabel(/Envoyer anonymement/).check();
      await expectAccessible(player);
      await player.getByRole("button", { name: "Enregistrer la lettre" }).click();

      const mine = player.getByRole("region", { name: /Mes lettres/ });
      await expect(mine).toContainText(LETTER);
      await expect(mine).toContainText("En attente de validation par les admins.");
      await expect(mine.locator(`img[src="${GIF}"]`)).toHaveCount(1);
      await expect(player.getByText("Vous avez écrit toutes les lettres que permet cette campagne.")).toBeVisible();
      await expectAccessible(player);
      // The band and the page in the other theme too.
      await useTheme(player, "dark");
      await player.reload();
      await loaded(player);
      await expect(player.getByRole("heading", { level: 1 })).toContainText(NAME);
      await expectAccessible(player);
    });

    // The admin approves it, closes writing, delivers.
    await row.getByRole("link", { name: `Lettres de ${NAME}` }).click();
    await loaded(page);
    await page.getByRole("button", { name: `Valider la lettre pour ${gm.name}` }).click();
    await expect(page.getByRole("alert").filter({ hasText: `Lettre pour ${gm.name} validée.` })).toBeVisible();
    await expectAccessible(page);
    const letters = page.url();
    await page.goto(letters.replace(/letters$/, "edit"));
    await loaded(page);
    await page.getByLabel("Fin de l'écriture", { exact: true }).fill(parisInput(-0.05));
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page).toHaveURL("/admin/gratitude/");
    await page.goto(letters);
    await loaded(page);
    await page.getByRole("button", { name: "Distribuer maintenant" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Distribuer" }).click();
    await expect(page.getByRole("alert").filter({ hasText: "Lettres distribuées." })).toBeVisible();

    await inBrowserOf(browser, "gm", async (gmPage) => {
      await gmPage.goto("/stats/");
      const toasts = gmPage.getByRole("region", { name: "Remerciements reçus" });
      await expect(toasts).toContainText("Une lettre anonyme");
      await expect(toasts).toContainText(NAME);
      await expectAccessible(gmPage);

      await gmPage.goto("/profil/?onglet=remerciements");
      await loaded(gmPage);
      const received = gmPage.getByRole("region", { name: "Lettres reçues" });
      await expect(received.getByRole("heading", { level: 3 })).toContainText(NAME);
      await expect(received).toContainText("Une personne anonyme");
      await expect(received).toContainText(LETTER);
      await expectAccessible(gmPage);
      await useTheme(gmPage, "dark");
      await gmPage.reload();
      await expect(received).toContainText(LETTER);
      await expectAccessible(gmPage);
    });
  });
});

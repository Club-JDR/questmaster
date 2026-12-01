/**
 * Joining the club (`/adherer/`) against the fake HelloAsso: closed with no season open, an
 * admin opens the season, a player goes through the five steps with a donation, pays on
 * HelloAsso's page and comes back a member with the season's role; a refund takes it back;
 * an admin corrects that member and adds one paid by cheque.
 * Serial: the season is shared state (the seed starts with none). WCAG 2.2 AA on each page.
 */
import { drain, rolesOf } from "./discord";
import { expect, expectAccessible, seed, test, useTheme } from "./fixtures";
import { intents, refund } from "./helloasso";

test.describe.configure({ mode: "serial" });
// The player's session; the admin's in the admin steps.
test.use({ loggedIn: true });

const SEASON = new Date().getFullYear();
const ROLE = `Adhérent·es ${SEASON}`;

for (const theme of ["light", "dark"] as const) {
  test(`reads the membership page, closed with no season open (${theme})`, async ({ page }) => {
    await useTheme(page, theme);
    await page.goto("/adherer/");
    await expect(page).toHaveTitle("QuestMaster - Adhérer au club");
    await expect(page.getByText("Les adhésions ne sont pas ouvertes en ce moment.")).toBeVisible();
    await expectAccessible(page);

    // HelloAsso's return naming no checkout of this member.
    await page.goto("/adherer/merci/?checkoutIntentId=1&code=succeeded");
    await expect(page.getByText("Ce paiement est introuvable.")).toBeVisible();
    await expectAccessible(page);
  });
}

test.describe("admin", () => {
  test.use({ asAdmin: true });

  test("opens the season, and the bot creates its role", async ({ page }) => {
    await page.goto("/admin/memberships/");
    await page.locator("#tier_season").fill(String(SEASON));
    await page.locator("#tier_price").fill("15");
    await page.getByRole("button", { name: "Ouvrir la saison" }).click();

    await expect(page.getByRole("button", { name: `Fermer les adhésions ${SEASON}` })).toBeVisible();
    const state = await drain();
    expect(state.roles.map((role) => role.name)).toContain(ROLE);
  });
});

test("joins with a donation, pays on HelloAsso and gets the role; a refund takes it back", async ({ page }) => {
  test.slow(); // five accessibility checks and two drains, which run the other scenarios' tasks too
  const { player } = seed();
  const next = page.getByRole("button", { name: "Continuer" });
  const heading = page.getByRole("heading", { level: 2 });
  await page.goto("/adherer/");

  await expect(heading).toContainText("Ce que donne l'adhésion");
  await expect(page.getByText(`${SEASON}, jusqu'au 31 décembre ${SEASON}`)).toBeVisible();
  await expectAccessible(page);
  await next.click();

  await expect(heading).toContainText("Les conditions");
  await page.getByRole("checkbox", { name: /règlement intérieur/ }).check();
  await expectAccessible(page);
  await next.click();

  await expect(heading).toContainText("Vos coordonnées");
  await page.getByLabel("Prénom").fill("Ada");
  await page.getByLabel("Nom", { exact: true }).fill("Lovelace");
  await page.getByLabel("Adresse e-mail").fill("ada@example.org");
  await next.click();

  await expect(heading).toContainText("Un don pour le club ?");
  await page.getByRole("radio", { name: /^5,00/ }).check();
  await expectAccessible(page);
  await next.click();

  await expect(heading).toContainText("Récapitulatif");
  await expect(page.getByText("Don au club")).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("button", { name: /Payer 20,00.€ sur HelloAsso/ }).click();

  // HelloAsso's page, then back on the return page, re-read from the API.
  await expect(page.getByRole("heading", { name: "Paiement HelloAsso (factice)" })).toBeVisible();
  await page.getByRole("button", { name: "Payer" }).click();
  await expect(page).toHaveURL(/\/adherer\/merci\/\?checkoutIntentId=/);
  await expect(page.getByText("Vous êtes adhérent·e cette saison. Merci !")).toBeVisible();
  await expectAccessible(page);

  // The newest: the fake keeps the intents of former runs.
  const [intentId, intent] = Object.entries(await intents()).at(-1)!;
  expect(intent.body.totalAmount).toBe(2000);
  expect(intent.body.containsDonation).toBe(true);
  expect(intent.body.payer).toEqual({ firstName: "Ada", lastName: "Lovelace", email: "ada@example.org" });
  let state = await drain();
  const role = state.roles.find((candidate) => candidate.name === ROLE)!;
  expect(rolesOf(state, player.id)).toContain(role.id);

  await page.goto("/adherer/");
  await expect(page.getByText(`Valable jusqu'au 31 décembre ${SEASON}.`)).toBeVisible();

  await refund(intentId, intent.body.metadata.membership_id);
  state = await drain();
  expect(rolesOf(state, player.id)).not.toContain(role.id);
  await page.reload();
  await expect(heading).toContainText("Ce que donne l'adhésion");
});

test.describe("admin", () => {
  test.use({ asAdmin: true });

  test("corrects the refunded member, adds one paid by cheque, then closes the season", async ({ page }) => {
    await page.goto("/admin/memberships/");
    await expect(page.getByRole("cell", { name: "Lovelace", exact: true })).toBeVisible();
    await expect(page.getByRole("cell", { name: "Remboursée", exact: true })).toBeVisible();
    await expectAccessible(page);

    await page.getByRole("button", { name: "Modifier l'adhésion de Ada Lovelace" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Adresse e-mail").fill("ada@new.example.org");
    await expectAccessible(page);
    await dialog.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByRole("cell", { name: "ada@new.example.org", exact: true })).toBeVisible();

    await page.getByRole("button", { name: "Ajouter un·e adhérent·e" }).click();
    await dialog.getByLabel("Prénom").fill("Grace");
    await dialog.getByLabel("Nom", { exact: true }).fill("Hopper");
    await dialog.getByLabel("Adresse e-mail").fill("grace@example.org");
    await dialog.getByLabel("Montant payé (€)").fill("15");
    await expectAccessible(page);
    await dialog.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText(`Adhésion ${SEASON} de Grace Hopper enregistrée.`)).toBeVisible();
    const row = page.getByRole("row").filter({ hasText: "Hopper" });
    await expect(row.getByRole("cell", { name: "Chèque", exact: true })).toBeVisible();
    await expect(row.getByRole("cell", { name: "Active", exact: true })).toBeVisible();

    await page.getByRole("button", { name: `Fermer les adhésions ${SEASON}` }).click();
    await expect(page.getByRole("button", { name: `Ouvrir les adhésions ${SEASON}` })).toBeVisible();
  });
});

/**
 * The admin on the Vue front: the dashboard and its sidebar, a system's
 * create → edit → delete, a VTT's (and one in use kept), an event's colour,
 * its renaming and its games, a badge's renaming and its life
 * (created, awarded, its quantity set, taken away, deleted), the games' audit
 * trail searched, the logs filtered, a Discord task retried and given up
 * on, a Discord category corrected and no longer tracked (creating and
 * recounting write to Discord: tests/api/test_admin_categories_live.py
 * runs them on the Discord test server), a capability granted and revoked,
 * a member found, renamed and marked inactive, warned (then the infraction
 * corrected and deleted), the site viewed as them,
 * a site page drafted, published, filed under no parent and deleted, a news
 * article previewed, published (read through the public API) and deleted, a
 * redirection added and removed, an image uploaded, described and deleted,
 * the raw games editor (a member refused as a player, the game saved
 * unchanged), a post channel added and removed (sending writes to Discord:
 * tests/api/test_admin_discord_messages_live.py runs it on the Discord test
 * server), the settings saved unchanged and a cache cleared (a changed setting would
 * reach the other suites), and a player refused. The rows it
 * creates are named `E2E Admin …` and deleted by each seed (`qm/e2e.py`).
 * Every page is checked against WCAG 2.2 AA in both themes.
 */
import { runJob } from "./discord";
import { expect, expectAccessible, seed, test, useTheme, type Page } from "./fixtures";

async function loaded(page: Page): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: "Chargement" })).toHaveCount(0);
}

function uniqueName(kind: string): string {
  return `E2E Admin ${kind} ${Date.now().toString(36)}${Math.floor(Math.random() * 1000)}`;
}

test.describe("as an admin", () => {
  test.use({ asAdmin: true });

  test("opens a daily section from the header's admin menu, the rest from /admin/", async ({ page }) => {
    await page.goto("/");
    await page.locator("#adminMenu").click();
    await expect(page.getByRole("link", { name: "Charte graphique" })).toHaveCount(0);
    await page.getByRole("link", { name: "Décisions" }).first().click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Décisions");

    await page.locator("#adminMenu").click();
    await page.locator("#adminAllLink").click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("QuestMaster Admin");
  });

  test("opens the dashboard, what waits there, and a section from the sidebar", async ({ page }) => {
    await page.goto("/admin/");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("QuestMaster Admin");
    const sidebar = page.getByRole("navigation", { name: "Administration" });
    await expect(sidebar.getByRole("link", { name: "Tableau de bord" })).toHaveAttribute("aria-current", "page");

    const waiting = page.getByRole("region", { name: "Ce qui m'attend" });
    await waiting.getByRole("link", { name: /Envois Discord en échec/ }).click();
    await expect(page).toHaveURL(/\/admin\/discord\/tasks\/\?status=failed/);
    await page.goBack();

    await sidebar.getByRole("link", { name: "Systèmes" }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Systèmes");
    await expect(sidebar.getByRole("link", { name: "Systèmes" })).toHaveAttribute("aria-current", "page");
    await expect(page).toHaveTitle("QuestMaster - Systèmes – Admin");
  });

  test("badges what waits, folds the sidebar on a phone, and passes WCAG 2.2 AA", async ({ page }) => {
    test.slow(); // four accessibility checks
    await page.goto("/admin/todo/");
    await page.getByRole("button", { name: "Nouvelle tâche" }).click();
    await page.getByLabel("Titre").fill(uniqueName("Tâche"));
    await page.getByRole("button", { name: "Créer la tâche" }).click();
    await expect(page.getByRole("dialog")).toBeHidden();

    for (const theme of ["light", "dark"] as const) {
      await useTheme(page, theme);
      await page.setViewportSize({ width: 1280, height: 900 });
      await page.goto("/admin/vtts/");
      const sidebar = page.getByRole("navigation", { name: "Administration" });
      await expect(sidebar.getByRole("link", { name: /À faire \d+ à traiter/ })).toBeVisible();
      // Each group's title once: the folding button is for small screens only.
      await expect(sidebar.getByRole("button")).toHaveCount(0);
      await page.locator("#adminMenu").click();
      await expect(page.locator("#adminMenu")).toContainText("à traiter");
      await expectAccessible(page);

      await page.setViewportSize({ width: 390, height: 844 });
      await page.goto("/admin/vtts/");
      const members = sidebar.getByRole("button", { name: /Membres/ });
      await expect(members).toHaveAttribute("aria-expanded", "false");
      await expect(sidebar.getByRole("link", { name: "Utilisateurs" })).toBeHidden();
      await members.click();
      await expect(sidebar.getByRole("link", { name: "Utilisateurs" })).toBeVisible();
      await expect(sidebar.getByRole("link", { name: "VTTs" })).toBeVisible();
      await expectAccessible(page);
    }
  });

  test("creates, edits and deletes a system", { tag: "@smoke" }, async ({ page }) => {
    const name = uniqueName("Système");
    await page.goto("/admin/systems/new");
    await loaded(page);
    await page.getByLabel("Nom", { exact: true }).fill(name);
    await page.getByLabel(/Lien de référence/).fill("https://legrog.org/jeux/e2e");
    await page.getByRole("button", { name: "Enregistrer" }).click();

    await expect(page.getByText("Système créé.")).toBeVisible();
    await page.getByRole("combobox", { name: "Rechercher dans la liste" }).fill(name);
    await page.getByRole("button", { name: "Rechercher" }).click();
    await expect(page).toHaveURL(/q=E2E/);
    await page.getByRole("link", { name: `Éditer ${name}` }).click();

    await loaded(page);
    await expect(page.getByLabel("Nom", { exact: true })).toHaveValue(name);
    await page.getByLabel(/Lien de référence/).fill("pas une URL");
    await page.getByRole("button", { name: "Enregistrer" }).click();
    // The browser refuses the malformed URL first (type="url"): still on the form.
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Système");
    await page.getByLabel(/Lien de référence/).fill("");
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Système mis à jour.")).toBeVisible();

    await page.getByRole("combobox", { name: "Rechercher dans la liste" }).fill(name);
    await page.getByRole("button", { name: "Rechercher" }).click();
    await page.getByRole("button", { name: `Supprimer ${name}` }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("Système supprimé.")).toBeVisible();
    await expect(page.getByRole("cell", { name, exact: true })).toHaveCount(0);
  });

  test("refuses a system name already taken", async ({ page }) => {
    const { system } = seed();
    await page.goto("/admin/systems/new");
    await loaded(page);
    await page.getByLabel("Nom", { exact: true }).fill(system.name);
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Ce nom de système existe déjà.")).toBeVisible();
    await expect(page).toHaveURL(/\/admin\/systems\/new$/);
  });

  test("creates an event with a colour, and lists the seeded event's games", async ({ page }) => {
    const { event, game } = seed();
    const name = uniqueName("Événement");
    await page.goto("/admin/special-events/new");
    await loaded(page);
    await page.getByLabel("Nom", { exact: true }).fill(name);
    await page.getByLabel("Couleur").fill("#3366cc");
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Événement créé.")).toBeVisible();
    await page.getByRole("combobox", { name: "Rechercher dans la liste" }).fill(name);
    await page.getByRole("button", { name: "Rechercher" }).click();
    await expect(page.getByRole("row", { name: new RegExp(name) })).toContainText("#3366cc");

    await page.goto(`/admin/special-events/${event.id}/games`);
    await expect(page.getByRole("heading", { level: 1 })).toContainText(event.name);
    await expect(page.getByRole("link", { name: `${game.name} (nouvel onglet)` })).toBeVisible();
    // An admin may open the game's raw editor.
    await expect(page.getByRole("link", { name: `Éditer ${game.name}` })).toHaveAttribute(
      "href",
      /^\/admin\/games\/\d+\/edit$/,
    );
  });

  test("creates, edits and deletes a VTT; one a game uses cannot be deleted", async ({ page }) => {
    const name = uniqueName("VTT");
    await page.goto("/admin/vtts/new");
    await loaded(page);
    await page.getByLabel("Nom", { exact: true }).fill(name);
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("VTT créé.")).toBeVisible();

    await page.getByRole("combobox", { name: "Rechercher dans la liste" }).fill(name);
    await page.getByRole("button", { name: "Rechercher" }).click();
    await page.getByRole("link", { name: `Éditer ${name}` }).click();
    await loaded(page);
    await page.getByLabel("Nom", { exact: true }).fill(`${name} bis`);
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("VTT mis à jour.")).toBeVisible();

    await page.getByRole("combobox", { name: "Rechercher dans la liste" }).fill(`${name} bis`);
    await page.getByRole("button", { name: "Rechercher" }).click();
    await page.getByRole("button", { name: `Supprimer ${name} bis` }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("VTT supprimé.")).toBeVisible();
    await expect(page.getByRole("cell", { name: `${name} bis`, exact: true })).toHaveCount(0);

    // The open game is on the seeded VTT.
    await page.goto("/admin/vtts/?q=E2E%20VTT");
    await loaded(page);
    await page.getByRole("button", { name: "Supprimer E2E VTT", exact: true }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("Ce VTT est utilisé par des annonces : il ne peut pas être supprimé.")).toBeVisible();
    await expect(page.getByRole("cell", { name: "E2E VTT", exact: true })).toBeVisible();
  });

  test("renames an event and deletes it; renames a badge", async ({ page }) => {
    const event = uniqueName("Événement");
    await page.goto("/admin/special-events/new");
    await loaded(page);
    await page.getByLabel("Nom", { exact: true }).fill(event);
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Événement créé.")).toBeVisible();
    await page.getByRole("combobox", { name: "Rechercher dans la liste" }).fill(event);
    await page.getByRole("button", { name: "Rechercher" }).click();
    await page.getByRole("link", { name: `Éditer ${event}` }).click();
    await loaded(page);
    await expect(page.getByLabel("Nom", { exact: true })).toHaveValue(event);
    await page.getByLabel("Nom", { exact: true }).fill(`${event} bis`);
    await page.getByLabel("Couleur").fill("#cc3366");
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Événement mis à jour.")).toBeVisible();
    await page.getByRole("combobox", { name: "Rechercher dans la liste" }).fill(`${event} bis`);
    await page.getByRole("button", { name: "Rechercher" }).click();
    await expect(page.getByRole("row", { name: new RegExp(`${event} bis`) })).toContainText("#cc3366");
    await page.getByRole("button", { name: `Supprimer ${event} bis` }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("Événement supprimé.")).toBeVisible();

    const badge = uniqueName("Badge");
    await page.goto("/admin/trophies/new");
    await loaded(page);
    await page.getByLabel("Nom", { exact: true }).fill(badge);
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Badge créé.")).toBeVisible();
    await page.goto(`/admin/trophies/?q=${encodeURIComponent(badge)}`);
    await page.getByRole("link", { name: `Éditer ${badge}` }).click();
    await loaded(page);
    await page.getByLabel("Nom", { exact: true }).fill(`${badge} bis`);
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Badge mis à jour.")).toBeVisible();
    await page.goto(`/admin/trophies/?q=${encodeURIComponent(`${badge} bis`)}`);
    await expect(page.getByRole("cell", { name: `${badge} bis`, exact: true })).toBeVisible();
  });

  test("creates a badge, awards it, changes its quantity, takes it away and deletes it", async ({ page }) => {
    const { admin } = seed();
    const name = uniqueName("Badge");
    await page.goto("/admin/trophies/new");
    await loaded(page);
    await page.getByLabel("Nom", { exact: true }).fill(name);
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Badge créé.")).toBeVisible();

    await page.goto(`/admin/users/${admin.id}/trophies`);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(`Badges de ${admin.name}`);
    await page.getByLabel("Badge", { exact: true }).selectOption({ label: name });
    await page.getByLabel("Quantité", { exact: true }).fill("2");
    await page.getByRole("button", { name: "Attribuer" }).click();
    await expect(page.getByText("Badge attribué.")).toBeVisible();

    await page.getByLabel(`Quantité de ${name}`, { exact: true }).fill("5");
    await page.getByRole("button", { name: `Enregistrer la quantité de ${name}` }).click();
    await expect(page.getByText("Badge mis à jour.")).toBeVisible();
    await expect(page.getByLabel(`Quantité de ${name}`, { exact: true })).toHaveValue("5");

    // A held badge cannot be deleted.
    await page.goto(`/admin/trophies/?q=${encodeURIComponent(name)}`);
    await page.getByRole("button", { name: `Supprimer ${name}` }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("Des membres possèdent ce badge")).toBeVisible();

    await page.goto(`/admin/users/${admin.id}/trophies`);
    await page.getByRole("button", { name: `Supprimer ${name}` }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("Badge retiré.")).toBeVisible();

    await page.goto(`/admin/trophies/?q=${encodeURIComponent(name)}`);
    await page.getByRole("button", { name: `Supprimer ${name}` }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("Badge supprimé.")).toBeVisible();
    await expect(page.getByRole("cell", { name, exact: true })).toHaveCount(0);
  });

  test("searches the games' audit trail and opens a game from it", async ({ page }) => {
    const { game, gm } = seed();
    await page.goto(`/admin/game-events/?q=${game.slug}`);
    await loaded(page);
    const row = page.getByRole("row", { name: /Annonce E2E créée \(audit\)\./ });
    await expect(row).toContainText("Création");
    await expect(row).toContainText(gm.name);

    await page.goto(`/admin/game-events/?q=${encodeURIComponent(`annonce:${game.slug} -action:création`)}`);
    await loaded(page);
    await expect(page.getByRole("row", { name: /Annonce E2E créée \(audit\)\./ })).toHaveCount(0);
    await page.goto(`/admin/game-events/?q=${game.slug}`);
    await loaded(page);

    await page.getByRole("combobox", { name: "Rechercher dans la liste" }).fill("absent-e2e-audit");
    await page.getByRole("button", { name: "Rechercher" }).click();
    await expect(page.getByRole("cell", { name: "Aucun événement." })).toBeVisible();

    await page.goBack();
    await page.getByRole("row", { name: /Annonce E2E créée \(audit\)\./ }).getByRole("link", { name: game.slug }).click();
    await expect(page).toHaveURL(new RegExp(`/annonces/${game.slug}/$`));
    await expect(page.getByRole("heading", { level: 1 })).toContainText(game.name);
  });

  test("filters the application logs through the URL, and resets", async ({ page }) => {
    await page.goto("/admin/app-logs/");
    await loaded(page);
    const search = page.getByRole("combobox", { name: "Rechercher dans les journaux" });
    await search.fill("après:2026-07-03T14:30 niveau:critical absent-e2e-journal");
    await page.getByRole("button", { name: "Rechercher" }).click();
    await expect(page).toHaveURL(/start=2026-07-03T14(:|%3A)30.*level=CRITICAL.*q=absent-e2e-journal/);
    await expect(page.getByRole("cell", { name: "Aucun journal." })).toBeVisible();

    await page.reload();
    await loaded(page);
    await expect(search).toHaveValue("niveau:critical après:2026-07-03T14:30 absent-e2e-journal");
    await page.getByRole("button", { name: "Réinitialiser" }).click();
    await expect(page).toHaveURL(/\/admin\/app-logs\/$/);
    await expect(search).toHaveValue("");
  });

  test("retries the seeded failed Discord task, then gives up on it", async ({ page }) => {
    const { outboxTask, game } = seed();
    const row = page
      .getByRole("row")
      .filter({ has: page.getByRole("cell", { name: String(outboxTask.id), exact: true }) });

    await page.goto("/admin/discord/tasks/?status=failed");
    await loaded(page);
    const filters = page.getByRole("group", { name: "Requêtes rapides" });
    await expect(page.getByRole("combobox", { name: "Filtrer les tâches" })).toHaveValue("statut:echec");
    await expect(row).toContainText("Missing Permissions (E2E)");
    await expect(row.getByRole("link", { name: game.name })).toBeVisible();
    await row.getByRole("button", { name: `Réessayer la tâche ${outboxTask.id}` }).click();
    await expect(page.getByText("Tâche remise en file")).toBeVisible();
    await expect(row).toHaveCount(0); // pending now: out of the "failed" filter

    await filters.getByRole("button", { name: /^En attente/ }).click();
    await expect(row).toContainText("En attente");
    await row.getByRole("button", { name: `Abandonner la tâche ${outboxTask.id}` }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Abandonner" }).click();
    await expect(page.getByText("Tâche abandonnée.")).toBeVisible();

    await page.goto("/admin/discord/tasks/?status=cancelled");
    await expect(row).toContainText("Abandonnée");
    await expect(row.getByRole("button", { name: `Réessayer la tâche ${outboxTask.id}` })).toBeVisible();
    await expect(row.getByRole("button", { name: `Abandonner la tâche ${outboxTask.id}` })).toHaveCount(0);
  });

  test("flags the seeded category at the threshold, corrects its size and stops tracking it", async ({ page }) => {
    const { category } = seed();
    const row = page
      .getByRole("row")
      .filter({ has: page.getByRole("cell", { name: category.id, exact: true }) });

    await page.goto("/admin/channels/");
    await loaded(page);
    await expect(row).toContainText("One-shot");
    await expect(row).not.toContainText("Presque pleine");
    await page.getByLabel("Seuil d'auto-création").fill(String(category.size));
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Paramètres des catégories mis à jour.")).toBeVisible();
    await expect(row).toContainText("Presque pleine");

    await row.getByRole("link", { name: `Éditer la catégorie ${category.id}` }).click();
    await loaded(page);
    await expect(page.getByLabel("Discord ID")).toHaveValue(category.id);
    await expectAccessible(page);
    await page.getByLabel("Taille (nombre de salons)").fill(String(category.size - 1));
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Catégorie mise à jour.")).toBeVisible();
    await expect(row).not.toContainText("Presque pleine");

    await row.getByRole("button", { name: `Supprimer la catégorie ${category.id}` }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("Catégorie supprimée.")).toBeVisible();
    await expect(row).toHaveCount(0);
  });

  test("grants a capability to a user and revokes it", async ({ page }) => {
    const { grantee } = seed();
    const row = page.getByRole("row").filter({ has: page.getByText("Gérer les VTTs", { exact: true }) });

    await page.goto("/admin/permissions/");
    await loaded(page);
    await page.getByLabel("Capacité").selectOption({ label: "Gérer les VTTs" });
    await page.getByRole("radio", { name: "Utilisateur" }).check();
    await page.getByLabel("Membre", { exact: true }).fill(grantee.id);
    await page.getByRole("button", { name: "Accorder" }).click();
    await expect(page.getByText("Permission accordée.")).toBeVisible();
    // No account: the grant carries the id (its label is the profile lookup's "Inconnu").
    const grant = row.locator(`li[title="${grantee.id}"]`);
    await expect(grant).toHaveCount(1);

    await grant.getByRole("button", { name: /^Supprimer la permission « Gérer les VTTs »/ }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("Permission révoquée.")).toBeVisible();
    await expect(grant).toHaveCount(0);
  });

  test("finds a member, renames it and marks it inactive, then lists its games", async ({ page }) => {
    const { member } = seed();
    await page.goto("/admin/users/");
    await loaded(page);
    await page.getByRole("combobox", { name: "Rechercher dans la liste" }).fill(member.id);
    await page.getByRole("button", { name: "Rechercher" }).click();
    const row = page.getByRole("row").filter({ has: page.getByRole("cell", { name: member.id, exact: true }) });
    await expect(row).toContainText("Actif");

    await row.getByRole("link", { name: `Éditer ${member.name}` }).click();
    await loaded(page);
    await expect(page.getByRole("heading", { level: 2, name: "Tranche d'âge" })).toBeVisible();
    await expectAccessible(page);
    await expect(page.getByLabel("Discord ID")).toHaveValue(member.id);
    await page.getByLabel("Nom", { exact: true }).fill(`${member.name} renommé`);
    await page.getByLabel(/Inactif depuis/).fill("2026-04-01T01:30");
    await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
    await expect(page.getByText("Utilisateur mis à jour.")).toBeVisible();
    await expect(row).toContainText(`${member.name} renommé`);
    await expect(row).toContainText("2026-04-01");

    await row.getByRole("link", { name: `Annonces de ${member.name} renommé` }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(`Annonces de ${member.name} renommé`);
    await expect(page.getByText("Aucune annonce en tant que MJ.")).toBeVisible();
    await expectAccessible(page);
  });

  test("warns a member, corrects the infraction and deletes it", async ({ page }) => {
    const { member } = seed();
    await page.goto("/admin/infractions/");
    await loaded(page);
    await page.getByLabel("Modérer un utilisateur (ID, nom, pseudo)").fill(member.id);
    await page.getByRole("button", { name: "Ouvrir" }).click();
    // The users scenario may have renamed the member ("… renommé") already.
    await expect(page.getByRole("heading", { level: 1 })).toContainText(`Infractions de ${member.name}`);
    await loaded(page);
    await expect(page.getByText("Aucune infraction.")).toBeVisible();

    await page.getByLabel("Raison / détail").fill("E2E Admin propos déplacés");
    await page.getByLabel("Date (pour l'historique)").fill("2026-11-20T21:30");
    await page.locator("#new-infraction").getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Infraction enregistrée.")).toBeVisible();
    const row = page.getByRole("row").filter({ hasText: "E2E Admin propos déplacés" });
    await expect(row).toContainText("2026-11-20 21:30");
    await expect(row).toContainText("Rappel à l'ordre");
    await expectAccessible(page);

    await row.getByRole("link", { name: "Éditer l'infraction du 2026-11-20 21:30" }).click();
    // The edit page, not the history's creation form (it also has a "Gravité").
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Modifier une infraction");
    await loaded(page);
    await page.getByLabel("Gravité").selectOption({ label: "Avertissement" });
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Infraction mise à jour.")).toBeVisible();
    await expect(row).toContainText("Avertissement");

    await row.getByRole("button", { name: "Supprimer l'infraction du 2026-11-20 21:30" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("Infraction supprimée.")).toBeVisible();
    await expect(row).toHaveCount(0);
  });

  for (const theme of ["light", "dark"] as const) {
    test(`a project's forms, asking the admins' opinion, informing and putting on hold, pass WCAG 2.2 AA (${theme})`, async ({ page }) => {
      await useTheme(page, theme);
      await page.goto("/admin/projets/");
      await loaded(page);
      const card = page.getByRole("article", { name: "E2E Projet de la visite" });
      await card.getByRole("button", { name: "Demander un avis…" }).click();
      const form = page.getByRole("dialog", { name: "Demander un avis" });
      await expect(form.getByRole("radio", { name: /Consultation/ })).toBeChecked();
      await expectAccessible(page);

      await expect(form.getByRole("radio", { name: /Pour info/ })).toHaveCount(0); // news is « Informer »
      await form.getByRole("button", { name: "Annuler" }).click(); // nothing asked: the seed stays as it is
      await expect(form).toBeHidden();

      await card.getByRole("button", { name: "Informer" }).click();
      const news = page.getByRole("dialog", { name: "Informer" });
      await expect(news.getByLabel("L'info à partager")).toBeVisible();
      await expectAccessible(page);
      await news.getByRole("button", { name: "Annuler" }).click();
      await expect(news).toBeHidden();

      await card.locator('summary[aria-label="Autres actions"]').click(); // the rarer changes, in « ⋯ »
      await expect(card.getByRole("button", { name: "Abandonner" })).toBeVisible();
      await expectAccessible(page); // the card and its open menu
      await card.getByRole("button", { name: "Mettre en attente" }).click();
      const hold = page.getByRole("dialog", { name: "Mettre le projet en attente" });
      await expect(hold.getByRole("button", { name: "Mettre en attente" })).toBeDisabled(); // its reason first
      await expectAccessible(page);
      await hold.getByRole("button", { name: "Annuler" }).click();
      await expect(hold).toBeHidden();
    });
  }

  test("views the site as a member, then gets the admin's account back", async ({ page }) => {
    const { member, admin } = seed();
    await page.goto(`/admin/users/${member.id}/edit`);
    await loaded(page);
    await page.getByRole("button", { name: "Incarner" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Incarner" }).click();

    await expect(page).toHaveURL(/\/$/);
    const banner = page.getByRole("region", { name: "Incarnation" });
    await expect(banner).toContainText(`Vous incarnez ${member.name}`);
    await expect(banner).toContainText(`(${admin.name})`);
    await expectAccessible(page);

    // The page reloads from the dashboard (already at /): wait for that navigation itself.
    await Promise.all([
      page.waitForEvent("framenavigated"),
      banner.getByRole("button", { name: "Revenir à mon compte" }).click(),
    ]);
    await page.waitForLoadState("load");
    await loaded(page);
    await expect(banner).toHaveCount(0);
    await page.goto("/admin/users/");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Utilisateurs");
  });

  test("drafts a site page with its SEO, publishes it and deletes it", async ({ page }) => {
    const title = uniqueName("Page");
    await page.goto("/admin/site/pages/new");
    await loaded(page);
    await page.locator("#title").fill(title);
    await page.getByLabel("Expression clé principale").fill("jeu de rôle");
    await expect(page.getByText(/Score SEO : \d+\/100/)).toBeVisible();
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Page créée.")).toBeVisible();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
    await expect(page.getByRole("link", { name: /aperçu sur le site/ })).toBeVisible();
    await expectAccessible(page);

    await page.getByLabel("Statut").selectOption({ label: "Publié" });
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Page enregistrée.")).toBeVisible();
    await expect(page.getByRole("link", { name: /Voir en ligne/ })).toBeVisible();

    await page.getByRole("link", { name: "Revenir aux pages" }).click();
    await page.getByRole("combobox", { name: "Rechercher dans la liste" }).fill(title);
    await page.getByRole("button", { name: "Rechercher" }).click();
    await page.getByRole("button", { name: `Supprimer ${title}` }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("Page supprimée.")).toBeVisible();
    await expect(page.getByRole("link", { name: title, exact: true })).toHaveCount(0);
  });

  test("writes a news article, previews it, publishes it and deletes it", async ({ page }) => {
    const title = uniqueName("Actu");
    await page.goto("/admin/site/posts/new");
    await loaded(page);
    await page.locator("#title").fill(title);
    await page.locator("#excerpt").fill("Une soirée E2E.");
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Actualité créée.")).toBeVisible();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
    const slug = await page.locator("#slug").inputValue();
    expect(slug).not.toBe("");

    // A draft: not on the site, but its preview link reads it.
    const publicPost = `/api/v1/public/posts/${slug}/`;
    expect((await page.request.get(publicPost)).status()).toBe(404);
    const preview = await page.getByRole("link", { name: /aperçu sur le site/ }).getAttribute("href");
    const token = /\/apercu\/([^/]+)\/$/.exec(preview!)![1];
    const previewed = await page.request.get(`/api/v1/public/preview/${token}/`);
    expect(previewed.status()).toBe(200);
    expect(await previewed.json()).toMatchObject({ kind: "post", post: { title } });

    await page.getByLabel("Statut").selectOption({ label: "Publié" });
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Actualité enregistrée.")).toBeVisible();
    await expect(page.getByRole("link", { name: /Voir en ligne/ })).toBeVisible();
    const published = await page.request.get(publicPost);
    expect(published.status()).toBe(200);
    expect(await published.json()).toMatchObject({ title });

    await page.getByRole("link", { name: "Revenir aux actualités" }).click();
    await page.getByRole("combobox", { name: "Rechercher dans la liste" }).fill(title);
    await page.getByRole("button", { name: "Rechercher" }).click();
    await page.getByRole("button", { name: `Supprimer ${title}` }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("Actualité supprimée.")).toBeVisible();
    expect((await page.request.get(publicPost)).status()).toBe(404);
  });

  test("uploads an image, describes it and deletes it", async ({ page }) => {
    const alt = uniqueName("Image");
    // A 1×1 PNG: enough for the library (converted to WebP).
    const png = Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
      "base64",
    );
    await page.goto("/admin/media/");
    await loaded(page);
    await page.getByLabel("Fichier").setInputFiles({ name: "e2e.png", mimeType: "image/png", buffer: png });
    await page.getByLabel("Texte alternatif", { exact: true }).fill(alt);
    await page.getByRole("button", { name: "Téléverser" }).click();
    // The first conversion after the stack starts loads the image codecs (a few seconds).
    await expect(page.getByText("Fichier ajouté à la médiathèque.")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("e2e.png");
    await expect(page.getByRole("img", { name: alt })).toBeVisible();
    await expectAccessible(page);

    const description = page.locator("#description-form");
    await description.getByLabel("Texte alternatif").fill(`${alt} corrigée`);
    await description.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Description enregistrée.")).toBeVisible();

    await page.getByRole("button", { name: "Supprimer le fichier" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("Média supprimé.")).toBeVisible();
    await expect(page).toHaveURL(/\/admin\/media\/$/);
  });

  test("adds a site redirection and removes it", async ({ page }) => {
    const source = `/e2e-admin-${Date.now().toString(36)}/`;
    await page.goto("/admin/site/redirects/");
    await loaded(page);
    await page.getByLabel("Ancienne adresse").fill(source);
    await page.getByLabel("Destination").fill("/actualites/");
    await page.getByRole("button", { name: "Ajouter" }).click();
    await expect(page.getByText("Redirection créée.")).toBeVisible();
    await page.getByRole("button", { name: `Supprimer la redirection de ${source}` }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("Redirection supprimée.")).toBeVisible();
    await expect(page.getByRole("cell", { name: source, exact: true })).toHaveCount(0);
  });

  test("opens the raw editor of the seeded game, refuses a non-player and saves", async ({ page }) => {
    const { game, member } = seed();
    await page.goto("/admin/games/");
    await loaded(page);
    await page.getByRole("combobox", { name: "Rechercher dans la liste" }).fill(game.slug);
    await page.getByRole("button", { name: "Rechercher" }).click();
    await page.getByRole("link", { name: `Éditer ${game.name}` }).click();
    await loaded(page);
    await expect(page.getByLabel("Slug")).toHaveValue(game.slug);

    // The member holds no player role: refused, the roster unchanged.
    await page.getByLabel("Joueur·euse à ajouter (nom ou ID Discord)").fill(member.id);
    await page.getByRole("button", { name: "Ajouter" }).click();
    await expect(page.getByText("Cette personne n'est pas un·e joueur·euse sur le Discord.")).toBeVisible();
    await expectAccessible(page);

    await page.locator("#admin-game-form").getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Annonce mise à jour.")).toBeVisible();
    await expect(page).toHaveURL(/\/admin\/games\/$/);
  });

  test("finds the games left without a session, and the long pauses", async ({ page }) => {
    await page.goto("/admin/games/");
    await loaded(page);
    await page.getByRole("button", { name: "En pause depuis 3 mois" }).click();
    await expect(page).toHaveURL(/q=pause/);
    await loaded(page);
    await page.goto("/admin/games/?q=inactive:>=0");
    await loaded(page);
    await expect(page.getByRole("columnheader", { name: "Dernière session" })).toBeVisible();
    for (const theme of ["dark", "light"]) {
      await page.evaluate((value) => (document.documentElement.dataset.theme = value), theme);
      await expectAccessible(page);
    }
  });

  test("adds a post channel, offers it to the composer, and removes it", async ({ page }) => {
    const label = uniqueName("Salon");
    const channelId = `1000000000${Date.now().toString().slice(-8)}`;
    await runJob("refresh_discord_directory"); // the server's channels, read by the scheduler
    await page.goto("/admin/discord/channels/new");
    await page.getByLabel("Nom").fill(label);
    // A channel the server's list lacks: its id typed by hand.
    await page.getByLabel("Salon Discord").selectOption({ label: "Autre (saisir un ID)…" });
    await page.getByLabel("ID Discord").fill(channelId);
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Salon ajouté.")).toBeVisible();
    await expect(page.getByRole("cell", { name: channelId, exact: true })).toBeVisible();

    await page.getByRole("link", { name: "Composer un message" }).click();
    await loaded(page);
    await expect(page.getByLabel("Salon").locator("option", { hasText: label })).toHaveCount(1);
    await page.getByLabel("Contenu").fill("Aperçu E2E");
    await expect(page.getByText("Aperçu E2E", { exact: true })).toBeVisible();
    await expectAccessible(page);

    await page.getByRole("link", { name: "Annuler" }).click();
    await page.getByRole("button", { name: "Quitter sans enregistrer" }).click();
    await page.getByRole("button", { name: `Supprimer le salon ${label}` }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("Salon retiré.")).toBeVisible();
    await expect(page.getByRole("cell", { name: channelId, exact: true })).toHaveCount(0);
  });

  test("names the server's channels and roles in the settings and the permissions, as the scheduler read them", async ({ page }) => {
    const channels = seed().discordChannels;
    await runJob("refresh_discord_directory");
    await page.goto("/admin/settings/");
    await loaded(page);
    const admin = page.locator("#ADMIN_CHANNEL_ID");
    await expect(admin.locator("option", { hasText: "#admin_channel_id" })).toHaveCount(2); // the environment's, and itself
    await expect(page.locator("#ADMIN_CHANNEL_ID_help")).toContainText(`#admin_channel_id · ${channels.admin}`);
    await expect(page.getByText(/lus sur Discord le/).first()).toBeVisible();
    await expectAccessible(page);

    await page.goto("/admin/permissions/");
    await loaded(page);
    await page.getByLabel("Capacité").selectOption({ label: "Gérer les VTTs" });
    await expect(page.locator("#permission_opens")).toHaveText("« Gérer les VTTs » ouvre : VTTs.");
    await expect(page.getByLabel("Rôle Discord").locator("option", { hasText: "@E2E MJ" })).toHaveCount(1);
    await expectAccessible(page);
  });

  test("saves the settings unchanged and clears a cache", async ({ page }) => {
    await page.goto("/admin/settings/");
    await loaded(page);
    const perPage = page.getByLabel("Cartes par page");
    const value = await perPage.inputValue();
    await page.locator("#operational-form").getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Paramètres mis à jour.")).toBeVisible();
    await expect(perPage).toHaveValue(value);

    await page.getByRole("button", { name: "Systèmes", exact: true }).click();
    await expect(page.getByText("Systèmes : cache vidé.")).toBeVisible();
  });

  // One test per group of pages and theme: each page costs an axe run, so a
  // single test over every admin page would outgrow the test timeout.
  const PAGE_GROUPS: Record<string, (data: ReturnType<typeof seed>) => string[]> = {
    "dashboard and reference data": ({ event }) => [
      "/admin/",
      "/admin/systems/",
      "/admin/systems/new",
      "/admin/vtts/",
      "/admin/special-events/",
      `/admin/special-events/${event.id}/games`,
    ],
    badges: ({ admin }) => ["/admin/trophies/", "/admin/trophies/new", `/admin/users/${admin.id}/trophies`],
    audit: () => ["/admin/game-events/", "/admin/app-logs/"],
    system: () => ["/admin/permissions/", "/admin/settings/", "/admin/games/"],
    site: () => [
      "/admin/site/home/",
      "/admin/site/pages/",
      "/admin/site/redirects/",
      "/admin/media/",
      "/admin/charte/",
    ],
    "site articles": () => [
      "/admin/site/posts/",
      "/admin/site/posts/new",
      "/admin/site/templates/",
      "/admin/site/templates/new",
    ],
    help: () => ["/admin/aide/", "/admin/aide/new", "/admin/aide/recherche/"],
    rules: () => ["/admin/reglement/", "/admin/reglement/mj/", "/admin/reglement/new"],
    users: ({ member }) => [
      "/admin/todo/",
      "/admin/decisions/",
      "/admin/projets/",
      "/admin/projets/statistiques/",
      "/admin/todo/modeles/",
      "/admin/todo/modeles/new",
      "/admin/users/",
      `/admin/users/${member.id}/edit`,
      "/admin/infractions/",
      "/admin/memberships/",
    ],
    // The category's edit page is checked by its scenario, which then deletes it.
    discord: () => [
      "/admin/discord/tasks/",
      "/admin/channels/",
      "/admin/channels/new",
      "/admin/discord/",
      "/admin/discord/channels/new",
    ],
  };
  for (const [group, paths] of Object.entries(PAGE_GROUPS)) {
    for (const theme of ["light", "dark"] as const) {
      test(`admin pages pass WCAG 2.2 AA: ${group} (${theme})`, async ({ page }) => {
        test.slow(); // up to seven accessibility checks
        await useTheme(page, theme);
        for (const path of paths(seed())) {
          await page.goto(path);
          await loaded(page);
          await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
          await expectAccessible(page);
        }
      });
    }
  }
});

test.describe("as a player", () => {
  test.use({ loggedIn: true });

  test("is refused an admin section", async ({ page }) => {
    await page.goto("/admin/systems/");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Cette porte est scellée");
    await expect(page.locator("main")).toContainText("n'est pas ouverte à votre compte");
    await expect(page.getByRole("table")).toHaveCount(0);
  });
});

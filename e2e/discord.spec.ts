/**
 * The journeys that touch Discord, from the browser to the requests the bot sends: the app
 * runs on a fake Discord (fake_discord/), the outbox is drained by hand (no scheduler in the
 * stack). Asserted on both ends: what Discord holds afterwards, and what the page says.
 *
 * Runs alone, after the other scenarios (playwright.config.ts): draining runs every due task.
 * It works on games, members and categories made for it, reset on each seed (`qm/e2e.py`).
 */
import {
  buttonClick,
  component,
  discordState,
  drain,
  endRetryDelays,
  failNext,
  interact,
  messageCommand,
  reconcile,
  rolesOf,
  runJob,
  sessionSoon,
  slashCommand,
  takeRole,
  titles,
  writeMessage,
  type DiscordState,
} from "./discord";
import { expect, expectAccessible, inBrowserOf, pickSystem, seed, test, type Browser, type Page } from "./fixtures";

/** Discord's channel type of a category. */
const CATEGORY = 4;

async function loaded(page: Page): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: "Chargement" })).toHaveCount(0);
}

async function openGame(page: Page, slug: string): Promise<void> {
  await page.goto(`/annonces/${slug}/`);
  await loaded(page);
}

/** Publish a draft from its form. */
async function publish(page: Page, slug: string): Promise<void> {
  await page.goto(`/annonces/${slug}/editer/`);
  await loaded(page);
  await page.getByRole("button", { name: "Publier sur Discord" }).click();
  await expect(page.getByText("Salon Discord en cours de création…")).toBeVisible();
}

/** What publishing made for a game, found by its slug. */
function resources(state: DiscordState, slug: string) {
  return {
    role: state.roles.find((role) => role.name === `PJ_${slug}`),
    channel: state.channels.find((channel) => channel.name === slug),
  };
}

/** The channel publishing made for a game (with or without its role). */
function channelOf(state: DiscordState, slug: string) {
  const { channel } = resources(state, slug);
  if (!channel) throw new Error(`No channel for ${slug} on the fake Discord`);
  return channel;
}

/** What publishing must have made for a game. */
function published(state: DiscordState, slug: string) {
  const { role, channel } = resources(state, slug);
  if (!role || !channel) throw new Error(`No role or channel for ${slug} on the fake Discord`);
  return { role, channel };
}

function announcements(state: DiscordState, name: string) {
  return state.messages.filter(
    (message) =>
      message.channel_id === seed().discordChannels.posts &&
      message.embeds?.some((embed) => embed.title?.startsWith(name)),
  );
}

async function status(page: Page, text: string): Promise<void> {
  await expect(page.getByRole("status").filter({ hasText: text })).toBeVisible();
}

test.describe("a game's life", () => {
  test.describe.configure({ mode: "serial" });
  test.use({ asGm: true });

  test("publishing makes the role, the channel, the pinned details and the announcement", async ({ page }) => {
    const { discordGames, discordCategories, gm } = seed();
    const { slug, name } = discordGames.journey;
    await publish(page, slug);
    // Nothing is sent before the outbox runs.
    expect(resources(await discordState(), slug)).toEqual({ role: undefined, channel: undefined });

    const state = await drain();
    const { role, channel } = published(state, slug);
    expect(channel.parent_id).toBe(discordCategories.campaign);
    const overwrites = channel.permission_overwrites.map((overwrite) => overwrite.id);
    expect(overwrites).toEqual(expect.arrayContaining([role.id, gm.id]));
    const details = state.messages.filter((message) => message.channel_id === channel.id);
    expect(details.map((message) => message.embeds?.[0].title)).toEqual(["Tout est prêt."]);
    expect(details[0].pinned_at).not.toBeNull();
    expect(details[0].embeds?.[0].description).toContain(`<@&${role.id}>`);

    const [announcement, ...others] = announcements(state, name);
    expect(others).toEqual([]);
    const [button] = announcement.components![0].components;
    expect(button.label).toBe("S'inscrire");
    expect(button.url).toMatch(new RegExp(`/annonces/${slug}/$`));

    // The page was waiting for it.
    await expect(page.getByRole("link", { name: "Discuter" })).toHaveAttribute("href", new RegExp(channel.id), {
      timeout: 15_000,
    });
  });

  test("a session is announced in the channel, edited, then cancelled", async ({ page }) => {
    const { slug } = seed().discordGames.journey;
    await openGame(page, slug);
    await page.getByRole("button", { name: "Ajouter une session" }).click();
    const form = page.getByRole("form", { name: "Ajouter une session" });
    await form.getByLabel("Date").fill("2099-03-14");
    await form.getByLabel("Début").fill("20:30");
    await form.getByLabel("Durée").fill("2h30");
    await form.getByRole("button", { name: "Ajouter" }).click();
    await status(page, "Session ajoutée.");
    await form.getByRole("button", { name: "Fermer" }).click();

    let state = await drain();
    const { channel } = published(state, slug);
    expect(titles(state, channel.id)).toEqual(["Tout est prêt.", "Nouvelle session prévue"]);
    const said = state.messages.filter((message) => message.channel_id === channel.id).at(-1);
    expect(said?.embeds?.[0].description).toMatch(/20[:h]30.*23[:h]00/);

    await page.getByRole("button", { name: "Éditer la session 1" }).click();
    const edition = page.getByRole("form", { name: /session 1/i });
    await edition.getByLabel("Début").fill("21:00");
    await edition.getByRole("button", { name: "Modifier" }).click();
    await status(page, "Session modifiée.");
    await page.getByRole("button", { name: "Supprimer la session 1" }).click();
    await page
      .getByRole("group", { name: "Annuler la session 1" })
      .getByRole("button", { name: "Supprimer" })
      .click();
    await status(page, "Session supprimée.");

    state = await drain();
    expect(titles(state, channel.id).slice(2)).toEqual(["Session modifiée", "Session annulée"]);
  });

  test("a player who signs up gets the role, the GM reaches them, an admin reads a report", async ({
    page,
    browser,
  }) => {
    test.slow(); // the sign-up button waits 10 seconds
    const { discordGames, discordChannels, player } = seed();
    const { slug } = discordGames.journey;
    await asPlayer(browser, async (playerPage) => {
      await openGame(playerPage, slug);
      const signup = playerPage.locator("#signup-btn");
      await expect(signup).toBeEnabled({ timeout: 15_000 });
      await signup.click();
      await status(playerPage, "Vous êtes inscrit·e.");
    });

    let state = await drain();
    const { role, channel } = published(state, slug);
    expect(rolesOf(state, player.id)).toContain(role.id);
    expect(titles(state, channel.id).at(-1)).toBe("Nouvelle inscription");

    await openGame(page, slug);
    await page.getByRole("button", { name: "Gérer l'annonce" }).click();
    await page.getByRole("button", { name: "Notifier les joueur·euses" }).click();
    const notify = page.getByRole("dialog", { name: "Notifier les joueur·euses" });
    await notify.getByLabel("Votre message :").fill("On commence à 20h.");
    await notify.getByRole("button", { name: "Notifier", exact: true }).click();
    await status(page, "Joueur·euses notifié·es.");

    await page.getByRole("button", { name: "Signaler" }).click();
    const report = page.getByRole("dialog", { name: "Signalement" });
    await report.getByRole("button", { name: "Joueur·euse absent·e" }).click();
    // The only player is picked for the GM, the template starts the message.
    await expect(report.getByLabel("Personne concernée")).toHaveValue(player.id);
    await report.getByLabel("Décrivez les faits").fill("Un litige E2E.");
    await report.getByRole("button", { name: "Prévisualiser" }).click();
    await expect(report.getByRole("heading", { name: "Signalement : Joueur·euse absent·e" })).toBeFocused();
    await report.getByRole("button", { name: "Envoyer le signalement" }).click();
    await status(page, "Signalement effectué.");

    // The notification is sent at once; the report is a task of the admins, queued.
    state = await drain();
    const sent = state.messages.filter((message) => message.channel_id === channel.id).at(-1);
    expect(sent?.content).toContain(`<@&${role.id}>`);
    expect(sent?.content).toContain("On commence à 20h.");
    const alerts = state.messages.filter((message) => message.channel_id === discordChannels.admin);
    expect(JSON.stringify(alerts)).toContain("Un litige E2E.");
    expect(JSON.stringify(alerts)).toContain(channel.id);
    const alert = alerts.at(-1)?.embeds?.[0];
    expect(alert?.title).toBe("Signalement : Absence sans prévenir");
    expect(alert?.description).toContain(`Personne concernée : ${player.name}`);
    const buttons = alerts.at(-1)?.components?.flatMap((row) => row.components) ?? [];
    expect(buttons.find((button) => button.label === "Sanctionner")?.url).toContain(`/admin/infractions/user/${player.id}`);
  });

  test("the daily check gives a lost role back, and leaves the rest alone", async () => {
    const { discordGames, player } = seed();
    let state = await drain();
    const { role } = published(state, discordGames.journey.slug);
    await takeRole(player.id, role.id);
    expect(rolesOf(await discordState(), player.id)).not.toContain(role.id);

    state = await reconcile();
    expect(rolesOf(state, player.id)).toContain(role.id);

    const grants = (current: DiscordState) =>
      current.journal.filter((entry) => entry.method === "PUT" && entry.path.includes("/roles/"));
    const before = grants(state).length;
    expect(grants(await reconcile())).toHaveLength(before); // nothing missing: nothing sent
  });

  test("a renamed game's role and channel follow, a removed player loses the role", async ({ page }) => {
    const { discordGames, player } = seed();
    const { slug, name } = discordGames.journey;
    const before = published(await discordState(), slug);
    await page.goto(`/annonces/${slug}/?edition=1`);
    await expect(page.locator(".CodeMirror").first()).toBeVisible();
    await page.getByLabel("Nom de l'annonce").fill(`${name} bis`);
    // The radio is visually hidden inside its button-styled label: click what a user clicks.
    await page.locator("label", { hasText: "One Shot" }).click();
    await expect(page.getByRole("radio", { name: "One Shot" })).toBeChecked();
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await status(page, "Annonce modifiée.");

    const roster = page.getByRole("region", { name: "Joueur·euses" });
    await roster.getByRole("button", { name: `Retirer ${player.name}` }).click();
    await roster.getByRole("button", { name: "Retirer", exact: true }).click();
    await status(page, "Liste des joueur·euses mise à jour.");

    const renamed = new URL(page.url()).pathname.split("/")[2];
    expect(renamed).not.toBe(slug);
    const state = await drain();
    const { role, channel } = published(state, renamed);
    expect([role.id, channel.id]).toEqual([before.role.id, before.channel.id]);
    // A one-shot now: another category, another colour.
    expect(channel.parent_id).toBe(seed().discordCategories.oneshot);
    expect(role.color).not.toBe(before.role.color);
    expect(rolesOf(state, player.id)).not.toContain(role.id);
    const [announcement, ...others] = announcements(state, `${name} bis`);
    expect(others).toEqual([]);
    expect(announcement.components![0].components[0].url).toContain(`/annonces/${renamed}/`);
    const details = state.messages.find((message) => message.channel_id === channel.id && message.pinned_at);
    expect(details?.embeds?.[0].description).toContain(`/annonces/${renamed}`);
  });

  test("closing the registrations changes the announcement's button, archiving removes everything", async ({
    page,
  }) => {
    test.slow(); // the archive button waits a few seconds
    const { name } = seed().discordGames.journey;
    const [first] = announcements(await discordState(), `${name} bis`);
    const slug = first.components![0].components[0].url!.split("/annonces/")[1].replace("/", "");
    const before = published(await discordState(), slug);

    await openGame(page, slug);
    await page.getByRole("switch", { name: "Inscriptions ouvertes" }).click();
    await status(page, "fermée.");
    const [closed] = announcements(await drain(), `${name} bis`);
    expect(closed.id).toBe(first.id); // edited in place
    expect(closed.embeds?.[0].title).toBe(`${name} bis (complet)`);
    expect(closed.components![0].components[0].label).toBe("Consulter");

    await page.getByRole("button", { name: "Gérer l'annonce" }).click();
    await page.getByRole("button", { name: "Archiver" }).click();
    const dialog = page.getByRole("dialog", { name: "Partie terminée ?" });
    await dialog.getByLabel("Je confirme que les sessions sont correctes").check();
    const confirm = dialog.getByRole("button", { name: "Archiver" });
    await expect(confirm).toBeEnabled({ timeout: 15_000 });
    await confirm.click();
    await status(page, "archivée.");

    const state = await drain();
    expect(state.roles.map((role) => role.id)).not.toContain(before.role.id);
    expect(state.channels.map((channel) => channel.id)).not.toContain(before.channel.id);
    expect(announcements(state, name)).toEqual([]);
  });
});

test.describe("a new game, from its form", () => {
  test.use({ asGm: true });

  /** Fill the new-game form: a name the seed forgets (`E2E Discord …`), the seeded system. */
  async function newGame(page: Page, kind: string, date: string): Promise<string> {
    const name = `E2E Discord ${kind} ${Date.now().toString(36)}`;
    await page.goto("/annonce/");
    await loaded(page);
    await page.getByLabel("Nom de l'annonce").fill(name);
    await pickSystem(page, seed().system.name);
    await page.getByText("Description du scénario", { exact: true }).click();
    await page.keyboard.type("Partie de test (suite E2E, Discord).");
    await page.getByLabel("Date", { exact: true }).fill(date);
    return name;
  }

  function slugOf(page: Page): string {
    return new URL(page.url()).pathname.split("/")[2];
  }

  test("dated in the past, is published anyway: its first session and its announcement", async ({ page }) => {
    const name = await newGame(page, "Rattrapage", "2020-01-01T20:30");
    await page.getByRole("button", { name: "Publier sur Discord" }).click();
    const dialog = page.getByRole("dialog", { name: "Date dans le passé" });
    await dialog.getByRole("button", { name: "Publier quand même" }).click();

    await expect(page.getByRole("heading", { level: 1 })).toHaveText(name);
    await expect(page.getByText(`Annonce ${name} postée.`)).toBeVisible();
    const sessions = page.getByRole("region", { name: /Sessions/ });
    await expect(sessions).toContainText("2020");

    const state = await drain();
    published(state, slugOf(page));
    expect(announcements(state, name)).toHaveLength(1);
  });

  test("opened without publishing: no announcement until the GM opens the registrations and publishes", async ({
    page,
  }) => {
    const name = await newGame(page, "Discrète", "2099-04-01T20:30");
    await page.getByRole("button", { name: "Ouvrir (sans publier)" }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(name);
    const slug = slugOf(page);

    let state = await drain();
    published(state, slug); // its role and channel, for the players the GM adds
    expect(announcements(state, name)).toEqual([]);
    await openGame(page, slug);
    await expect(page.getByText("Complet", { exact: true })).toBeVisible();
    const registrations = page.getByRole("switch", { name: "Inscriptions ouvertes" });
    await expect(registrations).not.toBeChecked();
    await expect(page.locator("#publishButton")).toHaveCount(0);

    await registrations.click();
    await status(page, `Annonce ${name} ouverte.`);
    const publishButton = page.locator("#publishButton");
    await expect(page.getByText("Pas encore annoncée sur Discord.")).toBeVisible();
    await publishButton.click();
    await expect(publishButton).toHaveCount(0);

    state = await drain();
    expect(announcements(state, name)).toHaveLength(1);
    expect(announcements(state, name)[0].components![0].components[0].label).toBe("S'inscrire");
  });
});

test.describe("when Discord refuses", () => {
  test.use({ asGm: true });

  test("the setup stops, the GM is told and retries, an admin's retry resumes where it stopped", async ({ page, browser }) => {
    const { slug, name } = seed().discordGames.failure;
    await failNext("POST", "/guilds/[^/]+/channels$", 403);
    await publish(page, slug);
    let state = await drain();
    expect(resources(state, slug).role).toBeDefined();
    expect(resources(state, slug).channel).toBeUndefined();
    expect(announcements(state, name)).toEqual([]);
    await openGame(page, slug);
    await expect(page.getByText("La création du salon Discord a échoué.")).toBeVisible();
    const retry = page.getByRole("button", { name: "Réessayer" });
    await expect(page.getByText("Nouvel essai possible à")).toBeVisible();
    await expect(retry).toBeDisabled();
    endRetryDelays();
    await openGame(page, slug);
    await expect(retry).toBeEnabled();
    for (const theme of ["dark", "light"]) {
      await page.evaluate((value) => (document.documentElement.dataset.theme = value), theme);
      await expectAccessible(page);
    }

    await failNext("POST", "/guilds/[^/]+/channels$", 500);
    await retry.click();
    await expect(page.getByText("Salon Discord en cours de création")).toBeVisible();
    await drain();
    await expect(page.getByText("1 essai restant")).toBeVisible({ timeout: 10_000 });
    await expect(retry).toBeDisabled();

    await asAdmin(browser, async (admin) => {
      await admin.goto("/admin/discord/tasks/?status=failed");
      await loaded(admin);
      const row = admin.getByRole("row").filter({ hasText: name });
      await row.getByRole("button", { name: /^Réessayer/ }).click();
      await expect(admin.getByText("Tâche remise en file")).toBeVisible();
    });
    state = await drain();
    published(state, slug);
    expect(state.roles.filter((role) => role.name === `PJ_${slug}`)).toHaveLength(1);
    expect(announcements(state, name)).toHaveLength(1);
    await openGame(page, slug);
    await expect(page.getByRole("link", { name: "Discuter" })).toBeVisible();
  });

  test("a report reaches the admins' todo even so", async ({ page, browser }) => {
    const { slug } = seed().discordGames.failure;
    const { admin } = seed().discordChannels;
    await failNext("POST", `/channels/${admin}/messages$`, 500);
    await openGame(page, slug);
    await page.getByRole("button", { name: "Signaler" }).click();
    const report = page.getByRole("dialog", { name: "Signalement" });
    await report.getByLabel("Décrivez les faits").fill("Discord est en panne.");
    await report.getByRole("button", { name: "Prévisualiser" }).click();
    await report.getByRole("button", { name: "Envoyer le signalement" }).click();
    await status(page, "Signalement effectué.");
    await drain();
    await asAdmin(browser, async (admin) => {
      await admin.goto("/admin/todo/");
      await loaded(admin);
      const task = admin.getByRole("article").filter({ hasText: "Discord est en panne." }).first();
      await expect(task).toContainText("Prévenir");
      await expect(task.getByRole("link", { name: "Voir l'annonce" })).toHaveAttribute("href", `/annonces/${slug}/`);
    });
  });
});

test.describe("without roles", () => {
  test.use({ asGm: true });

  test("players get, then lose, their own permission on the channel", async ({ page, browser }) => {
    const { discordGames, player } = seed();
    const { slug } = discordGames.direct;
    await setDirectPermissions(browser, true);
    try {
      await publish(page, slug);
      await drain();
    } finally {
      await setDirectPermissions(browser, false);
    }
    await openGame(page, slug);
    const roster = page.getByRole("region", { name: "Joueur·euses" });
    await roster.getByRole("button", { name: "Ajouter un·e joueur·euse" }).click();
    await roster.getByRole("combobox").fill(player.id);
    await page.keyboard.press("Enter");
    await expect(roster.getByRole("button", { name: `Retirer ${player.name}` })).toBeVisible();

    const members = (state: DiscordState) =>
      state.channels
        .find((channel) => channel.name === slug)
        ?.permission_overwrites.filter((overwrite) => overwrite.type === 1)
        .map((overwrite) => overwrite.id);
    let state = await drain();
    expect(resources(state, slug).role).toBeUndefined();
    expect(members(state)).toContain(player.id);

    await roster.getByRole("button", { name: `Retirer ${player.name}` }).click();
    await roster.getByRole("button", { name: "Retirer", exact: true }).click();
    await status(page, "Liste des joueur·euses mise à jour.");
    state = await drain();
    expect(members(state)).not.toContain(player.id);
  });
});

test.describe("an admin", () => {
  test.use({ asAdmin: true });

  test("creates a category on Discord, recounts it and stops tracking it", async ({ page }) => {
    await page.goto("/admin/channels/new");
    await loaded(page);
    await page.getByLabel("Type").selectOption("campaign");
    await page.getByRole("button", { name: "Créer la catégorie Discord" }).click();
    await expect(page.getByText("Catégorie Discord créée.")).toBeVisible();

    const { journal, channels } = await discordState();
    const created = journal.filter(
      (entry) => entry.method === "POST" && entry.path.endsWith("/channels") && entry.body.type === CATEGORY,
    );
    expect(created).toHaveLength(1);
    const category = channels.find((channel) => channel.name === created[0].body.name);
    const row = page
      .getByRole("row")
      .filter({ has: page.getByRole("cell", { name: category!.id, exact: true }) });
    await row.getByRole("link", { name: `Éditer la catégorie ${category!.id}` }).click();
    await loaded(page);
    await page.getByLabel("Taille (nombre de salons)").fill("7");
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Catégorie mise à jour.")).toBeVisible();
    await page.getByRole("button", { name: "Recompter les salons" }).click();
    await expect(page.getByText(/catégorie\(s\) corrigée\(s\)/)).toBeVisible();
    await row.getByRole("link", { name: `Éditer la catégorie ${category!.id}` }).click();
    await loaded(page);
    await expect(page.getByLabel("Taille (nombre de salons)")).toHaveValue("0");

    await page.goto("/admin/channels/");
    await row.getByRole("button", { name: `Supprimer la catégorie ${category!.id}` }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("Catégorie supprimée.")).toBeVisible();
    // Not deleted on Discord: only forgotten.
    expect((await discordState()).channels.map((channel) => channel.id)).toContain(category!.id);
  });

  test("writes in the channels of the games found", async ({ page }) => {
    test.slow();
    const { discordGames, gm } = seed();
    const { slug } = discordGames.direct;
    const channel = channelOf(await discordState(), slug);
    await page.goto(`/admin/games/?q=${slug}`);
    await loaded(page);
    await page.getByRole("button", { name: "Écrire dans les salons" }).click();
    const dialog = page.getByRole("dialog", { name: "Écrire dans les salons" });
    await expect(dialog.getByRole("button", { name: "Envoyer dans 1 salon" })).toBeEnabled();
    for (const theme of ["dark", "light"]) {
      await page.evaluate((value) => (document.documentElement.dataset.theme = value), theme);
      await expectAccessible(page);
    }
    await dialog.getByLabel("Message").fill("E2E Cette partie est-elle en cours ?");
    await dialog.getByRole("button", { name: "Envoyer dans 1 salon" }).click();
    await expect(page.getByText("Message en cours d'envoi dans 1 salon.")).toBeVisible();
    const sent = (await drain()).messages.filter((message) => message.channel_id === channel.id).at(-1);
    expect(sent?.content).toContain("E2E Cette partie est-elle en cours ?");
    expect(sent?.content).toContain(`<@${gm.id}>`);
  });

  test("sends a message, edits it and deletes it", async ({ page }) => {
    const { posts } = seed().discordChannels;
    const label = "E2E Admin Salon Discord";
    await runJob("refresh_discord_directory"); // the server's channels, offered by name
    await page.goto("/admin/discord/channels/new");
    await page.getByLabel("Nom").fill(label);
    await page.getByLabel("Salon Discord").selectOption(posts);
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Salon ajouté.")).toBeVisible();

    await page.getByRole("link", { name: "Composer un message" }).click();
    await loaded(page);
    await page.getByRole("combobox", { name: "Salon" }).selectOption({ label });
    await page.getByLabel("Contenu").fill("E2E Soirée vendredi");
    await page.getByRole("button", { name: "Envoyer" }).click();
    await expect(page.getByText("Message envoyé.")).toBeVisible();
    const sent = async () =>
      (await discordState()).messages.filter((message) => message.content?.startsWith("E2E Soirée"));
    const [message] = await sent();
    expect(message).toMatchObject({ channel_id: posts, content: "E2E Soirée vendredi" });

    const row = page.getByRole("row").filter({ hasText: "E2E Soirée vendredi" });
    await row.getByRole("link", { name: /^Éditer/ }).click();
    await loaded(page);
    await page.getByLabel("Contenu").fill("E2E Soirée samedi");
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Message mis à jour.")).toBeVisible();
    expect(await sent()).toMatchObject([{ id: message.id, content: "E2E Soirée samedi" }]);

    const edited = page.getByRole("row").filter({ hasText: "E2E Soirée samedi" });
    await edited.getByRole("button", { name: /^Supprimer/ }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(edited).toHaveCount(0);
    expect(await sent()).toEqual([]);

    await page.goto("/admin/discord/");
    await page.getByRole("button", { name: `Supprimer le salon ${label}` }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("Salon retiré.")).toBeVisible();
  });
});

test.describe("the Discord login", () => {
  /** Discord's consent page, accepted at once by a member of the fake server. */
  async function consentAs(page: Page, userId: string): Promise<void> {
    // The app's own redirection: Playwright does not route the request it leads to.
    await page.route("**/api/v1/auth/discord/login/**", async (route) => {
      const response = await route.fetch({ maxRedirects: 0 });
      const { location, ...headers } = response.headers();
      const asked = new URL(location);
      expect(asked.hostname).toBe("discord.com");
      const callback = new URL(asked.searchParams.get("redirect_uri")!);
      callback.searchParams.set("code", userId);
      callback.searchParams.set("state", asked.searchParams.get("state")!);
      await route.fulfill({ status: 302, headers: { ...headers, location: callback.href } });
    });
  }

  test("a member logs in for the first time, back on the page they left", async ({ page }) => {
    const { newcomer } = seed();
    await consentAs(page, newcomer.id);
    await page.goto("/annonces/?open=on");
    await expect(page.locator("#loginButton")).toHaveAttribute("href", /annonces/);
    await page.locator("#loginButton").click();
    await expect(page.getByRole("button", { name: "Menu utilisateur" })).toBeVisible();
    await expect(page).toHaveURL("/annonces/?open=on");
    await page.reload();
    await expect(page.getByRole("button", { name: "Menu utilisateur" })).toBeVisible();
  });

  test("someone without the player role is refused", async ({ page }) => {
    const { stranger } = seed();
    await consentAs(page, stranger.id);
    await page.goto("/annonces/");
    await expect(page.locator("#loginButton")).toHaveAttribute("href", /annonces/);
    await page.locator("#loginButton").click();
    const alert = page
      .getByRole("alert")
      .filter({ hasText: `en tant que ${stranger.name} (@${stranger.username})` });
    await expect(alert).toContainText("n'est pas joueur sur le serveur Discord du club");
    await expect(alert.getByRole("link")).toHaveAttribute("href", /^https:\/\/discord\.gg\//);
    await expect(page.locator("#loginButton")).toBeVisible();
  });
});

test.describe("slash commands", () => {
  /** What a deferred command answered once its work is done. */
  async function followup(token: string): Promise<string | undefined> {
    let content: string | undefined;
    await expect
      .poll(async () => {
        content = (await discordState()).followups.find((sent) => sent.token === token)?.content;
        return content;
      })
      .toBeDefined();
    return content;
  }

  test("only Discord's signed requests are answered", async () => {
    expect((await interact({ type: 1 }, { signed: false })).status).toBe(401);
    const handshake = await interact({ type: 1 });
    expect(handshake.status).toBe(200);
    expect(await handshake.json()).toEqual({ type: 1 });
  });

  test("a player reads their badges and their agenda, for their eyes only", async () => {
    const { player } = seed();
    const badges = await (await interact(slashCommand("badges", player))).json();
    expect(badges.data.flags).toBe(64); // ephemeral
    expect(badges.data.content).toContain(`Badges de ${player.name}`);
    expect(badges.data.content).toContain("Badge OS ×7");

    const agenda = await (await interact(slashCommand("mon-agenda", player))).json();
    expect(agenda.type).toBe(4);
    expect(agenda.data.content).not.toBe("");
  });

  test("an admin lets a member in: the role, and nothing posted", async () => {
    const { admin, player, stranger: member } = seed();
    const welcome = (by: { id: string; name: string }) => {
      const command = slashCommand("accueillir", by, { membre: member.id, tranche: "18+" });
      const account = { id: member.id, username: member.name, global_name: member.name };
      const resolved = { users: { [member.id]: account }, members: { [member.id]: { roles: [] } } };
      return { ...command, data: { ...(command.data as object), resolved } };
    };
    const refused = welcome(player);
    await interact(refused);
    expect(await followup(refused.token)).toContain("Seul·es les admins");

    const done = welcome(admin);
    await interact(done);
    expect(await followup(done.token)).toContain("Rien n'a été posté");
    const state = await drain();
    // Other scenarios post meanwhile: nothing about this member, rather than a count.
    const about = (text = "") => text.includes(member.id) || text.includes(member.name);
    expect(state.messages.filter((message) => about(message.content) || about(JSON.stringify(message.embeds ?? [])))).toHaveLength(0);
    const role = state.roles.find((known) => known.name === "E2E Joueur");
    expect(rolesOf(state, member.id)).toEqual([role?.id]);
  });

  test("an admin lets a member in from their presentation, through a form", async () => {
    const { admin, stranger: member, discordChannels } = seed();
    const presentation = await writeMessage(discordChannels.posts, member, "Bonjour, j'ai 30 ans et je joue depuis 10 ans");

    const opened = await (await interact(messageCommand("Accueillir", admin, presentation))).json();
    expect(opened.type).toBe(9); // a form
    const fields = opened.data.components.map((field: { component: Record<string, unknown> }) => field.component);
    expect(fields[0].default_values).toEqual([{ id: member.id, type: "user" }]);

    const account = { id: member.id, username: member.name, global_name: member.name };
    const sent = component(opened.data.custom_id, admin, {
      inputs: [
        { custom_id: "membre", values: [member.id] },
        { custom_id: "tranche", values: ["18+"] },
      ],
    }) as { token: string; data: object };
    const resolved = { users: { [member.id]: account }, members: { [member.id]: { roles: [] } } };
    expect((await (await interact({ ...sent, data: { ...sent.data, resolved } })).json()).type).toBe(5); // deferred
    expect(await followup(sent.token)).toContain("Rien n'a été posté");
    const state = await drain();
    const role = state.roles.find((known) => known.name === "E2E Joueur");
    expect(rolesOf(state, member.id)).toContain(role?.id);
  });

  test.describe("in a game's channel", () => {
    test.use({ asGm: true });

    test("its GM adds a session, the page and the channel show it; a player may not", async ({ page }) => {
      const { discordGames, gm, player } = seed();
      const { slug } = discordGames.direct;
      // Published without roles ("without roles" above).
      const channel = channelOf(await discordState(), slug);

      const refused = slashCommand("ajouter-session", player, { debut: "14/03/2099 20:30" }, channel.id);
      expect((await (await interact(refused)).json()).type).toBe(5); // deferred
      expect(await followup(refused.token)).toBe("Seul·e le·a MJ de l'annonce peut faire cette opération.");

      const added = slashCommand("ajouter-session", gm, { debut: "14/03/2099 20:30", duree: "2h" }, channel.id);
      expect((await (await interact(added)).json()).type).toBe(5);
      expect(await followup(added.token)).toBe("Session ajoutée.");

      const state = await drain();
      expect(titles(state, channel.id).at(-1)).toBe("Nouvelle session prévue");
      await openGame(page, slug);
      const sessions = page.getByRole("region", { name: "Sessions" });
      await expect(sessions).toContainText("samedi 14/03/2099 20:30 — 22:30 (2h)");
    });

    test("its GM pauses the campaign and resumes it, from Discord then from the page", async ({ page }) => {
      test.slow(); // three `flask` commands, six accessibility checks
      const { discordGames, gm, player } = seed();
      const { slug } = discordGames.direct;
      const channel = channelOf(await discordState(), slug);

      const paused = slashCommand("pause", gm, { jusquau: "31/01/2099" }, channel.id);
      await interact(paused);
      expect(await followup(paused.token)).toContain("Campagne en pause");
      let state = await drain();
      expect(titles(state, channel.id).at(-1)).toBe("Campagne en pause jusqu'au 31/01/2099");
      const told = state.messages.filter((message) => message.channel_id === channel.id).at(-1);
      expect(told?.components?.[0]?.components[0]?.label).toBe("Reprendre la campagne");

      await openGame(page, slug);
      const banner = page.getByText("Campagne en pause jusqu'au 31 janvier 2099.");
      await expect(banner).toBeVisible();
      for (const theme of ["dark", "light"]) {
        await page.evaluate((value) => (document.documentElement.dataset.theme = value), theme);
        await expectAccessible(page);
        await page.getByRole("button", { name: "Changer la date" }).click();
        const dialog = page.getByRole("dialog", { name: "Modifier la pause" });
        await expect(dialog.getByLabel("Reprise le")).toHaveValue("2099-01-31");
        await expectAccessible(page);
        await dialog.getByRole("button", { name: "Annuler" }).click();
      }

      const refused = buttonClick("game:resume", player, channel.id);
      await interact(refused);
      expect(await followup(refused.token)).toBe("Seul·e le·a MJ de l'annonce peut faire cette opération.");
      const resumed = buttonClick("game:resume", gm, channel.id);
      expect((await (await interact(resumed)).json()).type).toBe(5);
      expect(await followup(resumed.token)).toContain("La campagne reprend");
      state = await drain();
      expect(titles(state, channel.id).slice(-2)).toEqual(["Pause terminée", "La campagne reprend"]);

      await openGame(page, slug);
      await expect(page.getByText(/^\s*Campagne en pause/)).toHaveCount(0); // not the closed dialog's title
      await page.getByRole("button", { name: "Gérer l'annonce" }).click();
      await expectAccessible(page);
      await page.getByRole("button", { name: "Mettre en pause" }).click();
      const dialog = page.getByRole("dialog", { name: "Mettre la campagne en pause" });
      await dialog.getByRole("button", { name: "Mettre en pause" }).click();
      await status(page, "Campagne en pause.");
      await page.getByRole("button", { name: "Reprendre", exact: true }).click();
      await status(page, "La campagne a repris.");
      await expect(page.getByRole("button", { name: "Reprendre", exact: true })).toHaveCount(0);
      await drain();
    });
  });
});

test.describe("the scheduler", () => {
  test.use({ asGm: true });

  test("reminds the channel of a session a day ahead, once", async ({ page }) => {
    test.slow(); // seven `flask` commands, each starting the app in the back container
    const { slug } = seed().discordGames.direct;
    const channel = channelOf(await discordState(), slug);
    await openGame(page, slug);
    await page.getByRole("button", { name: "Ajouter une session" }).click();
    const form = page.getByRole("form", { name: "Ajouter une session" });
    // Days ahead: no reminder yet, the add-session message is enough.
    const day = new Date(Date.now() + 5 * 86_400_000).toISOString().slice(0, 10);
    await form.getByLabel("Date").fill(day);
    await form.getByLabel("Début").fill("20:30");
    await form.getByLabel("Durée").fill("3h");
    await form.getByRole("button", { name: "Ajouter" }).click();
    await status(page, "Session ajoutée.");
    let state = await runJob("send_session_reminders");
    expect(titles(state, channel.id).at(-1)).toBe("Nouvelle session prévue");
    // Counted from here: a retry finds the first attempt's reminder in the channel.
    const reminders = (current: DiscordState) =>
      titles(current, channel.id).filter((title) => title === "Rappel de session").length;
    const before = reminders(state);

    sessionSoon(slug);
    state = await runJob("send_session_reminders");
    expect(titles(state, channel.id).at(-1)).toBe("Rappel de session");
    expect(reminders(state)).toBe(before + 1);
    expect(reminders(await runJob("send_session_reminders"))).toBe(before + 1); // not twice
  });
});

/** Act as the player, in a browser of their own. */
function asPlayer(browser: Browser, run: (page: Page) => Promise<void>): Promise<void> {
  return inBrowserOf(browser, "player", run);
}

/** Act as the admin, in a browser of their own. */
function asAdmin(browser: Browser, run: (page: Page) => Promise<void>): Promise<void> {
  return inBrowserOf(browser, "admin", run);
}

function setDirectPermissions(browser: Browser, on: boolean): Promise<void> {
  return asAdmin(browser, async (page) => {
    await page.goto("/admin/settings/");
    await loaded(page);
    await page.getByLabel("Utiliser les permissions directes").setChecked(on);
    await page.locator("#operational-form").getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Paramètres mis à jour.")).toBeVisible();
  });
}

test.describe("the admins' todo", () => {
  test.use({ asAdmin: true });
  const TITLE = "E2E Admin Préparer la convention";
  /** The admin role (DISCORD_ADMIN_ROLE_ID in docker-compose.e2e.yml), which Discord sends with each click. */
  const ADMIN = { roles: ["100000000000000034"] };

  /** The task's message in the admins' channel. */
  const posted = (state: DiscordState, title = TITLE) =>
    state.messages.filter(
      (message) => message.channel_id === seed().discordChannels.admin && message.embeds?.[0]?.title === title,
    );
  const buttonId = (state: DiscordState, label: string) =>
    posted(state)[0].components![0].components.find((button) => button.label === label)!.custom_id!;

  /** Check the page as it stands, an open dialog included: a reload would close it. */
  async function accessibleInBothThemes(page: Page): Promise<void> {
    // Down the page, the sticky navbar hides part of the controls from axe.
    await page.evaluate(() => scrollTo({ top: 0, behavior: "instant" }));
    for (const theme of ["dark", "light"]) {
      await page.evaluate((value) => (document.documentElement.dataset.theme = value), theme);
      await expectAccessible(page);
    }
  }

  test("a task lives on the page and in the admins' channel, both ways", async ({ page }) => {
    test.slow(); // eight accessibility checks
    const { admin, player } = seed();
    await page.goto("/admin/todo/");
    await loaded(page);
    await page.getByRole("button", { name: "Nouvelle tâche" }).click();
    const form = page.getByRole("dialog", { name: "Nouvelle tâche" });
    await form.getByLabel("Titre").fill(TITLE);
    await form.getByLabel("Date limite").fill("2020-01-01");
    await form.getByLabel(/Sous-tâches/).fill("Réserver la salle\nImprimer les affiches");
    await accessibleInBothThemes(page);
    await form.getByRole("button", { name: "Créer la tâche" }).click();
    const card = page.getByRole("article", { name: TITLE });
    await expect(card).toContainText("en retard de");

    // Posted once, with its buttons; the page's change edits the same message.
    let state = await drain();
    const [message, ...others] = posted(state);
    expect(others).toEqual([]);
    await card.getByRole("checkbox", { name: "Réserver la salle" }).check();
    await expect(page.getByText("Sous-tâche cochée.")).toBeVisible();
    state = await drain();
    expect(posted(state)[0].id).toBe(message.id);
    expect(posted(state)[0].embeds![0].description).toContain("☑ Réserver la salle");

    // Someone who is not an admin gets nothing from the buttons.
    const refused = await (await interact(component(buttonId(state, "Prendre"), player))).json();
    expect(refused).toMatchObject({ type: 4, data: { flags: 64 } });

    // Taken from Discord, then commented in its form: the page shows both.
    const taken = await (await interact(component(buttonId(state, "Prendre"), admin, ADMIN))).json();
    expect(taken.type).toBe(7);
    const commenting = buttonId(state, "Commenter");
    const modal = await (await interact(component(commenting, admin, ADMIN))).json();
    expect(modal.type).toBe(9);
    const field = modal.data.components[0].component;
    await interact(
      component(modal.data.custom_id, admin, { ...ADMIN, inputs: [{ ...field, value: "J'appelle la mairie" }] }),
    );
    await page.reload();
    await loaded(page);
    await expect(page.getByRole("region", { name: "En cours" }).getByRole("article", { name: TITLE })).toBeVisible();
    await expect(card).toContainText("J'appelle la mairie");

    // The message's link unfolds the task.
    const { pathname, search } = new URL(posted(state)[0].embeds![0].url!);
    await page.goto(pathname + search);
    await loaded(page);
    await expect(card.getByRole("list", { name: `Journal de ${TITLE}` })).toContainText("a pris la tâche");
    await expect(card.getByRole("heading", { name: TITLE })).toBeFocused();
    await accessibleInBothThemes(page);

    // Finished with a subtask left, once recalled; its message goes.
    await card.getByRole("button", { name: "Terminer" }).click();
    const recall = page.getByRole("dialog", { name: "Il reste des sous-tâches" });
    await expect(recall).toContainText("Imprimer les affiches");
    await accessibleInBothThemes(page);
    await recall.getByRole("button", { name: "Terminer quand même" }).click();
    await expect(page.getByText(`« ${TITLE} » est terminée.`)).toBeVisible();
    expect(posted(await drain())).toEqual([]);

    // Found again in the journal.
    await page.getByRole("button", { name: /^Journal \(/ }).click();
    await loaded(page);
    await expect(card).toContainText("Terminée par Vous");
    await accessibleInBothThemes(page);
  });

  test("a member saying they are a minor opens nothing until an admin agrees", async ({ page, browser }) => {
    test.slow(); // six accessibility checks
    const { player, discordChannels } = seed();
    const title = `Se déclare dans la tranche 15-17 ans : ${player.name}`;
    const mayRead = (state: DiscordState) =>
      state.channels
        .find((channel) => channel.id === discordChannels.helpline)!
        .permission_overwrites.some((overwrite) => overwrite.id === player.id);

    await asPlayer(browser, async (own) => {
      await own.goto("/profil/");
      await loaded(own);
      await own.getByRole("button", { name: "Modifier mes infos" }).click();
      await own.getByLabel("Tranche d'âge", { exact: true }).selectOption({ label: "15-17 ans" });
      await accessibleInBothThemes(own);
      await own.getByRole("button", { name: "Enregistrer" }).click();
      await expect(own.getByText("Les admins vérifieront votre tranche d'âge.")).toBeVisible();
      await own.getByRole("button", { name: "Modifier mes infos" }).click();
      await expect(own.getByText("Vous avez indiqué être dans la tranche")).toBeVisible();
      await accessibleInBothThemes(own);
    });
    let state = await drain();
    expect(mayRead(state)).toBe(false);
    expect(posted(state, title)).toHaveLength(1);

    // From the task to the member's page, where recording it opens the channel.
    await page.goto("/admin/todo/");
    await loaded(page);
    const card = page.getByRole("article", { name: title });
    await expect(card).toContainText("Âge à valider");
    await accessibleInBothThemes(page);
    await card.getByRole("link", { name: "Ouvrir sa fiche" }).click();
    await loaded(page);
    const age = page.getByRole("region", { name: "Tranche d'âge" });
    await age.getByRole("combobox").selectOption("15-17");
    await age.getByRole("button").click();
    await expect(age.getByText("Tranche d'âge enregistrée.")).toBeVisible();
    state = await drain();
    expect(mayRead(state)).toBe(true);
    expect(posted(state, title)).toEqual([]);
  });

  test("a member asks for the GM role, an admin gives it from the task", async ({ page }) => {
    test.slow(); // four accessibility checks
    const { stranger: member } = seed();
    const roleId = (name: string) => discordState().then((s) => s.roles.find((role) => role.name === name)!.id);
    const [playerRole, gmRole] = [await roleId("E2E Joueur"), await roleId("E2E MJ")];
    const ask = async () => {
      const command = slashCommand("role-mj", member);
      const who = { ...(command.member as object), roles: [playerRole] };
      expect((await (await interact({ ...command, member: who })).json()).type).toBe(5);
      let content: string | undefined;
      await expect
        .poll(async () => {
          content = (await discordState()).followups.find((sent) => sent.token === command.token)?.content;
          return content;
        })
        .toBeDefined();
      return content;
    };
    expect(await ask()).toContain("donné par les admins");

    await page.goto("/admin/settings/");
    await loaded(page);
    await page.getByLabel("Comment l'obtenir").selectOption("request");
    await page.locator("#operational-form").getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Paramètres mis à jour.")).toBeVisible();
    await accessibleInBothThemes(page);

    expect(await ask()).toContain("transmise aux admins");
    const title = `Demande le rôle MJ : ${member.name}`;
    let state = await drain();
    expect(posted(state, title)[0].components![1].components[0].label).toBe("Donner le rôle");
    expect(rolesOf(state, member.id)).not.toContain(gmRole);

    await page.goto("/admin/todo/");
    await loaded(page);
    const card = page.getByRole("article", { name: title });
    await expect(card).toContainText("Demande du rôle MJ");
    await accessibleInBothThemes(page);
    await card.getByRole("button", { name: "Donner le rôle" }).click();
    await expect(page.getByText(`${member.name} reçoit le rôle MJ`)).toBeVisible();
    state = await drain();
    expect(rolesOf(state, member.id)).toContain(gmRole);
    expect(posted(state, title)).toEqual([]);
  });

  test("an admin asks for a decision, the admins vote, the result is posted and listed", async ({ page }) => {
    test.slow(); // two accessibility checks
    const { admin, player, gm, volunteer, discordChannels } = seed();
    const subject = "E2E Admin Aller à la convention";
    const inChannel = (state: DiscordState) =>
      state.messages.filter((message) => message.channel_id === discordChannels.decisions);
    const command = (by: { id: string; name: string }, roles: string[]) => {
      const sent = slashCommand("decision", by);
      return { ...sent, member: { ...(sent.member as object), roles } };
    };
    const click = async (customId: string, by: { id: string; name: string }) =>
      (await interact(component(customId, by, ADMIN))).json();

    const refused = await (await interact(command(player, []))).json();
    expect(refused).toMatchObject({ type: 4, data: { flags: 64 } });
    const form = await (await interact(command(admin, ADMIN.roles))).json();
    expect(form.type).toBe(9);
    const typed: Record<string, string> = { subject, detail: "Le club tient un stand." };
    const inputs = form.data.components.map(({ component: field }: { component: { custom_id: string } }) => ({
      ...field,
      ...(typed[field.custom_id] ? { value: typed[field.custom_id] } : {}),
    }));
    const asked = await (await interact(component(form.data.custom_id, admin, { ...ADMIN, inputs }))).json();
    expect(asked.data.content).toContain(discordChannels.decisions);

    const [question] = inChannel(await drain());
    expect(question.content).toContain(`<@&${ADMIN.roles[0]}>`);
    expect(question.embeds![0].title).toBe(subject);
    expect(question.embeds![0].description).toContain("au moins 2/3 des votes");
    const button = (label: string) =>
      question.components!.flatMap((row) => row.components).find((each) => each.label === label)!.custom_id!;
    await click(button("Pour"), admin);
    await click(button("Pour"), gm);
    await click(button("Pour"), volunteer);
    const changed = await click(button("Contre"), volunteer);
    expect(changed.type).toBe(7);
    expect(changed.data.embeds[0].description).toContain(`**Contre (1)** : <@${volunteer.id}>`);

    // Its author alone closes it, once confirmed.
    expect((await click(button("Clore maintenant"), gm)).data.content).toContain("Seule la personne");
    const confirm = await click(button("Clore maintenant"), admin);
    expect((await click(confirm.data.components[0].components[0].custom_id, admin)).data.content).toContain("Vote clos");
    const [closed, result] = inChannel(await drain());
    expect(closed.id).toBe(question.id);
    expect(closed.components).toEqual([]);
    expect(result.message_reference?.message_id).toBe(question.id);
    expect(result.embeds![0].title).toBe(`Décision actée : ${subject}`);

    await page.goto("/admin/decisions/");
    await loaded(page);
    const card = page.getByRole("article", { name: subject });
    await expect(card).toContainText("Actée");
    await expect(card).toContainText(volunteer.name);
    await accessibleInBothThemes(page);

    // A vote miscounted: any admin corrects it, saying why; the outcome is counted again and announced.
    await card.getByRole("button", { name: /Corriger les votes/ }).click();
    const edition = page.getByRole("dialog", { name: "Corriger les votes" });
    await edition.getByLabel(gm.name, { exact: true }).selectOption("against");
    await edition.getByLabel("Pourquoi vous corrigez les votes").fill(`${gm.name} avait voté Contre`);
    await accessibleInBothThemes(page);
    await edition.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText(`Les votes de « ${subject} » sont corrigés et recomptés.`)).toBeVisible();
    await expect(card).toContainText("Rejetée");
    await expect(card.locator("[data-details-toggle]")).toHaveText("Modifications (1)");
    const [edited, , corrected] = inChannel(await drain());
    expect(edited.embeds![0].description).toContain(`${gm.name} avait voté Contre`);
    expect(corrected.message_reference?.message_id).toBe(question.id);
    expect(corrected.embeds![0].title).toBe(`Résultat corrigé : ${subject}`);
  });

  test("an admin asks for a decision from QuestMaster, then changes it: the votes are cast again", async ({ page }) => {
    const { admin, discordChannels } = seed();
    const subject = "E2E Admin Ouvrir le mardi";
    const inChannel = (state: DiscordState) =>
      state.messages.filter((message) => message.channel_id === discordChannels.decisions && message.embeds?.[0]?.title?.includes(subject));

    await page.goto("/admin/decisions/");
    await loaded(page);
    await page.getByRole("button", { name: /Demander une décision/ }).click();
    const asking = page.getByRole("dialog", { name: "Demander une décision" });
    await asking.getByLabel("Sujet").fill(subject);
    await asking.getByLabel("Ce qui est décidé si c'est acté").fill("Une table de plus le mardi.");
    await asking.getByRole("button", { name: "Demander" }).click();
    await expect(page.getByText(`« ${subject} » est demandée`)).toBeVisible();
    const [question] = inChannel(await drain());
    const pour = question.components!.flatMap((row) => row.components).find((each) => each.label === "Pour")!;
    await interact(component(pour.custom_id!, admin, ADMIN));

    await page.reload();
    await loaded(page);
    const card = page.getByRole("article", { name: subject });
    await expect(card).toContainText("Pour (1)");
    await card.getByRole("button", { name: /Modifier/ }).click();
    const edition = page.getByRole("dialog", { name: "Modifier la décision" });
    await edition.getByLabel("Ce qui est décidé si c'est acté").fill("Deux tables de plus le mardi.");
    await expect(edition.getByText("Pourquoi")).toHaveCount(0);
    await edition.getByLabel("Réinitialiser les votes").check();
    await expect(edition.getByRole("status")).toHaveText("Le vote sera remis à zéro à l'enregistrement.");
    await accessibleInBothThemes(page);
    await edition.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("le bot demande aux admins de revoter")).toBeVisible();
    await expect(card).toContainText("Pour (0)");

    const [updated, revote] = inChannel(await drain());
    expect(updated.embeds![0].description).toContain("Deux tables de plus le mardi.");
    expect(updated.embeds![0].description).toContain(`**Modifiée par** <@${admin.id}>`);
    expect(revote.content).toContain(`<@&${ADMIN.roles[0]}>`);
    expect(revote.message_reference?.message_id).toBe(question.id);
    expect(revote.embeds![0].title).toBe(`Décision modifiée : ${subject}`);
  });

  test("an article made from a template is announced once it is online, and only once", async ({ page }) => {
    const { discordChannels } = seed();
    const name = "E2E Admin Convention";
    const announced = (state: DiscordState) =>
      state.messages.filter((message) => message.channel_id === discordChannels.news && message.embeds?.[0]?.title?.startsWith(name));
    const save = () => page.getByRole("button", { name: "Enregistrer", exact: true }).click();

    await page.goto("/admin/site/templates/new");
    await loaded(page);
    await page.getByLabel("Nom du modèle").fill(name);
    await page.locator("#title").fill(`${name} {moi}`);
    await page.locator("#excerpt").fill("Le club y était en {mois} {annee}.");
    await page.getByLabel(/Annoncer sur Discord/).check();
    await save();
    await expect(page.getByText("{moi} n'est pas un repère connu (le titre)")).toBeVisible();
    await page.locator("#title").fill(`${name} {annee}`);
    await save();
    await expect(page.getByText("Modèle créé.")).toBeVisible();

    await page.goto("/admin/site/posts/new");
    await loaded(page);
    await page.getByLabel("Modèle", { exact: true }).selectOption({ label: name });
    const month = page.getByLabel("Mois raconté");
    await month.selectOption({ index: 12 });
    const year = (await month.inputValue()).slice(0, 4);
    await page.getByRole("button", { name: "Remplir l'article" }).click();
    await expect(page.locator("#title")).toHaveValue(`${name} ${year}`);
    await expect(page.locator("#announce")).toBeChecked();
    await save();
    await expect(page.getByText("Actualité créée.")).toBeVisible();
    expect(announced(await runJob("announce_posts"))).toEqual([]); // a draft stays quiet

    await page.getByLabel("Statut").selectOption({ label: "Publié" });
    await save();
    await expect(page.getByText("Actualité enregistrée.")).toBeVisible();
    const [message, ...others] = announced(await runJob("announce_posts"));
    expect(others).toEqual([]);
    expect(message.embeds![0].url).toContain("/actualites/e2e-admin-convention-");
    expect(message.embeds![0].description).toContain(year);
    expect(announced(await runJob("announce_posts"))).toHaveLength(1);

    await page.reload();
    await expect(page.getByText("Annoncé sur Discord le")).toBeVisible();
    await expect(page.getByRole("link", { name: "Enregistrer comme modèle" })).toBeVisible();
    await accessibleInBothThemes(page);

    // Gone again: an empty article left online would be the public site's latest (e2e/site/).
    const title = `${name} ${year}`;
    await page.goto("/admin/site/posts/");
    await loaded(page);
    await page.getByRole("combobox", { name: "Rechercher dans la liste" }).fill(title);
    await page.getByRole("button", { name: "Rechercher" }).click();
    await page.getByRole("button", { name: `Supprimer ${title}` }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer" }).click();
    await expect(page.getByText("Actualité supprimée.")).toBeVisible();
  });

  test("a member's message becomes a task, and is answered once it is finished", async ({ page }) => {
    test.slow(); // four accessibility checks
    const { admin, player, discordChannels } = seed();
    const title = "E2E Admin Corriger mon badge";
    const command = "Ajouter à la todo";
    const asked = await writeMessage(discordChannels.posts, player, `${title}\nMerci !`);
    const current = (state: DiscordState) => state.messages.find((message) => message.id === asked.id);

    // Anyone sees the command in the Apps menu: the admins alone get its form.
    const refused = await (await interact(messageCommand(command, player, asked))).json();
    expect(refused).toMatchObject({ type: 4, data: { flags: 64 } });
    const form = await (await interact(messageCommand(command, admin, asked, ADMIN.roles))).json();
    expect(form.type).toBe(9);
    const inputs = form.data.components.map(({ component: input }: { component: Record<string, unknown> }) =>
      input.custom_id === "take" ? { ...input, values: ["take"] } : input,
    );
    await interact(component(form.data.custom_id, admin, { ...ADMIN, inputs }));
    let state = await drain();
    expect(posted(state, title)[0].embeds![0].description).toContain("Merci !");
    expect(current(state)?.reactions).toEqual(["👀"]);
    const again = await (await interact(messageCommand(command, admin, asked, ADMIN.roles))).json();
    expect(again.data.content).toContain("déjà");

    // What I usually answer.
    await page.goto("/admin/todo/");
    await loaded(page);
    await page.getByRole("button", { name: "Régler ma réponse" }).click();
    const usual = page.getByRole("dialog", { name: "Ma réponse" });
    await usual.getByLabel("Mon message (facultatif)").fill("Et voilà !");
    await usual.getByLabel(/Lien de mon GIF/).fill("https://exemple.invalid/dragon.gif");
    await accessibleInBothThemes(page);
    await usual.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText("Votre réponse est enregistrée.")).toBeVisible();

    // Proposed when finishing, changed for this one.
    const card = page.getByRole("article", { name: title });
    await card.getByRole("button", { name: "Terminer" }).click();
    const finish = page.getByRole("dialog", { name: `Terminer et répondre à ${player.name}` });
    await expect(finish.getByLabel("Message (facultatif)")).toHaveValue("Et voilà !");
    await accessibleInBothThemes(page);
    await finish.getByLabel("Message (facultatif)").fill("Badge corrigé !");
    await finish.getByRole("button", { name: "Terminer", exact: true }).click();
    await expect(page.getByText(`le bot répond à ${player.name}.`)).toBeVisible();

    state = await drain();
    expect(posted(state, title)).toEqual([]);
    const answers = state.messages.filter((message) => message.message_reference?.message_id === asked.id);
    expect(answers).toHaveLength(1);
    expect(answers[0].embeds).toMatchObject([
      { author: { name: admin.name }, description: "Badge corrigé !", image: { url: "https://exemple.invalid/dragon.gif" } },
    ]);
  });

  test("a template prepares a system request, created from Discord", async ({ page }) => {
    test.slow(); // four accessibility checks
    const { admin, player, discordChannels } = seed();
    const name = "E2E Admin Mausritter";
    const keyword = "e2e-mausritter";

    await page.goto("/admin/todo/");
    await loaded(page);
    await page.getByRole("link", { name: "Modèles" }).click();
    await page.getByRole("link", { name: "Nouveau modèle" }).click();
    await page.getByLabel("Nom", { exact: true }).fill("E2E Admin Système");
    await page.getByLabel("Mots-clés, un par ligne").fill(keyword);
    await page.getByLabel("Sous-tâches, une par ligne").fill("Créer le système\nPrévenir les MJ");
    await page.getByLabel("Texte du bouton").fill("Créer le système");
    await page.getByLabel("Adresse du bouton").fill("/admin/systems/new?tache={tache}");
    await accessibleInBothThemes(page);
    await page.getByRole("button", { name: "Enregistrer" }).click();
    const row = page.getByRole("row", { name: /E2E Admin Système/ });
    await expect(row).toContainText(keyword);

    // The form proposes the subtasks; the task quotes the message.
    const title = `E2E Admin ${keyword} ?`;
    const asked = await writeMessage(discordChannels.posts, player, `${title}\nle jeu « ${name} » https://exemple.org/m`, [
      { filename: "couverture.png", url: "http://discord:8200/cdn/picture.png", content_type: "image/png" },
    ]);
    const form = await (await interact(messageCommand("Ajouter à la todo", admin, asked, ADMIN.roles))).json();
    const inputs = form.data.components.map((field: { component: Record<string, unknown> }) => field.component);
    await interact(component(form.data.custom_id, admin, { ...ADMIN, inputs }));
    const state = await drain();
    expect(posted(state, title)[0].embeds![0].description).toContain("☐ Prévenir les MJ");

    // Its button leads to the creation page, the name and the address guessed from the message.
    const own = posted(state, title)[0].components![1].components[0];
    expect(own.label).toBe("Créer le système");
    const { pathname, search } = new URL(own.url!);
    await page.goto(pathname + search);
    await expect(page.getByLabel("Nom", { exact: true })).toHaveValue(name);
    await expect(page.getByLabel(/Lien de référence/)).toHaveValue("https://exemple.org/m");
    await expect(page.getByRole("radio", { name: "Image 1 du message" })).toBeChecked();
    await expect(page.locator('img[src^="data:"]')).toHaveJSProperty("naturalWidth", 1);
    await accessibleInBothThemes(page);
    await page.getByRole("button", { name: "Enregistrer" }).click();

    // Back to the task, told of it.
    const card = page.getByRole("article", { name: title });
    await expect(card.getByRole("checkbox", { name: "Créer le système" })).toBeChecked();
    await expect(card.getByRole("blockquote")).toContainText(name);
    await accessibleInBothThemes(page);
    await card.getByRole("link", { name: "Compléter le système" }).click();
    await expect(page.getByLabel("Nom", { exact: true })).toHaveValue(name);
    await expect(page.getByLabel(/Icône depuis la médiathèque/)).not.toHaveValue("");

    await page.goto("/admin/todo/modeles/");
    await row.getByRole("button", { name: "Supprimer E2E Admin Système" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Supprimer", exact: true }).click();
    await expect(row).toHaveCount(0);
  });

  test("a reminder posts the message again, at the bottom of the channel", async () => {
    const { admin } = seed();
    const title = "E2E Admin Répondre aux candidatures";
    const tomorrow = new Date(Date.now() + 86_400_000).toLocaleDateString("fr-FR", { timeZone: "Europe/Paris" });
    await interact(slashCommand("todo", admin, { titre: title, date_limite: tomorrow }));
    await expect.poll(async () => posted(await drain(), title).length).toBe(1);
    const [before] = posted(await discordState(), title);

    const state = await runJob("remind_todos");
    const after = posted(state, title);
    expect(after).toHaveLength(1);
    expect(after[0].id).not.toBe(before.id);
    expect(after[0].content).toContain(`<@&${ADMIN.roles[0]}>`);
    // Once a day, not at each run.
    expect(posted(await runJob("remind_todos"), title)[0].id).toBe(after[0].id);
  });
});

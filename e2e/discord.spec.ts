/**
 * The journeys that touch Discord, from the browser to the requests the bot sends: the app
 * runs on a fake Discord (fake_discord/), the outbox is drained by hand (no scheduler in the
 * stack). Asserted on both ends: what Discord holds afterwards, and what the page says.
 *
 * Runs alone, after the other scenarios (playwright.config.ts): draining runs every due task.
 * It works on games, members and categories made for it, reset on each seed (`qm/e2e.py`).
 */
import {
  discordState,
  drain,
  endRetryDelays,
  failNext,
  interact,
  reconcile,
  rolesOf,
  runJob,
  sessionSoon,
  slashCommand,
  takeRole,
  titles,
  type DiscordState,
} from "./discord";
import { expect, expectAccessible, inBrowserOf, seed, test, type Browser, type Page } from "./fixtures";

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

    // Both are sent at once, without the outbox.
    state = await discordState();
    const sent = state.messages.filter((message) => message.channel_id === channel.id).at(-1);
    expect(sent?.content).toContain(`<@&${role.id}>`);
    expect(sent?.content).toContain("On commence à 20h.");
    const alerts = state.messages.filter((message) => message.channel_id === discordChannels.admin);
    expect(JSON.stringify(alerts)).toContain("Un litige E2E.");
    expect(JSON.stringify(alerts)).toContain(channel.id);
    const alert = alerts.at(-1)?.embeds?.[0];
    expect(alert?.title).toBe("Signalement : Absence sans prévenir");
    expect(alert?.fields?.find((field) => field.name === "Personne concernée")?.value).toContain(player.id);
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
    const slug = first.components![0].components[0].url.split("/annonces/")[1].replace("/", "");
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
    await page.getByLabel("Système", { exact: true }).selectOption({ label: seed().system.name });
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

  test("a report that cannot be sent is not said to be", async ({ page }) => {
    const { slug } = seed().discordGames.failure;
    const { admin } = seed().discordChannels;
    await failNext("POST", `/channels/${admin}/messages$`, 500);
    await openGame(page, slug);
    await page.getByRole("button", { name: "Signaler" }).click();
    const report = page.getByRole("dialog", { name: "Signalement" });
    await report.getByLabel("Décrivez les faits").fill("Jamais reçu.");
    await report.getByRole("button", { name: "Prévisualiser" }).click();
    await report.getByRole("button", { name: "Envoyer le signalement" }).click();
    await expect(report.getByRole("alert")).toBeVisible();
    expect(JSON.stringify((await discordState()).messages)).not.toContain("Jamais reçu.");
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

  test("sends a message, edits it and deletes it", async ({ page }) => {
    const { posts } = seed().discordChannels;
    const label = "E2E Admin Salon Discord";
    await page.goto("/admin/discord/channels/new");
    await page.getByLabel("Nom").fill(label);
    await page.getByLabel("ID du salon Discord").fill(posts);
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

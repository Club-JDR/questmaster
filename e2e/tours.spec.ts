/**
 * The guided tours (`PageTour.vue`, steps in `front/qm/tours.ts`): each tour is
 * walked step by step from the same definition the front plays, on a desktop in
 * the light theme and on a phone in the dark one. Every step shows in order, its
 * element is on screen and spotlighted (a phone falls back to the burger menu),
 * and only `optional` steps may be left out: a missing required target fails.
 *
 * The first-time banners are answered once per account: a member's scenarios
 * run in order (serial), the banner first, then the replays it leaves behind.
 */
import { type Page } from "@playwright/test";

import {
  ADMIN_GAMES_TOUR,
  ADMIN_TOUR,
  CHANNELS_TOUR,
  DASHBOARD_TOUR,
  DISCORD_MESSAGES_TOUR,
  GAME_TOUR,
  GAMES_TOUR,
  GRATITUDE_FORM_TOUR,
  GRATITUDE_TOUR,
  HELP_ADMIN_TOUR,
  HELP_ARTICLE_TOUR,
  MANAGE_TOUR,
  MEMBERSHIPS_TOUR,
  MEMBER_MODERATION_TOUR,
  MODERATION_TOUR,
  POST_TOUR,
  PROFILE_DEFAULTS_TOUR,
  PROFILE_SEARCHES_TOUR,
  PROFILE_THANKS_TOUR,
  PROFILE_TOUR,
  PROFILE_WISHES_TOUR,
  PROJECTS_TOUR,
  RULES_TOUR,
  RULE_ARTICLE_TOUR,
  SETTINGS_TOUR,
  SITE_CONTENT_TOUR,
  SITE_HOME_TOUR,
  SITE_PAGES_TOUR,
  SITE_POSTS_TOUR,
  TODO_TOUR,
} from "../front/qm/tours";
import type { TourStep } from "../front/shared/tour";
import { expect, expectAccessible, seed, test, useTheme } from "./fixtures";

const DESKTOP = { width: 1280, height: 800 };
const PHONE = { width: 390, height: 844 };

/** Set the viewport and theme before the first page load. */
async function prepare(page: Page, device: "desktop" | "phone"): Promise<void> {
  await page.setViewportSize(device === "desktop" ? DESKTOP : PHONE);
  await useTheme(page, device === "desktop" ? "light" : "dark");
}

/** Wait until the page has asked for the member's hints (the banner comes after). */
function hintsAnswered(page: Page) {
  return page.waitForResponse(
    (response) =>
      response.url().includes("/users/me/hints/") && response.request().method() === "GET",
  );
}

function banner(page: Page, name: string) {
  return page.getByRole("region", { name });
}

/** Walk a running tour to its end, checking each step against its definition. */
async function walkTour(page: Page, steps: TourStep[]): Promise<void> {
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Étape 1 sur");
  // Pause the automatic play: the test steers, as a member clicking "Suivant" does.
  await dialog.getByRole("button", { name: "Mettre la visite en pause" }).click();
  // The visible counter (the live region below it repeats it with the step's text).
  const counter =
    (await dialog
      .getByText(/Étape 1 sur \d+/)
      .first()
      .textContent()) ?? "";
  const total = Number(/sur (\d+)/.exec(counter)?.[1]);
  expect(total).toBeGreaterThan(0);

  let cursor = 0;
  for (let number = 1; number <= total; number += 1) {
    await expect(dialog).toContainText(`Étape ${number} sur ${total}`);
    const title = ((await dialog.getByRole("heading").textContent()) ?? "").trim();
    const at = steps.findIndex((step, index) => index >= cursor && step.title === title);
    expect(at, `"${title}" is the tour's next step`).toBeGreaterThanOrEqual(cursor);
    for (const skipped of steps.slice(cursor, at)) {
      expect(skipped.optional, `required step "${skipped.title}" was left out`).toBe(true);
    }

    const step = steps[at];
    if (step.target) {
      const names = [step.target, step.fallback].filter(Boolean);
      const shown = page.locator(names.map((name) => `[data-tour="${name}"]:visible`).join(", "));
      await expect(shown.first(), `"${title}" points at a shown element`).toBeVisible();
      await expect(page.getByTestId("tour-spotlight")).toBeVisible();
    }
    cursor = at + 1;
    await dialog.getByRole("button", { name: number < total ? "Suivant" : "Terminer" }).click();
  }
  for (const rest of steps.slice(cursor)) {
    expect(rest.optional, `required step "${rest.title}" was left out`).toBe(true);
  }
  await expect(dialog).toHaveCount(0);
}

for (const device of ["desktop", "phone"] as const) {
  test.describe(`an anonymous visitor, ${device}`, () => {
    test("starts the discovery tour from its link", async ({ page }) => {
      await prepare(page, device);
      await page.goto("/?visite=1");
      await walkTour(page, DASHBOARD_TOUR);
      // The parameter is dropped: a reload does not start the tour again.
      await expect(page).toHaveURL("/");
    });

    test("starts the game list's tour from a help article", async ({ page }) => {
      await prepare(page, device);
      await page.goto("/aide/trouver-une-partie/");
      await page.getByRole("link", { name: "Visite guidée" }).click();
      await expect(page).toHaveURL("/annonces/");
      await walkTour(page, GAMES_TOUR);
    });

    test("replays a game page's tour with its button", async ({ page }) => {
      const { openGame } = seed();
      await prepare(page, device);
      await page.goto(`/annonces/${openGame.slug}/`);
      await page.getByRole("button", { name: "Visite guidée" }).click();
      await walkTour(page, GAME_TOUR);
    });
  });
}

test("the Aide menu starts the discovery tour from any page", async ({ page }) => {
  await prepare(page, "desktop");
  await page.goto("/page-qui-n-existe-pas/");
  await page.locator("#helpMenu").click();
  await page.getByRole("link", { name: "Découvrir QuestMaster" }).click();
  await expect(page).toHaveURL("/");
  await expect(page.getByRole("dialog")).toContainText("Bienvenue sur QuestMaster");
});

test.describe("a player's first visits", () => {
  test.describe.configure({ mode: "serial" });
  test.use({ loggedIn: true });

  test("the dashboard offers the tour at the top, once", async ({ page }) => {
    await prepare(page, "desktop");
    const answered = hintsAnswered(page);
    await page.goto("/");
    await answered;

    const offer = banner(page, "Première visite sur QuestMaster ?");
    await expect(offer).toBeVisible();
    // At the very top of the page, above its title.
    const offerBox = await offer.boundingBox();
    const titleBox = await page.getByRole("heading", { level: 1 }).boundingBox();
    expect(offerBox!.y).toBeLessThan(titleBox!.y);
    await expectAccessible(page);

    await offer.getByRole("button", { name: "Faire la visite" }).click();
    await expect(offer).toHaveCount(0);
    await walkTour(page, DASHBOARD_TOUR);

    const answeredAgain = hintsAnswered(page);
    await page.reload();
    await answeredAgain;
    await expect(page.getByRole("button", { name: "Visite guidée" })).toBeVisible();
    await expect(banner(page, "Première visite sur QuestMaster ?")).toHaveCount(0);
  });

  test("the dashboard tour replays on a phone", async ({ page }) => {
    await prepare(page, "phone");
    await page.goto("/");
    await page.getByRole("button", { name: "Visite guidée" }).click();
    await walkTour(page, DASHBOARD_TOUR);
  });

  test("a game page's offer can be declined, and the tour stays available", async ({ page }) => {
    const { openGame } = seed();
    await prepare(page, "desktop");
    const answered = hintsAnswered(page);
    await page.goto(`/annonces/${openGame.slug}/`);
    await answered;

    const offer = banner(page, "Première annonce ouverte ?");
    await offer.getByRole("button", { name: "Non merci" }).click();
    await expect(offer).toHaveCount(0);

    const answeredAgain = hintsAnswered(page);
    await page.reload();
    await answeredAgain;
    await expect(banner(page, "Première annonce ouverte ?")).toHaveCount(0);
    await page.getByRole("button", { name: "Visite guidée" }).click();
    await walkTour(page, GAME_TOUR);
  });

  test("one's own profile has a tour per section, from the help articles too", async ({ page }) => {
    await prepare(page, "desktop");
    await page.goto("/profil/");
    await expect(page.getByRole("button", { name: "Visite guidée" })).toBeVisible();
    await expectAccessible(page);
    await page.getByRole("button", { name: "Visite guidée" }).click();
    await walkTour(page, PROFILE_TOUR);

    await page.goto("/aide/envies-de-jeu/");
    await page.getByRole("link", { name: "Visite guidée" }).click();
    await expect(page).toHaveURL("/profil/?onglet=envies");
    await walkTour(page, PROFILE_WISHES_TOUR);

    for (const [tab, steps] of [
      ["remerciements", PROFILE_THANKS_TOUR],
      ["recherches", PROFILE_SEARCHES_TOUR],
    ] as const) {
      await page.goto(`/profil/?onglet=${tab}`);
      await page.getByRole("button", { name: "Visite guidée" }).click();
      await walkTour(page, steps);
    }
  });

  test("the game list's tour shows a member their saved searches", async ({ page }) => {
    await prepare(page, "desktop");
    await page.goto("/annonces/");
    await expect(page.getByRole("group", { name: "Mes recherches enregistrées" })).toBeVisible();
    await expectAccessible(page);
    await page.getByRole("button", { name: "Visite guidée" }).click();
    await walkTour(page, GAMES_TOUR);
  });

  test("the profile's tours on a phone", async ({ page }) => {
    await prepare(page, "phone");
    await page.goto("/profil/?visite=1");
    await walkTour(page, PROFILE_TOUR);
    await page.goto("/profil/?onglet=envies&visite=1");
    await walkTour(page, PROFILE_WISHES_TOUR);
  });

  test("a game page's tour on a phone", async ({ page }) => {
    const { openGame } = seed();
    await prepare(page, "phone");
    await page.goto(`/annonces/${openGame.slug}/`);
    await page.getByRole("button", { name: "Visite guidée" }).click();
    await walkTour(page, GAME_TOUR);
  });
});

test.describe("a GM's first visits", () => {
  test.describe.configure({ mode: "serial" });
  test.use({ asGm: true });

  test("the new-game form offers its tour", async ({ page }) => {
    await prepare(page, "desktop");
    const answered = hintsAnswered(page);
    await page.goto("/annonce/");
    await answered;

    const offer = banner(page, "Première annonce à poster ?");
    await expect(offer).toBeVisible();
    await expectAccessible(page);
    await offer.getByRole("button", { name: "Faire la visite" }).click();
    await walkTour(page, POST_TOUR);
  });

  test("the form's tour from the Aide menu, on a phone", async ({ page }) => {
    await prepare(page, "phone");
    await page.goto("/annonce/?visite=1");
    await walkTour(page, POST_TOUR);
  });

  test("their own game offers the management tour", async ({ page }) => {
    const { gmGame } = seed();
    await prepare(page, "desktop");
    const answered = hintsAnswered(page);
    await page.goto(`/annonces/${gmGame.slug}/`);
    await answered;

    const offer = banner(page, "Votre première annonce à gérer ?");
    await offer.getByRole("button", { name: "Faire la visite" }).click();
    await walkTour(page, MANAGE_TOUR);
  });

  test("a GM's game defaults have their tour, from the help article", async ({ page }) => {
    await prepare(page, "desktop");
    await page.goto("/aide/annonces-par-defaut/");
    await page.getByRole("link", { name: "Visite guidée" }).click();
    await expect(page).toHaveURL("/profil/?onglet=annonces");
    await walkTour(page, PROFILE_DEFAULTS_TOUR);
  });

  test("the management tour on a phone", async ({ page }) => {
    const { gmGame } = seed();
    await prepare(page, "phone");
    await page.goto(`/annonces/${gmGame.slug}/`);
    await page.getByRole("button", { name: "Visite guidée" }).click();
    await walkTour(page, MANAGE_TOUR);
  });
});

test.describe("an admin", () => {
  test.use({ asAdmin: true });

  test("the admin dashboard has no banner, only its tour's button", async ({ page }) => {
    await prepare(page, "desktop");
    await page.goto("/admin/");
    await expect(page.getByRole("heading", { level: 1, name: "QuestMaster Admin" })).toBeVisible();
    await expect(page.getByRole("region", { name: /Première/ })).toHaveCount(0);
    await expectAccessible(page);
    await page.getByRole("button", { name: "Visite guidée" }).click();
    await walkTour(page, ADMIN_TOUR);
  });

  test("the admin tour on a phone, started from the help article", async ({ page }) => {
    await prepare(page, "phone");
    await page.goto("/aide/admin-tableau-de-bord/");
    await expect(page.getByRole("link", { name: "Visite guidée" })).toBeVisible();
    await expectAccessible(page);
    await page.getByRole("link", { name: "Visite guidée" }).click();
    await expect(page).toHaveURL("/admin/");
    await walkTour(page, ADMIN_TOUR);
  });

  test("the moderation log's tour, from its help article", async ({ page }) => {
    await prepare(page, "desktop");
    await page.goto("/aide/admin-moderation/");
    await page.getByRole("link", { name: "Visite guidée" }).click();
    await expect(page).toHaveURL("/admin/infractions/");
    await walkTour(page, MODERATION_TOUR);
  });

  test("the moderation log's tour on a phone", async ({ page }) => {
    await prepare(page, "phone");
    await page.goto("/admin/infractions/?visite=1");
    await walkTour(page, MODERATION_TOUR);
  });

  test("the memberships' tour, from its help article", async ({ page }) => {
    await prepare(page, "desktop");
    await page.goto("/admin/memberships/");
    await expect(page.getByRole("heading", { name: "Formules par saison" })).toBeVisible();
    await expectAccessible(page);
    await page.goto("/aide/admin-adhesions/");
    await page.getByRole("link", { name: "Visite guidée" }).click();
    await expect(page).toHaveURL("/admin/memberships/");
    await walkTour(page, MEMBERSHIPS_TOUR);
  });

  test("the memberships' tour on a phone", async ({ page }) => {
    await prepare(page, "phone");
    await page.goto("/admin/memberships/?visite=1");
    await walkTour(page, MEMBERSHIPS_TOUR);
  });

  test("the projects' tour, from its help article, on the seeded project's card", async ({ page }) => {
    await prepare(page, "desktop");
    await page.goto("/admin/projets/");
    await expect(page.getByRole("heading", { name: "E2E Projet de la visite" })).toBeVisible();
    await expectAccessible(page);
    await page.goto("/aide/admin-projets/");
    await page.getByRole("link", { name: "Visite guidée" }).click();
    await expect(page).toHaveURL("/admin/projets/");
    await walkTour(page, PROJECTS_TOUR);
  });

  test("the projects' tour on a phone", async ({ page }) => {
    await prepare(page, "phone");
    await page.goto("/admin/projets/?visite=1");
    await walkTour(page, PROJECTS_TOUR);
  });

  test("the todo's tour, from its help article", async ({ page }) => {
    await prepare(page, "desktop");
    await page.goto("/admin/todo/");
    await expect(page.getByRole("heading", { level: 1, name: "À faire" })).toBeVisible();
    await expectAccessible(page);
    await page.goto("/aide/admin-todo/");
    await page.getByRole("link", { name: "Visite guidée" }).click();
    await expect(page).toHaveURL("/admin/todo/");
    await walkTour(page, TODO_TOUR);
  });

  test("the todo's tour on a phone", async ({ page }) => {
    await prepare(page, "phone");
    await page.goto("/admin/todo/?visite=1");
    await walkTour(page, TODO_TOUR);
  });

  /** Walk the tour of the page at `path`, started by its button (no help article leads there). */
  async function replay(page: Page, path: string, steps: TourStep[]): Promise<void> {
    await page.goto(path);
    await page.getByRole("button", { name: "Visite guidée" }).click();
    await walkTour(page, steps);
  }

  /** Walk the tour a help article offers, checked for accessibility first. */
  async function fromHelp(page: Page, slug: string, path: string, steps: TourStep[]): Promise<void> {
    await page.goto(path);
    await expect(page.getByRole("button", { name: "Visite guidée" })).toBeVisible();
    await expectAccessible(page);
    await page.goto(`/aide/${slug}/`);
    await page.getByRole("link", { name: "Visite guidée" }).click();
    await expect(page).toHaveURL(path);
    await walkTour(page, steps);
  }

  test("the gratitude tours: the campaigns, then a new campaign's form", async ({ page }) => {
    await prepare(page, "desktop");
    await fromHelp(page, "admin-gratitude", "/admin/gratitude/", GRATITUDE_TOUR);
    await replay(page, "/admin/gratitude/new", GRATITUDE_FORM_TOUR);
  });

  test("the settings' tour, from its help article", async ({ page }) => {
    await prepare(page, "desktop");
    await fromHelp(page, "admin-parametres", "/admin/settings/", SETTINGS_TOUR);
  });

  test("the public site's tours: home, pages, news and their forms", async ({ page }) => {
    await prepare(page, "desktop");
    await fromHelp(page, "admin-site", "/admin/site/posts/", SITE_POSTS_TOUR);
    await replay(page, "/admin/site/home/", SITE_HOME_TOUR);
    await replay(page, "/admin/site/pages/", SITE_PAGES_TOUR);
    await replay(page, "/admin/site/posts/new", SITE_CONTENT_TOUR);
    await replay(page, "/admin/site/pages/new", SITE_CONTENT_TOUR);
  });

  test("the rules' tours: the draft, then a new article's form", async ({ page }) => {
    await prepare(page, "desktop");
    await fromHelp(page, "admin-reglement", "/admin/reglement/", RULES_TOUR);
    await replay(page, "/admin/reglement/new", RULE_ARTICLE_TOUR);
  });

  test("the help centre's tours: the articles, then a new question's form", async ({ page }) => {
    await prepare(page, "desktop");
    await fromHelp(page, "admin-aide", "/admin/aide/", HELP_ADMIN_TOUR);
    await replay(page, "/admin/aide/new", HELP_ARTICLE_TOUR);
  });

  test("the games', channel categories' and Discord messages' tours, from their help articles", async ({ page }) => {
    await prepare(page, "desktop");
    await fromHelp(page, "admin-annonces", "/admin/games/", ADMIN_GAMES_TOUR);
    await fromHelp(page, "admin-salons", "/admin/channels/", CHANNELS_TOUR);
    await fromHelp(page, "admin-messages-discord", "/admin/discord/", DISCORD_MESSAGES_TOUR);
  });

  test("the list of tours, from the Aide menu, marks a tour once taken", async ({ page }) => {
    await prepare(page, "desktop");
    await page.goto("/");
    await page.locator("#helpMenu").click();
    await page.getByRole("link", { name: "Toutes les visites" }).first().click();
    await expect(page).toHaveURL("/aide/visites/");
    await expect(page.getByRole("heading", { level: 2, name: "Pour les admins" })).toBeVisible();
    await expectAccessible(page);

    await page.getByRole("link", { name: "Faire la visite : À faire" }).click();
    await expect(page).toHaveURL("/admin/todo/");
    await walkTour(page, TODO_TOUR);
    await page.goto("/aide/visites/");
    const todo = page.locator("main").getByRole("listitem").filter({ hasText: "La todo des admins" });
    await expect(todo).toContainText("Faite");
    await expect(todo.getByRole("link", { name: "Refaire la visite : À faire" })).toBeVisible();
    await useTheme(page, "dark");
    await page.reload();
    await expectAccessible(page);
  });

  test("the admin pages' tours on a phone, in the dark theme", async ({ page }) => {
    await prepare(page, "phone");
    await replay(page, "/admin/gratitude/new", GRATITUDE_FORM_TOUR);
    await replay(page, "/admin/settings/", SETTINGS_TOUR);
    await replay(page, "/admin/site/posts/new", SITE_CONTENT_TOUR);
    await replay(page, "/admin/reglement/", RULES_TOUR);
    await replay(page, "/admin/aide/new", HELP_ARTICLE_TOUR);
    await replay(page, "/admin/games/", ADMIN_GAMES_TOUR);
    await replay(page, "/admin/channels/", CHANNELS_TOUR);
    await replay(page, "/admin/discord/", DISCORD_MESSAGES_TOUR);
  });

  for (const device of ["desktop", "phone"] as const) {
    test(`a member's moderation file has its own tour, ${device}`, async ({ page }) => {
      const { player } = seed();
      await prepare(page, device);
      await page.goto(`/admin/infractions/user/${player.id}`);
      await expect(page.getByRole("region", { name: "Infractions" })).toBeVisible();
      await expectAccessible(page);
      await page.getByRole("button", { name: "Visite guidée" }).click();
      await walkTour(page, MEMBER_MODERATION_TOUR);
    });
  }
});

test("a visitor's list of tours offers the public ones, and says the rest needs logging in", async ({ page }) => {
  await prepare(page, "desktop");
  await page.goto("/aide/visites/");
  await expect(page.getByRole("heading", { level: 1, name: "Visites guidées" })).toBeVisible();
  await expect(page.getByRole("link", { name: /^Faire la visite : / })).toHaveCount(2);
  await expect(page.getByText("Connectez-vous pour les visites")).toBeVisible();
  await expectAccessible(page);
});

test("a running tour passes the accessibility checks, in both themes", async ({ page }) => {
  for (const device of ["desktop", "phone"] as const) {
    await prepare(page, device);
    await page.goto("/?visite=1");
    await expect(page.getByRole("dialog")).toContainText("Étape 1 sur");
    await expectAccessible(page);
  }
});

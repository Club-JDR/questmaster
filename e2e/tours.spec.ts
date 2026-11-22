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

import { DASHBOARD_TOUR, GAME_TOUR, MANAGE_TOUR, POST_TOUR } from "../front/qm/tours";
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

    test("replays a game page's tour with its button", async ({ page }) => {
      const { openGame } = seed();
      await prepare(page, device);
      await page.goto(`/annonces/${openGame.slug}/`);
      await page.getByRole("button", { name: "Visite guidée" }).click();
      await walkTour(page, GAME_TOUR);
    });
  });
}

test("the Jinja pages' Aide menu starts the discovery tour", async ({ page }) => {
  await prepare(page, "desktop");
  // A page still rendered by Jinja: the 404 page.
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

  test("the management tour on a phone", async ({ page }) => {
    const { gmGame } = seed();
    await prepare(page, "phone");
    await page.goto(`/annonces/${gmGame.slug}/`);
    await page.getByRole("button", { name: "Visite guidée" }).click();
    await walkTour(page, MANAGE_TOUR);
  });
});

test("a running tour passes the accessibility checks, in both themes", async ({ page }) => {
  for (const device of ["desktop", "phone"] as const) {
    await prepare(page, device);
    await page.goto("/?visite=1");
    await expect(page.getByRole("dialog")).toContainText("Étape 1 sur");
    await expectAccessible(page);
  }
});

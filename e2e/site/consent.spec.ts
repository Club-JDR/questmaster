/**
 * The cookie banner (CNIL) and GA4: no tag and no cookie before the choice,
 * refusing keeps it so, accepting loads the tag, the footer reopens the
 * choice. Google is never reached: its tag is intercepted. Needs a site built
 * with a measurement id (`NUXT_PUBLIC_GA_ID`, set in the E2E stack).
 */
import { expect, test, type Page } from "@playwright/test";

import { expectAccessible } from "../fixtures";

const GOOGLE = /^https:\/\/(www\.googletagmanager\.com|[a-z0-9.-]*google-analytics\.com)\//;

/** Open the home page, Google intercepted; returns the tag requests seen. */
async function open(page: Page): Promise<string[]> {
  const requests: string[] = [];
  await page.route(GOOGLE, (route) => {
    requests.push(route.request().url());
    return route.fulfill({ contentType: "text/javascript", body: "" });
  });
  const response = await page.goto("/");
  // The runtime config, serialised in the page (Nuxt drops it once hydrated).
  const html = (await response?.text()) ?? "";
  test.skip(!/gaId:"G-/.test(html), "site run without NUXT_PUBLIC_GA_ID");
  return requests;
}

function banner(page: Page) {
  return page.getByRole("region", { name: "Mesure d'audience" });
}

test("nothing is loaded nor stored before the choice; refusing keeps it so", async ({
  page,
  context,
}) => {
  const requests = await open(page);
  await expect(banner(page)).toBeVisible();
  await expectAccessible(page);
  expect(requests).toEqual([]);
  expect(await context.cookies()).toEqual([]);
  expect(await page.evaluate(() => "dataLayer" in window)).toBe(false);

  // "Refuser" as visible as "Accepter": same look, side by side.
  const refuse = banner(page).getByRole("button", { name: "Refuser" });
  const accept = banner(page).getByRole("button", { name: "Accepter" });
  expect(await refuse.getAttribute("class")).toBe(await accept.getAttribute("class"));
  await refuse.click();

  await expect(banner(page)).toBeHidden();
  const cookies = await context.cookies();
  expect(cookies.map((cookie) => [cookie.name, cookie.value])).toEqual([["cj_cookies", "refuse"]]);
  // Asked again after six months.
  const days = (cookies[0]!.expires * 1000 - Date.now()) / 86_400_000;
  expect(days).toBeGreaterThan(180);
  expect(days).toBeLessThan(184);

  await page.reload();
  await page
    .getByRole("navigation", { name: "Pied de page" })
    .getByRole("link", { name: "Actualités" })
    .click();
  await expect(page).toHaveURL("/actualites/");
  await expect(banner(page)).toBeHidden();
  expect(requests).toEqual([]);
});

test("accepting loads the tag; the footer changes the answer", async ({ page, context }) => {
  const requests = await open(page);
  await banner(page).getByRole("button", { name: "Accepter" }).click();

  await expect(banner(page)).toBeHidden();
  await expect.poll(() => requests.length).toBe(1);
  expect(requests[0]).toContain("/gtag/js?id=G-");
  const consent = await page.evaluate(() =>
    ((window as { dataLayer?: IArguments[] }).dataLayer ?? []).map((args) => Array.from(args)),
  );
  expect(consent[0]).toEqual([
    "consent",
    "default",
    expect.objectContaining({
      analytics_storage: "denied",
      ad_storage: "denied",
    }),
  ]);
  expect(consent[1]).toEqual(["consent", "update", { analytics_storage: "granted" }]);

  // Remembered on the next visit, then withdrawn from the footer.
  await page.reload();
  await expect(banner(page)).toBeHidden();
  await expect.poll(() => requests.length).toBe(2);

  const manage = page.getByRole("button", { name: "Gérer les cookies" });
  await manage.click();
  await expect(banner(page)).toBeFocused();
  await expect(banner(page)).toContainText("Votre choix actuel : accepté.");
  await expectAccessible(page);
  await banner(page).getByRole("button", { name: "Refuser" }).click();

  await expect(banner(page)).toBeHidden();
  await expect(manage).toBeFocused();
  const cookie = (await context.cookies()).find((c) => c.name === "cj_cookies");
  expect(cookie?.value).toBe("refuse");
  await page.reload();
  await expect(banner(page)).toBeHidden();
  expect(requests).toHaveLength(2);
});

test("the banner never hides a focused element", async ({ page }) => {
  await open(page);
  await expect(banner(page)).toBeVisible();
  const footerLink = page.getByRole("link", { name: "Accessibilité" });
  await footerLink.focus();

  const band = await banner(page).boundingBox();
  const link = await footerLink.boundingBox();
  expect(link!.y + link!.height).toBeLessThanOrEqual(band!.y);
});

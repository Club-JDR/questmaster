/**
 * The public site, server-rendered then hydrated: every page readable without
 * JavaScript, client-side navigation that moves focus and announces the page,
 * moved URLs redirected, and WCAG 2.2 AA (axe) on each kind of page.
 */
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

import { expectAccessible } from "../fixtures";
import { SITE_URL } from "./playwright.config";

// The cookie banner has its own scenarios (consent.spec.ts): answered here.
test.beforeEach(async ({ context }) => {
  await context.addCookies([{ name: "cj_cookies", value: "refuse", url: SITE_URL }]);
});

interface MenuItem {
  path: string;
  label: string;
  children: { path: string; label: string }[];
}

async function api<T>(request: APIRequestContext, path: string): Promise<T> {
  const response = await request.get(`/_api/public/${path}`);
  expect(response.ok()).toBe(true);
  return (await response.json()) as T;
}

async function firstPost(request: APIRequestContext): Promise<{ path: string; title: string }> {
  const { items } = await api<{ items: { path: string; title: string }[] }>(request, "posts/");
  test.skip(items.length === 0, "no published article in this database");
  return items[0]!;
}

async function firstSubpage(request: APIRequestContext): Promise<MenuItem["children"][number]> {
  const { menu } = await api<{ menu: MenuItem[] }>(request, "layout/");
  const child = menu.flatMap((item) => item.children)[0];
  test.skip(!child, "no sub-page in the menu");
  return child!;
}

async function expectHeading(page: Page, text: string | RegExp): Promise<void> {
  await expect(page.getByRole("heading", { level: 1 })).toContainText(text);
}

test("the home page is server-rendered and accessible", async ({ page }) => {
  const response = await page.goto("/");
  expect(response?.status()).toBe(200);
  await expectHeading(page, "Des histoires à vivre");
  await expect(page).toHaveTitle("Club JDR");
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", /\/$/);
  for (const name of ["Annonces ouvertes", "Prochaines sessions", "Actualités"]) {
    await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
  }
  await expectAccessible(page);
});

test("pages render without JavaScript", async ({ browser, request }) => {
  const post = await firstPost(request);
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  await page.goto(post.path);
  await expectHeading(page, post.title);
  await expect(page.locator(".prose")).not.toBeEmpty();
  await context.close();
});

test("a news article opens from the list, focus on its title", async ({ page, request }) => {
  const post = await firstPost(request);
  await page.goto("/actualites/");
  await expectHeading(page, "Actualités");
  await expectAccessible(page);

  await page.locator(`a.actu[href="${post.path}"]`).click();

  await expect(page).toHaveURL(post.path);
  await expectHeading(page, post.title);
  await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
  await expect(page.locator("#annonce-route")).toHaveText(`Page chargée : ${post.title}`);
  await expect(page).toHaveTitle(/ · Club JDR$/);
  await expectAccessible(page);
});

test("the news list pages through, focus on the list", async ({ page, request }) => {
  const { pages } = await api<{ pages: number }>(request, "posts/");
  test.skip(pages < 2, "a single page of articles in this database");
  await page.goto("/actualites/");
  await expect(page.locator('link[rel="next"]')).toHaveAttribute("href", /\/actualites\/\?page=2$/);
  await expect(page.locator('link[rel="prev"]')).toHaveCount(0);
  await expectAccessible(page);

  await page.getByRole("link", { name: "Plus anciennes" }).click();

  await expect(page).toHaveURL(/\/actualites\/\?page=2$/);
  await expect(page.locator(".pager-position")).toHaveText(`Page 2 sur ${pages}`);
  await expect(page.getByRole("region", { name: "Liste des actualités" })).toBeFocused();
  await expect(page.locator("#annonce-route")).toHaveText(`Actualités, page 2 sur ${pages}`);
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", /\?page=2$/);
  await expect(page).toHaveTitle("Actualités, page 2 · Club JDR");
  await expectAccessible(page);

  const past = await page.goto(`/actualites/?page=${pages + 1}`);
  expect(past?.status()).toBe(404);
});

test("a sub-page opens from the menu, breadcrumb to its parent", async ({ page, request }, info) => {
  const child = await firstSubpage(request);
  await page.goto("/");
  // The menu: in the hamburger on a phone, a disclosure in the bar on a desktop.
  let nav = page.getByRole("navigation", { name: "Navigation principale", exact: true });
  if (info.project.name === "phone") {
    await page.locator("summary.club-burger").click();
    nav = page.getByRole("navigation", { name: "Navigation principale (mobile)" });
  }
  await nav.locator(`details:has(a[href="${child.path}"]) > summary`).click();
  await nav.getByRole("link", { name: child.label, exact: true }).click();

  await expect(page).toHaveURL(child.path);
  await expect(page.getByRole("navigation", { name: "Fil d'Ariane" }).getByRole("link")).toHaveCount(2);
  // The menu closed behind the navigation.
  await expect(page.locator(".club-header details[open]")).toHaveCount(0);
  await expectAccessible(page);
});

test("the club's rules, as on QuestMaster: two tabs, each article at its number", async ({ page, request }) => {
  const rules = await request.get("/_api/public/rules/general/");
  // The site's E2E runs against whichever database serves it (no seed of its own): the rules may not be published there.
  test.skip(!rules.ok(), "the rules are not published in this database");
  const response = await page.goto("/reglement/");
  expect(response?.status()).toBe(200);
  await expectHeading(page, "Règlement du Club JDR");
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", /\/reglement\/$/);
  await expect(page.getByText(/Version \d+, en vigueur depuis le/)).toBeVisible();
  await expect(page.locator("#article-1")).toContainText("Article 1");
  await expect(page.getByRole("link", { name: "Règlement du Club" })).toHaveAttribute("aria-current", "page");
  await expectAccessible(page);

  await page.getByRole("link", { name: "Règlement des MJ" }).click();
  await expect(page).toHaveURL(/\/reglement\/mj\/$/);
  await expectHeading(page, "Règlement des MJ");
  await expect(page.locator("#article-mj-1")).toContainText("Article MJ1");
  await expectAccessible(page);
});

test("a path without its trailing slash is redirected", async ({ request }) => {
  const response = await request.get("/actualites", { maxRedirects: 0 });
  expect(response.status()).toBe(301);
  expect(response.headers().location).toBe("/actualites/");
});

test("an unknown page is a French 404, not indexed", async ({ page }) => {
  const response = await page.goto("/cette-page-n-existe-pas/");
  expect(response?.status()).toBe(404);
  await expectHeading(page, "Cette page s'est perdue dans le donjon");
  await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content", "noindex");
  await expectAccessible(page);
});

test("the proxy only reaches the public API", async ({ request }) => {
  expect((await request.get("/_api/public/layout/")).status()).toBe(200);
  expect((await request.get("/_api/admin/games/")).status()).toBe(404);
  expect((await request.get("/_api/public/../users/me/")).status()).toBe(404);
});

test("SEO files", async ({ request }) => {
  const robots = await request.get("/robots.txt");
  expect(await robots.text()).toContain("Disallow: /apercu/");
  const sitemap = await request.get("/sitemap.xml");
  expect(sitemap.headers()["content-type"]).toContain("application/xml");
  expect(await sitemap.text()).toContain("<loc>");
});

// UptimeRobot and crawlers ask with HEAD: a `.get.ts` route answered it with a 404.
test("server routes answer HEAD as GET, and refuse other methods", async ({ request }) => {
  for (const path of ["/healthz", "/robots.txt", "/sitemap.xml"]) {
    expect((await request.head(path)).status(), path).toBe(200);
  }
  expect((await request.post("/healthz")).status()).toBe(405);
});

// Opt-in (SITE_SWEEP=1): every indexable page, e.g. before switching the site
// over or after a content import.
test.describe("every page of the sitemap", () => {
  test.skip(!process.env.SITE_SWEEP, "set SITE_SWEEP=1 to check every page");
  test.setTimeout(600_000);

  test("passes axe", async ({ page, request }) => {
    const { items } = await api<{ items: { path: string }[] }>(request, "sitemap/");
    const failures: string[] = [];
    for (const path of ["/", "/actualites/", ...items.map((item) => item.path)]) {
      expect((await page.goto(path))?.status(), path).toBe(200);
      try {
        await expectAccessible(page);
      } catch (error) {
        const found = (error as Error).message.split("\n").filter((line) => line.includes(": "));
        failures.push(`${path} ${found.join(" ")}`);
      }
    }
    expect(failures).toEqual([]);
  });
});

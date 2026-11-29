/**
 * What the front container serves around the pages: unknown URLs and the error
 * pages (a failed load, an unknown game, offline), the static
 * files, the runtime config, the embeddable calendar; and the login's round trip
 * (Discord itself is never reached).
 */
import { expect, expectAccessible, seed, test, useTheme } from "./fixtures";

const CALLBACK = "/api/v1/auth/discord/callback/";

for (const theme of ["light", "dark"] as const) {
  test(`an unknown URL is the front's "not found" page (${theme})`, async ({ page }) => {
    await useTheme(page, theme);
    await page.goto("/page-qui-n-existe-pas/");
    await expect(page).toHaveTitle("QuestMaster - Page introuvable");
    await expect(
      page.getByRole("heading", { level: 1, name: "Cette page s'est perdue dans le donjon" }),
    ).toBeVisible();
    await expectAccessible(page);
    await page.getByRole("link", { name: "Voir les annonces" }).click();
    await expect(page).toHaveURL("/annonces/");
  });
}

for (const theme of ["light", "dark"] as const) {
  test(`a page whose data fails says so, and tries again in place (${theme})`, async ({ page }) => {
    await useTheme(page, theme);
    let failing = true;
    await page.route("**/api/v1/systems/", async (route) =>
      failing ? route.fulfill({ status: 500, json: { code: "INTERNAL_ERROR", error: "boom" } }) : route.continue(),
    );
    await page.goto("/systemes/");
    const error = page.getByRole("alert");
    await expect(error.getByRole("heading", { level: 2, name: "Échec critique" })).toBeVisible();
    await expect(error).toContainText("Impossible de charger les systèmes.");
    await expectAccessible(page);

    failing = false;
    await error.getByRole("button", { name: "Réessayer" }).click();
    await expect(page.getByRole("alert")).toHaveCount(0);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  });

  test(`an unknown game is a page of its own (${theme})`, async ({ page }) => {
    await useTheme(page, theme);
    await page.goto("/annonces/e2e-pas-de-partie/");
    await expect(page.getByRole("heading", { level: 1, name: "Annonce introuvable" })).toBeVisible();
    await expect(page).toHaveTitle("QuestMaster - Annonce introuvable");
    await expectAccessible(page);
  });
}

test("offline, a page says so, and loads by itself once the network is back", async ({ page, context }) => {
  await page.route("**/api/v1/systems/", (route) => route.abort("internetdisconnected"));
  await page.goto("/systemes/");
  await expect(page.getByRole("heading", { name: "Échec critique" })).toBeVisible();
  await context.setOffline(true);
  await expect(page.getByRole("heading", { name: "Le lien avec la table est rompu" })).toBeVisible();

  await page.unroute("**/api/v1/systems/");
  await context.setOffline(false);
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
});

test("missing files and API paths are not the app's page", async ({ request }) => {
  for (const path of ["/assets/gone.js", "/static/img/gone.png", "/robots.txt", "/api/v1/gone/"]) {
    const response = await request.get(path);
    expect(response.status(), path).toBe(404);
    expect(await response.text()).not.toContain('id="app"');
  }
  // Stored in the database (default avatar, badges).
  for (const path of ["/static/img/avatar.webp", "/static/img/os.png", "/brand/tokens.json"]) {
    expect((await request.get(path)).status(), path).toBe(200);
  }
});

test("the page is revalidated, its bundles never", async ({ page, request }) => {
  const shell = await request.get("/annonces/");
  expect(shell.headers()["cache-control"]).toBe("no-cache");
  const bundle = /src="(\/assets\/[^"]+\.js)"/.exec(await shell.text())![1]!;
  expect((await request.get(bundle)).headers()["cache-control"]).toContain("immutable");

  // Outside the API's auth endpoints, the page reads its config from the container.
  const config = await request.get("/config.json");
  expect(Object.keys(await config.json()).sort()).toEqual(["pagespeedKey", "siteUrl", "version"]);
  await page.goto("/annonces/");
  const { siteUrl } = (await config.json()) as { siteUrl: string };
  const site = { name: "Site du club (autre site)" };
  await expect(page.locator("footer").getByRole("link", site)).toHaveAttribute(
    "href",
    `${siteUrl}/`,
  );
  await page.locator("#infoMenu").click();
  await expect(page.locator("#clubSiteLink")).toBeVisible();
  await expect(page.locator("#clubSiteLink")).toHaveAttribute("href", `${siteUrl}/`);
  await expectAccessible(page);
});

test("only the embeddable calendar may be framed by another site", async ({ request }) => {
  for (const path of ["/", "/annonces/", "/config.json", "/api/v1/health/"]) {
    const headers = (await request.get(path)).headers();
    expect(headers["content-security-policy"], path).toContain("frame-ancestors 'self'");
    expect(headers["x-content-type-options"], path).toBe("nosniff");
  }
  const widget = (await request.get("/calendrier/widget/")).headers();
  expect(widget["content-security-policy"]).not.toContain("frame-ancestors");
});

test("the embeddable calendar lists the sessions, on its own", async ({ page }) => {
  const { game } = seed();
  const refreshes: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("/auth/")) refreshes.push(request.url());
  });
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/calendrier/widget/");
  const event = page.getByRole("link", { name: new RegExp(game.name) }).first();
  await expect(event).toHaveAttribute("href", `/annonces/${game.slug}/`);
  await expect(page.getByRole("banner")).toHaveCount(0);
  expect(refreshes).toEqual([]);

  const popup = page.waitForEvent("popup");
  await event.click();
  await expect(await popup).toHaveURL(`/annonces/${game.slug}/`);
});

test("the login goes to Discord and remembers the page", async ({ page }) => {
  await page.goto("/annonces/?open=on");
  // Until the router settles, the link leads back to the home page.
  await expect(page.locator("#loginButton")).toHaveAttribute("href", /annonces/);
  const login = await page.locator("#loginButton").getAttribute("href");
  const response = await page.request.get(login!, { maxRedirects: 0 });
  expect(response.status()).toBe(302);
  const target = new URL(response.headers()["location"]!);
  expect(target.hostname).toBe("discord.com");
  expect(target.searchParams.get("redirect_uri")).toMatch(new RegExp(`${CALLBACK}$`));

  // Discord's answer when the visitor cancels: back on the page, which says so.
  await page.goto(`${CALLBACK}?error=access_denied&state=x`);
  await expect(page.getByRole("alert").filter({ hasText: "Connexion annulée." })).toBeVisible();
  await expect(page).toHaveURL("/annonces/?open=on");
});

test("a refused login names the Discord account and links the invite", async ({ page, baseURL }) => {
  const refused = { name: "Zoé", username: "zoe", discord_url: "https://discord.gg/abc" };
  const value = encodeURIComponent(JSON.stringify(refused));
  await page.context().addCookies([{ name: "qm_login_refused", value, url: baseURL! }]);
  await page.goto("/profil/?auth_error=NOT_A_PLAYER");
  const alert = page.getByRole("alert").filter({ hasText: "en tant que Zoé (@zoe)" });
  await expect(alert.getByRole("link")).toHaveAttribute("href", refused.discord_url);
  await expectAccessible(page);
});

test("a refused login never loops on a members' page", async ({ page }) => {
  await page.goto("/profil/?auth_error=NOT_A_PLAYER");
  await expect(page).toHaveURL("/");
  await expect(
    page.getByRole("alert").filter({ hasText: "réservée aux membres du serveur Discord" }),
  ).toBeVisible();
  await expectAccessible(page);
});

test.describe("logged-in player", () => {
  test.use({ loggedIn: true });

  test("is sent to the login by a logout in another tab", async ({ page, context }) => {
    // Discord itself is never reached.
    await context.route("https://discord.com/**", (route) => route.fulfill({ body: "Discord" }));
    await page.goto("/profil/");
    await expect(page.getByRole("button", { name: "Menu utilisateur" })).toBeVisible();

    const other = await context.newPage();
    await other.goto("/stats/");
    await other.getByRole("button", { name: "Menu utilisateur" }).click();
    const login = page.waitForRequest((request) => request.url().includes("/auth/discord/login/"));
    await other.getByRole("button", { name: "Me déconnecter" }).click();

    expect(new URL((await login).url()).searchParams.get("next")).toBe("/profil/");
    await expect(page).not.toHaveURL(/profil/);
    await expect(other).toHaveURL("/annonces/");
  });

  test("logs out, for good", { tag: "@smoke" }, async ({ page }) => {
    await page.goto("/stats/");
    await page.getByRole("button", { name: "Menu utilisateur" }).click();
    await page.getByRole("button", { name: "Me déconnecter" }).click();
    await expect(page).toHaveURL("/annonces/");
    await expect(page.locator("#loginButton")).toBeVisible();
    await page.reload();
    await expect(page.locator("#loginButton")).toBeVisible();
  });
});

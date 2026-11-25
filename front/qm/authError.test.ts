import { describe, expect, it } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import { authErrorMessage, explainAuthError } from "./authError";
import { takePendingFlashes } from "./flash";

const Empty = { template: "<div />" };

async function visit(url: string): Promise<string> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", component: Empty },
      { path: "/annonces/", component: Empty },
      { path: "/badges/", component: Empty, meta: { requiresAuth: true } },
    ],
  });
  router.beforeEach(explainAuthError);
  await router.push(url);
  return router.currentRoute.value.fullPath;
}

describe("explainAuthError", () => {
  it("leaves other pages alone", async () => {
    expect(await visit("/annonces/?open=on")).toBe("/annonces/?open=on");
    expect(takePendingFlashes()).toEqual([]);
  });

  it("explains a refused login on the page it came back to, and cleans its URL", async () => {
    expect(await visit("/annonces/?open=on&auth_error=access_denied#x")).toBe("/annonces/?open=on#x");
    expect(takePendingFlashes()).toEqual([{ category: "danger", message: "Connexion annulée." }]);
  });

  it("never sends a members' page back to the login", async () => {
    expect(await visit("/badges/?auth_error=NOT_A_PLAYER")).toBe("/");
    expect(takePendingFlashes()[0]!.message).toContain("réservée aux membres");
  });

  it("names the refused Discord account and links the invite, once", async () => {
    const refused = { name: "Zoé; 🎲", username: "zoe", discord_url: "https://discord.gg/abc" };
    document.cookie = `qm_login_refused=${encodeURIComponent(JSON.stringify(refused))}; path=/`;

    await visit("/annonces/?auth_error=NOT_A_PLAYER");
    const [flash] = takePendingFlashes();
    expect(flash!.message).toContain("en tant que Zoé; 🎲 (@zoe). Ce compte n'est pas joueur");
    expect(flash!.link).toEqual({ label: "Rejoindre le serveur Discord", href: "https://discord.gg/abc" });
    expect(document.cookie).not.toContain("qm_login_refused");

    await visit("/annonces/?auth_error=NOT_A_PLAYER");
    expect(takePendingFlashes()[0]!.message).toContain("réservée aux membres");
  });

  it.each([
    ["a foreign link", JSON.stringify({ name: "Zoé", username: null, discord_url: "javascript:alert(1)" })],
    ["no JSON", "{"],
    ["no account", JSON.stringify({ name: null, username: null, discord_url: null })],
  ])("links nothing from a cookie holding %s", async (_, value) => {
    document.cookie = `qm_login_refused=${encodeURIComponent(value)}; path=/`;
    await visit("/annonces/?auth_error=NOT_A_PLAYER");
    const [flash] = takePendingFlashes();
    expect(flash!.message).toContain("bon compte");
    expect(flash!.link).toBeUndefined();
  });

  it("tells that Discord is unavailable", async () => {
    expect(await visit("/badges/?auth_error=DISCORD_UNAVAILABLE")).toBe("/");
    expect(takePendingFlashes()[0]!.message).toContain("Discord ne répond pas");
  });

  it("has a message for an unknown code", () => {
    expect(authErrorMessage("toString")).toBe("La connexion a échoué. Réessayez.");
    expect(authErrorMessage(null)).toBe("La connexion a échoué. Réessayez.");
  });
});

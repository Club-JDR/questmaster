import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import DiscordCommandsPage from "./DiscordCommandsPage.vue";

async function mountAt(url = "/aide/commandes-discord/") {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/aide/commandes-discord/", component: DiscordCommandsPage }],
  });
  await router.push(url);
  const wrapper = mount(DiscordCommandsPage, { global: { plugins: [router] }, attachTo: document.body });
  await flushPromises();
  return wrapper;
}

enableAutoUnmount(afterEach); // the rows' ids are looked up in the document

describe("DiscordCommandsPage", () => {
  it("groups the commands by who may use them", async () => {
    const wrapper = await mountAt();
    const sections = wrapper.findAll("section");

    expect(sections.map((section) => section.get("h2").text())).toEqual([
      "Pour les joueur·euses",
      "Pour les MJs",
      "Pour les admins",
    ]);
    const names = (index: number) =>
      sections[index]!.findAll("[data-command]").map((row) => row.attributes("data-command"));
    expect(names(0)).toEqual(["info", "signaler", "aide", "badges", "mon-agenda", "role-mj"]);
    expect(names(2)).toEqual(["avertir", "infractions", "todo", "decision", "accueillir", "Ajouter à la todo"]);
  });

  it("gives each command where it works, who may use it, its use and an example", async () => {
    const wrapper = await mountAt();
    const row = wrapper.get('[data-command="ajouter-session"]');

    expect(row.get("summary").text()).toContain("/ajouter-session");
    expect(row.get("summary").text()).toContain("debut [duree] [fin]");
    expect(row.get("summary").text()).toContain("Salon de partie");
    expect(row.get("summary").text()).toContain("MJ");
    expect(row.text()).toContain("fin est prioritaire sur duree");
    expect(row.get("pre").text()).toContain("/ajouter-session debut: 31/12/2026 20:30 duree: 2h30");

    const anywhere = wrapper.get('[data-command="badges"]').get("summary").text();
    expect(anywhere).toContain("Partout");
    expect(anywhere).toContain("Joueur·euses");
  });

  it("opens the command a text links to", async () => {
    Element.prototype.scrollIntoView = () => {};
    const wrapper = await mountAt("/aide/commandes-discord/#commande-signaler");
    const row = wrapper.get("#commande-signaler").element as HTMLDetailsElement;
    expect(row.open).toBe(true);
    expect((wrapper.get("#commande-info").element as HTMLDetailsElement).open).toBe(false);
  });
});

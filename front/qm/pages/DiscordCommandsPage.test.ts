import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

import { clearCache } from "@shared/resourceCache";

import DiscordCommandsPage from "./DiscordCommandsPage.vue";

const session = reactive({ user: null as Record<string, unknown> | null });
vi.mock("@shared/composables/useSession", () => ({ useSession: () => ({ session }) }));

let gmRoleMode = "given";
const apiGet = vi.fn();
vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
}));

function member(changes: Record<string, unknown> = {}) {
  return { id: "1", name: "Alice", is_gm: false, is_admin: false, is_player: true, permissions: [], ...changes };
}

beforeEach(() => {
  clearCache();
  session.user = member({ is_admin: true });
  gmRoleMode = "given";
  apiGet.mockReset().mockImplementation(async () => ({ articles: [], featured: [], gm_role_mode: gmRoleMode }));
});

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
    expect(names(0)).toEqual(["info", "signaler", "aide", "badges", "mon-agenda"]);
    expect(names(2)).toEqual(["avertir", "infractions", "todo", "decision", "projet", "accueillir", "role-mj", "Ajouter à la todo", "Accueillir"]);
    expect(wrapper.get("#commande-role-mj").text()).toContain("seul le staff donne le rôle");
  });

  it("shows a visitor or a player the players' commands alone", async () => {
    for (const user of [null, member()]) {
      session.user = user;
      const wrapper = await mountAt();
      expect(wrapper.findAll("section h2").map((h) => h.text())).toEqual(["Pour les joueur·euses"]);
      expect(wrapper.find('[data-command="role-mj"]').exists()).toBe(false);
      expect(wrapper.get('[role="note"]').text()).toContain("/signaler et /mon-agenda, utilisables partout");
      wrapper.unmount();
    }
  });

  it("shows a GM the GMs' commands too", async () => {
    session.user = member({ is_gm: true });
    const wrapper = await mountAt();
    expect(wrapper.findAll("section h2").map((h) => h.text())).toEqual(["Pour les joueur·euses", "Pour les MJs"]);
  });

  it("puts /role-mj with the players' commands when members may ask for it", async () => {
    gmRoleMode = "request";
    session.user = member();
    const player = await mountAt();
    expect(player.get("#commande-role-mj").text()).toContain("Les admins reçoivent votre demande");
    expect(player.findAll('[data-command="role-mj"]')).toHaveLength(1);
    player.unmount();

    session.user = member({ permissions: ["gm_role.grant"] });
    const granter = await mountAt();
    expect(granter.get("#commande-role-mj-membre").text()).toContain("Donne le rôle MJ à un membre.");
    expect(granter.findAll('[data-command="role-mj"]')).toHaveLength(2);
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

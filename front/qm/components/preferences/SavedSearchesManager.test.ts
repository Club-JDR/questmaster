import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import { createMemoryHistory, createRouter, type Router } from "vue-router";

import { resetSavedSearches, useSavedSearches } from "../../savedSearches";
import SavedSearchesManager from "./SavedSearchesManager.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();
const session = reactive({ status: "authenticated" as const, user: { id: "42", is_gm: false, is_admin: false } });

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

const SEARCHES = [
  { id: "a", name: "Mes tables", query: "mine=player" },
  { id: "b", name: "Mardis soir", query: "day=2&from=19:00" },
];

enableAutoUnmount(afterEach);

beforeEach(() => {
  resetSavedSearches();
  apiGet.mockReset();
  apiSend.mockReset();
  apiGet.mockImplementation(async (path: string) => {
    if (path === "/users/me/saved-searches/") return SEARCHES;
    if (path === "/stats/") throw new Error("no stats");
    return [];
  });
});

async function mountIt(): Promise<{ wrapper: ReturnType<typeof mount>; router: Router }> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/preferences/", component: SavedSearchesManager },
      { path: "/annonces/", component: { template: "<p />" } },
    ],
  });
  await router.push("/preferences/");
  const wrapper = mount(SavedSearchesManager, { global: { plugins: [router] } });
  await flushPromises();
  return { wrapper, router };
}

const button = (wrapper: ReturnType<typeof mount>, label: string) => wrapper.get(`button[aria-label="${label}"]`);

describe("SavedSearchesManager", () => {
  it("lists the searches with their filters spelt out", async () => {
    const { wrapper } = await mountIt();
    const rows = wrapper.findAll("ol > li");
    expect(rows.map((row) => row.get("a").text())).toEqual(["Mes tables", "Mardis soir"]);
    expect(rows[0]!.text()).toContain("moi:joueur·euse");
    expect(rows[1]!.text()).toContain("après:19h jour:mardi");
    expect(button(wrapper, "Monter Mes tables").attributes("disabled")).toBeDefined();
    expect(button(wrapper, "Descendre Mardis soir").attributes("disabled")).toBeDefined();
  });

  it("renames in place", async () => {
    const { wrapper } = await mountIt();
    apiSend.mockResolvedValue({ ...SEARCHES[0], name: "Où je joue" });

    await button(wrapper, "Renommer Mes tables").trigger("click");
    await wrapper.get("#rename-a").setValue("Où je joue");
    await wrapper.get("form:has(#rename-a)").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/users/me/saved-searches/{searchId}/", { searchId: "a" }, {
      name: "Où je joue",
    });
    expect(wrapper.get("ol > li a").text()).toBe("Où je joue");
    expect(wrapper.get("[role=status]").text()).toContain("« Où je joue »");
  });

  it("moves a search down", async () => {
    const { wrapper } = await mountIt();
    apiSend.mockResolvedValue([SEARCHES[1], SEARCHES[0]]);

    await button(wrapper, "Descendre Mes tables").trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("put", "/users/me/saved-searches/order/", {}, { ids: ["b", "a"] });
    expect(wrapper.findAll("ol > li a").map((link) => link.text())).toEqual(["Mardis soir", "Mes tables"]);
  });

  it("opens the list to change a search's filters", async () => {
    const { wrapper, router } = await mountIt();

    await button(wrapper, "Modifier les filtres de Mardis soir").trigger("click");
    await flushPromises();

    expect(router.currentRoute.value.fullPath).toBe("/annonces/?day=2&from=19:00");
    expect(useSavedSearches().editing).toBe("b");
  });

  it("points to the list when there is none", async () => {
    apiGet.mockImplementation(async (path: string) => (path === "/stats/" ? null : []));
    const { wrapper } = await mountIt();
    expect(wrapper.text()).toContain("Aucune recherche enregistrée.");
    expect(wrapper.find('a[href="/annonces/"]').exists()).toBe(true);
  });
});

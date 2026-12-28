import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import { createMemoryHistory, createRouter, type Router } from "vue-router";

import { EVERY_STATUS } from "../games";
import { editSearch, resetSavedSearches } from "../savedSearches";
import GamesPage from "./GamesPage.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();
const session = reactive({
  status: "anonymous" as "anonymous" | "authenticated",
  user: null as { id: string; is_gm: boolean; is_admin: boolean } | null,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  loginUrl: (next: string) => `/login/?next=${next}`,
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

function card(overrides: Record<string, unknown> = {}) {
  return {
    id: 1,
    slug: "la-nuit-des-des",
    name: "La Nuit des Dés",
    type: "oneshot",
    status: "open",
    length: "4h",
    restriction: "16+",
    restriction_tags: "gore, folie",
    party_size: 4,
    party_selection: false,
    open_to_viewers: true,
    frequency: null,
    img: null,
    date: "2026-12-05T19:30:00+00:00",
    display_date: "2026-12-05T19:30:00+00:00",
    gm: { id: "9", name: "Notsag", avatar: "/a.webp" },
    system: { id: 3, name: "L'Appel de Cthulhu", icon: null },
    vtt: null,
    special_event: { id: 7, name: "Halloween", emoji: "🎃", color: 0xff8000, active: true },
    player_count: 1,
    ...overrides,
  };
}

let page = { items: [card()], total: 1, page: 1, per_page: 12, pages: 1 };
let gamesFail = false;
let saved: { id: string; name: string; query: string }[] = [];
const HALLOWEEN = { id: 7, name: "Halloween", emoji: "🎃", color: 0xff8000, active: true };

function respond() {
  apiGet.mockImplementation(async (path: string) => {
    if (path === "/games/") {
      if (gamesFail) throw new Error("network");
      return page;
    }
    if (path === "/systems/") return [{ id: 3, name: "L'Appel de Cthulhu" }];
    if (path === "/vtts/") return [{ id: 1, name: "Foundry VTT" }];
    if (path === "/special-events/") return [HALLOWEEN, { ...HALLOWEEN, id: 2, name: "Été", active: false }];
    if (path === "/users/me/saved-searches/") return saved;
    throw new Error(`unexpected ${path}`);
  });
}

async function mountAt(url: string): Promise<{ wrapper: ReturnType<typeof mount>; router: Router }> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/annonces/", component: GamesPage, meta: { title: "Annonces" } }],
  });
  await router.push(url);
  const wrapper = mount(GamesPage, { global: { plugins: [router] } });
  await flushPromises();
  return { wrapper, router };
}

function gamesQuery(call = -1) {
  const calls = apiGet.mock.calls.filter(([path]) => path === "/games/");
  return calls.at(call)?.[2];
}

const field = (wrapper: ReturnType<typeof mount>) =>
  (wrapper.get("#game-search").element as HTMLInputElement).value;
const quick = (wrapper: ReturnType<typeof mount>, label: string) =>
  wrapper.findAll('[role="group"] button').find((button) => button.text() === label)!;

function logIn(flags: { is_gm: boolean; is_admin?: boolean }) {
  session.status = "authenticated";
  session.user = { id: "42", is_admin: false, ...flags };
}

enableAutoUnmount(afterEach);

beforeEach(() => {
  apiGet.mockReset();
  apiSend.mockReset();
  resetSavedSearches();
  page = { items: [card()], total: 1, page: 1, per_page: 12, pages: 1 };
  gamesFail = false;
  saved = [];
  session.status = "anonymous";
  session.user = null;
  window.matchMedia = vi.fn().mockReturnValue({
    matches: true,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }) as unknown as typeof window.matchMedia;
  respond();
});

describe("GamesPage", () => {
  it("lists the open games as cards for anonymous visitors, the filter shown", async () => {
    const { wrapper } = await mountAt("/annonces/");

    expect(gamesQuery()).toMatchObject({ status: ["open"], type: ["oneshot", "campaign"] });
    expect(gamesQuery().mine).toBeUndefined();
    const link = wrapper.get('a[href="/annonces/la-nuit-des-des/"]');
    expect(link.get("h2").text()).toBe("🎃 La Nuit des Dés");
    expect(link.text()).toContain("1/4");
    expect(link.text()).toContain("Notsag");
    expect(link.text()).toContain("sam. 05/12 · 20h30 · 4h");
    expect(link.text()).toContain("16+");
    expect(link.text()).toContain("Ouverte aux spectateur·ices");
    expect(field(wrapper)).toBe("statut:ouverte type:one-shot,campagne public:tout-public,16+,18+");
    expect(wrapper.get('[aria-label="Filtres actifs"]').text()).toContain("statut : ouverte");
    // Drafts are for GMs and admins, one's own games for members.
    expect(wrapper.text()).not.toContain("Brouillons");
    expect(wrapper.text()).not.toContain("Je joue");
    expect(wrapper.text()).not.toContain("Mes recherches");
  });

  it("puts a search in the URL and lists what it finds", async () => {
    const { wrapper, router } = await mountAt("/annonces/");

    await wrapper.get("#game-search").setValue("Nuit statut:ouverte,complète");
    await wrapper.get('form[role="search"]').trigger("submit");
    await flushPromises();

    expect(router.currentRoute.value.query).toEqual({ name: "Nuit", open: "on", closed: "on" });
    expect(gamesQuery()).toMatchObject({ name: "Nuit", status: ["open", "closed"] });
    // Two of the three statuses: the one left out reads as an exclusion.
    expect(field(wrapper)).toBe("-statut:archivée type:one-shot,campagne public:tout-public,16+,18+ Nuit");
  });

  it("lists the open games once the status filter is taken out, the others being picked", async () => {
    const { wrapper, router } = await mountAt("/annonces/?closed=on");
    await wrapper.get('[aria-label="Retirer le filtre statut : complète"]').trigger("click");
    await flushPromises();

    expect(router.currentRoute.value.query).toEqual({});
    expect(field(wrapper)).toBe("statut:ouverte type:one-shot,campagne public:tout-public,16+,18+");
  });

  it("shows the URL's filters as a query, systems by name", async () => {
    const { wrapper } = await mountAt("/annonces/?campaign=on&system=3&name=Masques");
    await flushPromises();
    expect(field(wrapper)).toBe(`statut:ouverte type:campagne public:tout-public,16+,18+ système:"L'Appel de Cthulhu" Masques`);
  });

  it("points out a mistyped filter instead of searching", async () => {
    const { wrapper, router } = await mountAt("/annonces/");
    await wrapper.get("#game-search").setValue("statut:complte");
    await wrapper.get('form[role="search"]').trigger("submit");
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({});
    const alert = wrapper.get('form[role="search"] [role="alert"]');
    expect(alert.text()).toContain("valeur inconnue");
    await alert.get("button").trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({ closed: "on" });
  });

  it("pages through the results", async () => {
    page = { ...page, total: 30, pages: 3 };
    const { wrapper } = await mountAt("/annonces/?closed=on");

    const nav = wrapper.get(`nav[aria-label="Pages d'annonces"]`);
    expect(nav.get('[aria-disabled="true"]').text()).toBe("Précédentes");
    expect(nav.get("a").attributes("href")).toBe("/annonces/?closed=on&page=2");
  });

  it("says when nothing matches", async () => {
    page = { ...page, items: [], total: 0 };
    const { wrapper } = await mountAt("/annonces/");
    expect(wrapper.get('[role="status"][data-empty]').text()).toContain("Aucune annonce ne correspond");
  });

  it("lists a member's own games", async () => {
    logIn({ is_gm: false });
    const { wrapper } = await mountAt("/annonces/?mine=player");

    expect(gamesQuery()).toMatchObject({ mine: ["player"], status: ["open"] });
    expect(field(wrapper)).toBe("statut:ouverte type:one-shot,campagne public:tout-public,16+,18+ moi:joueur·euse");
    expect(wrapper.text()).not.toContain("Je mène");
  });

  it("runs a ready-made search, then adds filters up and takes them out again", async () => {
    logIn({ is_gm: true });
    const { wrapper, router } = await mountAt("/annonces/");

    expect(quick(wrapper, "Ouvertes").attributes("aria-pressed")).toBe("true");
    await quick(wrapper, "Je mène").trigger("click");
    await flushPromises();
    // One's own games: every status, spelt out, the full running campaigns too.
    expect(router.currentRoute.value.query).toEqual({ mine: "gm", ...EVERY_STATUS });
    expect(field(wrapper)).toBe("statut:ouverte,complète,archivée,brouillon type:one-shot,campagne public:tout-public,16+,18+ moi:mj");
    expect(quick(wrapper, "Je mène").attributes("aria-pressed")).toBe("true");

    // Not cumulative: « Dans mes dispos » replaces it, on the open games.
    await quick(wrapper, "Dans mes dispos").trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({ fit: "availability" });
    expect(field(wrapper)).toBe("statut:ouverte type:one-shot,campagne public:tout-public,16+,18+ selon:dispos");
    expect(quick(wrapper, "Je mène").attributes("aria-pressed")).toBe("false");

    // The filters add up.
    await quick(wrapper, "Complètes").trigger("click");
    await flushPromises();
    // Every type is ticked, like the checkboxes they replace: unticking one-shots keeps the campaigns.
    await quick(wrapper, "One-shots").trigger("click");
    await flushPromises();
    expect(field(wrapper)).toBe("statut:ouverte,complète type:campagne public:tout-public,16+,18+ selon:dispos");
    expect(quick(wrapper, "Dans mes dispos").attributes("aria-pressed")).toBe("false");

    await quick(wrapper, "Sauf brouillons").trigger("click");
    await flushPromises();
    expect(field(wrapper)).toBe("-statut:brouillon type:campagne public:tout-public,16+,18+ selon:dispos");
    expect(quick(wrapper, "Sauf brouillons").attributes("aria-pressed")).toBe("true");

    // A pressed ready-made search, clicked again: back to the open games.
    await quick(wrapper, "Je joue").trigger("click");
    await flushPromises();
    await quick(wrapper, "Je joue").trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({});
    expect(field(wrapper)).toBe("statut:ouverte type:one-shot,campagne public:tout-public,16+,18+");
  });

  it("offers the running event, in its colour", async () => {
    const { wrapper, router } = await mountAt("/annonces/");

    const event = quick(wrapper, "🎃 Halloween");
    expect(event.attributes("style")).toContain("background: rgb(255, 128, 0)");
    expect(wrapper.text()).not.toContain("Été");
    await event.trigger("click");
    await flushPromises();

    expect(router.currentRoute.value.query).toEqual({ event: "7" });
    expect(gamesQuery()).toMatchObject({ special_event_id: ["7"] });
    expect(field(wrapper)).toBe("statut:ouverte type:one-shot,campagne public:tout-public,16+,18+ événement:Halloween");
  });

  it("lists, marks and saves a member's searches", async () => {
    logIn({ is_gm: false });
    saved = [{ id: "a", name: "Mes tables", query: "mine=player" }];
    const { wrapper, router } = await mountAt("/annonces/?mine=player");

    const row = wrapper.get('[aria-label="Mes recherches enregistrées"]');
    expect(row.get('a[href="/annonces/?mine=player"]').attributes("aria-current")).toBe("true");
    expect(row.text()).not.toContain("Enregistrer cette recherche");

    await router.push("/annonces/?closed=on");
    await flushPromises();
    apiSend.mockResolvedValue({ id: "b", name: "Complètes", query: "closed=on" });
    const save = wrapper
      .findAll('[aria-label="Mes recherches enregistrées"] button')
      .find((button) => button.text() === "Enregistrer cette recherche")!;
    await save.trigger("click");
    await flushPromises();
    await wrapper.get("#saved-search-name").setValue("Complètes");
    await wrapper.get("#saved-search-name").trigger("keydown", { key: "Enter" });
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith(
      "post",
      "/users/me/saved-searches/",
      {},
      { name: "Complètes", query: "closed=on" },
    );
    expect(wrapper.get('a[href="/annonces/?closed=on"]').attributes("aria-current")).toBe("true");
  });

  it("tucks the less used quick queries in drop-downs", async () => {
    const { wrapper } = await mountAt("/annonces/");
    const menu = wrapper.findAll("button[aria-expanded]").find((button) => button.text().startsWith("Statut"))!;
    // statut:ouverte, the default, is applied: the menu says so.
    expect(menu.text()).toContain("1 appliquée");
    expect(menu.attributes("aria-expanded")).toBe("false");
    const panel = wrapper.get(`#${menu.attributes("aria-controls")}`);
    const hidden = () => (panel.element as HTMLElement).style.display === "none";
    expect(hidden()).toBe(true);

    await menu.trigger("click");
    expect(menu.attributes("aria-expanded")).toBe("true");
    expect(hidden()).toBe(false);
    await panel.trigger("keydown", { key: "Escape" });
    expect(menu.attributes("aria-expanded")).toBe("false");
    expect(hidden()).toBe(true);
    expect(wrapper.findAll('[aria-label^="Filtres rapides"] button[aria-expanded]').map((b) => b.text().split(" ")[0])).toEqual([
      "Statut",
      "Type",
      "Public",
      "Quand",
    ]);
  });

  it("keeps the default status, alone, from being taken out", async () => {
    const { wrapper, router } = await mountAt("/annonces/");
    const open = quick(wrapper, "Ouvertes");
    expect(open.attributes("aria-disabled")).toBe("true");
    expect(open.attributes("title")).toContain("statut par défaut");
    await open.trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({});

    await quick(wrapper, "Complètes").trigger("click");
    await flushPromises();
    expect(quick(wrapper, "Ouvertes").attributes("aria-disabled")).toBeUndefined();
  });

  it("filters on the public, exclusions included", async () => {
    const { wrapper, router } = await mountAt("/annonces/");
    expect(quick(wrapper, "18+").attributes("aria-pressed")).toBe("true");
    await quick(wrapper, "Sauf 18+").trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({ all: "on", "16+": "on" });
    expect(field(wrapper)).toBe("statut:ouverte type:one-shot,campagne -public:18+");
    expect(quick(wrapper, "18+").attributes("aria-pressed")).toBe("false");
  });

  it("swaps « Mes envies » and « Dans mes dispos », one at a time", async () => {
    logIn({ is_gm: false });
    const { wrapper, router } = await mountAt("/annonces/");

    await quick(wrapper, "Dans mes dispos").trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.query).toMatchObject({ fit: "availability" });
    expect(quick(wrapper, "Dans mes dispos").attributes("aria-pressed")).toBe("true");
    expect(quick(wrapper, "Mes envies").attributes("aria-pressed")).toBe("false");

    await quick(wrapper, "Mes envies").trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({ fit: "systems,ambiences,vtts" });
    expect(quick(wrapper, "Dans mes dispos").attributes("aria-pressed")).toBe("false");
    expect(wrapper.text()).toContain("Selon vos préférences");
  });

  it("updates a saved search opened from the preferences", async () => {
    logIn({ is_gm: false });
    saved = [{ id: "a", name: "Mes tables", query: "mine=player" }];
    editSearch("a");
    const { wrapper, router } = await mountAt("/annonces/?mine=player");
    const update = () =>
      wrapper.findAll("button").find((button) => button.text() === "Mettre à jour « Mes tables »")!;
    expect(update().attributes("disabled")).toBeDefined(); // nothing changed yet

    await router.push("/annonces/?mine=player&closed=on");
    await flushPromises();
    apiSend.mockResolvedValue({ id: "a", name: "Mes tables", query: "mine=player&closed=on" });
    await update().trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith(
      "patch",
      "/users/me/saved-searches/{searchId}/",
      { searchId: "a" },
      { query: "mine=player&closed=on" },
    );
    expect(wrapper.text()).toContain("« Mes tables » est mise à jour.");
    expect(update()).toBeUndefined();
  });

  it("refreshes the list by itself, unless stopped", async () => {
    vi.useFakeTimers();
    try {
      const { wrapper } = await mountAt("/annonces/");
      const calls = () => apiGet.mock.calls.filter(([path]) => path === "/games/").length;
      expect(calls()).toBe(1);
      await vi.advanceTimersByTimeAsync(10_000);
      expect(calls()).toBe(2);
      await wrapper.get('[role="switch"]').trigger("click");
      await vi.advanceTimersByTimeAsync(30_000);
      expect(calls()).toBe(2);
    } finally {
      vi.useRealTimers();
      localStorage.clear();
    }
  });

  it("keeps the cards and says so when a refresh fails", async () => {
    const { wrapper } = await mountAt("/annonces/");
    gamesFail = true;
    document.dispatchEvent(new Event("visibilitychange"));
    await flushPromises();

    expect(wrapper.find('a[href="/annonces/la-nuit-des-des/"]').exists()).toBe(true);
    expect(wrapper.get('p[role="status"]').text()).toBe("Connexion perdue — données figées");
  });
});

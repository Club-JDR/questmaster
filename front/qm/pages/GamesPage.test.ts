import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import { createMemoryHistory, createRouter, type Router } from "vue-router";

import { ApiError } from "@shared/api/client";

import GamesPage from "./GamesPage.vue";

const apiGet = vi.fn();
const session = reactive({
  status: "anonymous" as "anonymous" | "authenticated",
  user: null as { id: string; is_gm: boolean; is_admin: boolean } | null,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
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

function respond() {
  apiGet.mockImplementation(async (path: string, params?: { id?: number }) => {
    if (path === "/games/") {
      if (gamesFail) throw new Error("network");
      return page;
    }
    if (path === "/systems/") return [{ id: 3, name: "L'Appel de Cthulhu" }];
    if (path === "/vtts/") return [{ id: 1, name: "Foundry VTT" }];
    if (path === "/special-events/{id}/") {
      if (params?.id !== 7) throw new ApiError(404, "NOT_FOUND", "nope");
      return { id: 7, name: "Halloween", emoji: "🎃", color: 0xff8000, active: true };
    }
    throw new Error(`unexpected ${path}`);
  });
}

const META = {
  "/annonces/": { title: "Annonces", gameList: "all" },
  "/annonces/evenement/:id(\\d+)/": { title: "Annonces", gameList: "event" },
  "/mes_annonces/": { title: "Mes annonces", gameList: "gm" },
  "/mes_parties/": { title: "Mes parties en cours", gameList: "player" },
} as const;

async function mountAt(url: string): Promise<{ wrapper: ReturnType<typeof mount>; router: Router }> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: Object.entries(META).map(([path, meta]) => ({ path, component: GamesPage, meta })),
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

enableAutoUnmount(afterEach);

beforeEach(() => {
  apiGet.mockReset();
  page = { items: [card()], total: 1, page: 1, per_page: 12, pages: 1 };
  gamesFail = false;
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
  it("lists the open games as cards for anonymous visitors", async () => {
    const { wrapper } = await mountAt("/annonces/");

    expect(gamesQuery()).toMatchObject({ status: ["open"], type: ["oneshot", "campaign"] });
    const link = wrapper.get('a[href="/annonces/la-nuit-des-des/"]');
    expect(link.get("h2").text()).toBe("🎃 La Nuit des Dés");
    expect(link.text()).toContain("1/4");
    expect(link.text()).toContain("Notsag");
    expect(link.text()).toContain("sam. 05/12 · 20h30 · 4h");
    expect(link.text()).toContain("16+");
    expect(link.text()).toContain("Ouverte aux spectateur·ices");
    // Drafts are for GMs and admins.
    expect(wrapper.text()).not.toContain("Brouillons");
  });

  it("puts a search in the URL and lists what it finds", async () => {
    const { wrapper, router } = await mountAt("/annonces/");

    await wrapper.get("#game-search").setValue("Nuit statut:ouverte,complète");
    await wrapper.get('form[role="search"]').trigger("submit");
    await flushPromises();

    expect(router.currentRoute.value.query).toEqual({ name: "Nuit", open: "on", closed: "on" });
    expect(gamesQuery()).toMatchObject({ name: "Nuit", status: ["open", "closed"] });
    expect(wrapper.text()).toContain("Filtres actifs");
    expect((wrapper.get("#game-search").element as HTMLInputElement).value).toBe("statut:ouverte,complète Nuit");
  });

  it("shows the URL's filters as a query, systems by name", async () => {
    const { wrapper } = await mountAt("/annonces/?campaign=on&system=3&name=Masques");
    await flushPromises();
    expect((wrapper.get("#game-search").element as HTMLInputElement).value).toBe(
      `type:campagne système:"L'Appel de Cthulhu" Masques`,
    );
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

    const nav = wrapper.get('nav[aria-label="Pages d\'annonces"]');
    expect(nav.get('[aria-disabled="true"]').text()).toBe("Précédentes");
    expect(nav.get("a").attributes("href")).toBe("/annonces/?closed=on&page=2");
  });

  it("says when nothing matches", async () => {
    page = { ...page, items: [], total: 0 };
    const { wrapper } = await mountAt("/annonces/");
    expect(wrapper.get('[role="alert"]').text()).toContain("Aucune annonce");
  });

  it("lists a member's games as player", async () => {
    session.status = "authenticated";
    session.user = { id: "42", is_gm: false, is_admin: false };
    const { wrapper } = await mountAt("/mes_parties/");

    expect(wrapper.get("h1").text()).toBe("Mes parties en cours");
    expect(wrapper.text()).toContain("Les parties pour lesquelles je suis joueur·euse.");
    expect(gamesQuery()).toMatchObject({
      player_id: "42",
      status: ["open", "closed", "archived", "draft"],
    });
  });

  it("keeps a GM's list for GMs", async () => {
    session.status = "authenticated";
    session.user = { id: "42", is_gm: false, is_admin: false };
    const { wrapper } = await mountAt("/mes_annonces/");
    expect(wrapper.get('[role="alert"]').text()).toBe("Cette page est réservée aux MJ.");
    expect(gamesQuery()).toBeUndefined();

    session.user = { id: "42", is_gm: true, is_admin: false };
    const gm = await mountAt("/mes_annonces/");
    expect(gamesQuery()).toMatchObject({ gm_id: "42" });
    expect(gm.wrapper.text()).toContain("Brouillons");
  });

  it("names the event, or says it does not exist", async () => {
    const { wrapper } = await mountAt("/annonces/evenement/7/");
    expect(wrapper.get("h1").text()).toBe("Annonces – Halloween");
    expect(document.title).toBe("QuestMaster - Annonces – Halloween");
    expect(gamesQuery()).toMatchObject({ special_event_id: 7, type: ["oneshot"] });

    const missing = await mountAt("/annonces/evenement/8/");
    expect(missing.wrapper.get('[role="alert"]').text()).toContain(
      "L'événement demandé n'existe pas.",
    );
  });

  it("refreshes the full list alone by itself, unless stopped", async () => {
    vi.useFakeTimers();
    try {
      await mountAt("/mes_parties/");
      await vi.advanceTimersByTimeAsync(30_000);
      const calls = () => apiGet.mock.calls.filter(([path]) => path === "/games/").length;
      expect(calls()).toBe(1);
      const { wrapper } = await mountAt("/annonces/");
      await vi.advanceTimersByTimeAsync(10_000);
      expect(calls()).toBe(3);
      await wrapper.get('[role="switch"]').trigger("click");
      await vi.advanceTimersByTimeAsync(30_000);
      expect(calls()).toBe(3);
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

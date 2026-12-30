import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import { createMemoryHistory, createRouter, type Router } from "vue-router";

import DashboardPage from "./DashboardPage.vue";

const apiGet = vi.fn();
const session = reactive({
  status: "anonymous" as "anonymous" | "authenticated",
  user: null as { id: string; name: string; is_gm: boolean; is_admin: boolean } | null,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  loginUrl: (next: string) => `/login/?next=${next}`,
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

function card(slug: string) {
  return {
    id: 1,
    slug,
    name: `Partie ${slug}`,
    type: "oneshot",
    status: "open",
    length: "4h",
    restriction: "all",
    restriction_tags: null,
    party_size: 4,
    party_selection: false,
    open_to_viewers: false,
    frequency: null,
    img: null,
    date: "2026-12-05T19:30:00+00:00",
    display_date: "2026-12-05T19:30:00+00:00",
    gm: { id: "9", name: "Notsag", avatar: "/a.webp" },
    system: { id: 3, name: "L'Appel de Cthulhu", icon: null },
    vtt: null,
    special_event: null,
    player_count: 1,
  };
}

function row(name: string, role = "Joueur·euse") {
  return {
    dow: "ven.",
    day: "04",
    month: "déc.",
    time: "20h00",
    name,
    slug: name.toLowerCase(),
    meta: "L'Appel de Cthulhu · Foundry VTT",
    role,
    type: "campaign",
  };
}

function mine(period: string) {
  const year = period === "year";
  return {
    agenda: { past: [row("Ancienne", "MJ")], upcoming: [row("Prochaine")] },
    stats: {
      period: {
        key: period,
        description: year ? "sur les 12 derniers mois" : "depuis le début",
        bucket: year ? "month" : "year",
        start: year ? "2025-11-30T23:00:00+00:00" : null,
        end: null,
      },
      play_hours_total: 42,
      play_hours_gm: 12,
      play_hours_player: 30,
      badges: 7,
      games_count: year ? 3 : 9,
      sessions_count: 14,
      role: { sessions: 30, parties: 33 },
      type: { sessions: 60, parties: 70 },
      rythme: {
        labels: ["2025", "2026"],
        sessions: [6, 8],
        parties: [4, 5],
        by_type: {
          sessions: { oneshot: [4, 5], campaign: [2, 3] },
          parties: { oneshot: [3, 4], campaign: [1, 1] },
        },
      },
      top_systems: {
        player: { sessions: [{ name: "D&D 5e", n: 6 }], parties: [{ name: "D&D 5e", n: 3 }] },
        gm: { sessions: [], parties: [] },
      },
      network: {
        gm_count: 1,
        player_count: 0,
        gms: [{ name: "Jadow", avatar: "/j.webp", n: 3, games: [] }],
        players: [],
        games: [],
      },
    },
  };
}

let openGames = { items: [card("a"), card("b")], hidden: 0 };
let openFail = false;
let mineFail = false;

function respond() {
  apiGet.mockImplementation(async (path: string, _params?: unknown, query?: { period: string }) => {
    if (path === "/dashboard/open-games/") {
      if (openFail) throw new Error("network");
      return openGames;
    }
    if (path === "/users/me/dashboard/") {
      if (mineFail) throw new Error("network");
      return mine(query!.period);
    }
    throw new Error(`unexpected ${path}`);
  });
}

async function mountAt(url = "/"): Promise<{ wrapper: ReturnType<typeof mount>; router: Router }> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", component: DashboardPage },
      { path: "/annonces/", component: { template: "<p>list</p>" } },
      { path: "/annonces/:slug/", component: { template: "<p>game</p>" } },
    ],
  });
  await router.push(url);
  const wrapper = mount(DashboardPage, { global: { plugins: [router] } });
  await flushPromises();
  return { wrapper, router };
}

function logIn() {
  session.status = "authenticated";
  session.user = { id: "1", name: "Riri", is_gm: false, is_admin: false };
}

enableAutoUnmount(afterEach);

beforeEach(() => {
  apiGet.mockReset();
  openGames = { items: [card("a"), card("b")], hidden: 0 };
  openFail = false;
  mineFail = false;
  session.status = "anonymous";
  session.user = null;
  window.matchMedia = vi.fn().mockReturnValue({
    matches: true,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }) as unknown as typeof window.matchMedia;
  respond();
});
afterEach(() => vi.useRealTimers());

describe("DashboardPage", () => {
  it("shows anonymous visitors the open games only", async () => {
    const { wrapper } = await mountAt();

    expect(wrapper.find("#open-heading").exists()).toBe(true);
    expect(wrapper.findAll("article, a").some((a) => a.text().includes("Partie a"))).toBe(true);
    expect(wrapper.find("#agenda-heading").exists()).toBe(false);
    expect(apiGet.mock.calls.some(([path]) => path === "/users/me/dashboard/")).toBe(false);
    expect(wrapper.text()).toContain("Voir toutes les annonces");
  });

  it("says how many more open games the list holds", async () => {
    openGames = { items: [card("a")], hidden: 3 };
    const { wrapper } = await mountAt();

    expect(wrapper.text()).toContain("Voir toutes les annonces (3 de plus)");
  });

  it("says when no game is open", async () => {
    openGames = { items: [], hidden: 0 };
    const { wrapper } = await mountAt();

    expect(wrapper.text()).toContain("Aucune annonce ouverte pour le moment.");
    expect(wrapper.find("#open-heading").exists()).toBe(false);
  });

  it("greets a member and shows their agenda and statistics", async () => {
    logIn();
    const { wrapper } = await mountAt();

    expect(wrapper.text()).toContain("Bonjour Riri");
    const agenda = wrapper.get("section[aria-labelledby='agenda-heading']");
    expect(agenda.text()).toContain("Passées");
    expect(agenda.text()).toContain("À venir");
    const links = agenda.findAll("a").map((a) => a.attributes("href"));
    expect(links).toEqual(["/annonces/ancienne/", "/annonces/prochaine/"]);
    const stats = wrapper.get("section[aria-labelledby='stats-heading']");
    expect(stats.text()).toContain("~42 h");
    expect(stats.text()).toContain("Badges");
    expect(stats.text()).not.toContain("(depuis le début)");
  });

  it("loads the period from the query string and marks it current", async () => {
    logIn();
    const { wrapper, router } = await mountAt("/?period=year");

    const calls = apiGet.mock.calls.filter(([path]) => path === "/users/me/dashboard/");
    expect(calls.at(-1)?.[2]).toEqual({ period: "year" });
    const current = wrapper.get("nav[aria-label='Période des statistiques'] [aria-current='page']");
    expect(current.text()).toBe("Année");
    // Badges and the network are all-time: said once a period is chosen.
    expect(wrapper.text()).toContain("Badges (depuis le début)");

    await router.push("/?period=all");
    await flushPromises();
    expect(
      apiGet.mock.calls.filter(([path]) => path === "/users/me/dashboard/").at(-1)?.[2],
    ).toEqual({ period: "all" });
    expect(wrapper.text()).toContain("9"); // the new period's figures
  });

  it("falls back to all-time for an unknown period", async () => {
    logIn();
    await mountAt("/?period=week");

    const calls = apiGet.mock.calls.filter(([path]) => path === "/users/me/dashboard/");
    expect(calls.at(-1)?.[2]).toEqual({ period: "all" });
  });

  it("switches the ratios' basis", async () => {
    logIn();
    const { wrapper } = await mountAt();

    const role = () => wrapper.get("[role='img'][aria-label^='MJ']").attributes("aria-label");
    expect(role()).toBe("MJ 33%, Joueur 67%");
    const bySession = wrapper.get<HTMLInputElement>("fieldset input[value='sessions']");
    await bySession.setValue();
    expect(bySession.element.checked).toBe(true);
    expect(role()).toBe("MJ 30%, Joueur 70%");
  });

  it("lists the GMs in a dialog; an empty network count cannot be opened", async () => {
    logIn();
    const { wrapper } = await mountAt();

    const [gms, players] = wrapper.findAll("button[aria-haspopup='dialog']");
    expect(players!.attributes("disabled")).toBeDefined();
    await gms!.trigger("click");
    const dialog = wrapper.get("dialog");
    expect(dialog.attributes("open")).toBeDefined();
    expect(dialog.text()).toContain("MJ avec qui j'ai joué");
    expect(dialog.text()).toContain("Jadow");
    expect(dialog.text()).toContain("3 annonces");
  });

  it("says when the member's panels cannot load, and keeps the open games", async () => {
    logIn();
    mineFail = true;
    const { wrapper } = await mountAt();

    expect(wrapper.text()).toContain("Impossible de charger votre agenda");
    expect(wrapper.find("#open-heading").exists()).toBe(true);
  });

  it("says when the open games cannot load", async () => {
    openFail = true;
    const { wrapper } = await mountAt();

    expect(wrapper.get("[role='alert']").text()).toContain(
      "Impossible de charger les annonces ouvertes",
    );
  });

  it("refreshes the open games in the background, and says when it cannot", async () => {
    const { wrapper } = await mountAt();
    openGames = { items: [card("c")], hidden: 0 };

    document.dispatchEvent(new Event("visibilitychange"));
    await flushPromises();
    expect(wrapper.text()).toContain("Partie c");

    openFail = true;
    document.dispatchEvent(new Event("visibilitychange"));
    await flushPromises();
    expect(wrapper.text()).toContain("Partie c"); // kept
    expect(wrapper.get("p[role='status']:last-of-type").text()).toContain("Connexion perdue");
  });
});

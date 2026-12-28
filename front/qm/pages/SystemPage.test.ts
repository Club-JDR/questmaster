import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

import { ApiError } from "@shared/api/client";

import SystemPage from "./SystemPage.vue";

const apiGet = vi.fn();
const apiPost = vi.fn();
const session = reactive({
  status: "anonymous" as "anonymous" | "authenticated",
  user: null as { is_gm: boolean } | null,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiPost: (...args: unknown[]) => apiPost(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  loginUrl: (next: string) => `/login/?next=${next}`,
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

const user = (name: string) => ({ id: name, name, avatar: "/a.webp" });
let mine = { player: false, gm: false };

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

let games: { items: ReturnType<typeof card>[]; total: number } | "fail" = { items: [], total: 0 };

const window_ = (period: string, oneshots: number) => ({
  period,
  oneshots,
  campaigns: 1,
  sessions: oneshots + 2,
  players: oneshots * 2,
});
const NO_ACTIVITY = { windows: ["quarter", "year", "all"].map((p) => window_(p, 0)), last_session: null };
let activity: { windows: ReturnType<typeof window_>[]; last_session: string | null } = NO_ACTIVITY;

function respond({ systemStatus = 200 } = {}) {
  apiGet.mockImplementation(async (path: string) => {
    if (path === "/systems/{id}/") {
      if (systemStatus !== 200) throw new ApiError(systemStatus, "NOT_FOUND", "nope");
      return {
        id: 3,
        name: "L'Appel de Cthulhu",
        icon: null,
        description: "**Enquêtes**",
        description_html: "<p><strong>Enquêtes</strong></p>",
        reference_url: null,
      };
    }
    if (path === "/games/") {
      if (games === "fail") throw new Error("network");
      return { ...games, page: 1, per_page: 4, pages: 1 };
    }
    if (path === "/systems/{id}/matchmaking/") {
      return {
        gm_history: [user("Notsag")],
        gms_interested: [],
        players_interested: mine.player ? [user("Alice")] : [],
        my_interests: { ...mine },
        activity,
      };
    }
    throw new Error(`unexpected ${path}`);
  });
}

async function mountAt(url: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/systemes/:id(\\d+)/", component: SystemPage }],
  });
  await router.push(url);
  const wrapper = mount(SystemPage, { global: { plugins: [router] } });
  await flushPromises();
  return wrapper;
}

beforeEach(() => {
  apiGet.mockReset();
  apiPost.mockReset();
  mine = { player: false, gm: false };
  games = { items: [], total: 0 };
  activity = NO_ACTIVITY;
  // The game cards' grid picks grid or carousel after the screen width.
  window.matchMedia = vi.fn().mockReturnValue({
    matches: true,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }) as unknown as typeof window.matchMedia;
  session.status = "anonymous";
  session.user = null;
  respond();
});

describe("SystemPage", () => {
  it("shows the system, its rendered description and the matchmaking lists", async () => {
    const wrapper = await mountAt("/systemes/3/");
    expect(wrapper.get("h1").text()).toBe("L'Appel de Cthulhu");
    expect(wrapper.get(".prose strong").text()).toBe("Enquêtes");
    expect(wrapper.text()).toContain("Notsag");
    expect(wrapper.text()).toContain("Personne pour l'instant.");
    expect(document.title).toBe("QuestMaster - L'Appel de Cthulhu");
    expect(apiGet).toHaveBeenCalledWith("/systems/{id}/", { id: 3 });
  });

  it("shows a few of the system's open games and links to all of them", async () => {
    games = { items: ["a", "b", "c", "d"].map(card), total: 7 };
    const wrapper = await mountAt("/systemes/3/");
    expect(apiGet).toHaveBeenCalledWith("/games/", {}, { status: ["open"], system_id: 3, per_page: 4 });
    expect(wrapper.findAll("[data-game-id]").map((c) => c.attributes("data-game-id"))).toEqual([
      "a",
      "b",
      "c",
      "d",
    ]);
    expect(wrapper.get('a[href="/annonces/?system=3"]').text()).toBe("Voir les 7 annonces ouvertes");
  });

  it("says when the system has no open game, the search still linked", async () => {
    const wrapper = await mountAt("/systemes/3/");
    expect(wrapper.text()).toContain("Aucune annonce ouverte pour ce système en ce moment.");
    expect(wrapper.get('a[href="/annonces/?system=3"]').text()).toBe("Rechercher les annonces de ce système");
  });

  it("still shows the system when its games fail to load", async () => {
    games = "fail";
    const wrapper = await mountAt("/systemes/3/");
    expect(wrapper.get("h1").text()).toBe("L'Appel de Cthulhu");
    expect(wrapper.text()).toContain("Impossible de charger les annonces de ce système.");
  });

  it("shows how much the club plays the system, and when it last did", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: new Date("2027-02-15T12:00:00Z") });
    activity = {
      windows: [window_("quarter", 2), window_("year", 9), window_("all", 31)],
      last_session: "2027-01-25T19:00:00+00:00",
    };
    const wrapper = await mountAt("/systemes/3/");
    vi.useRealTimers();

    const table = wrapper.get('table[aria-labelledby="activity-heading"]');
    expect(table.findAll("thead th").map((th) => th.text())).toEqual([
      "Chiffre",
      "3 derniers mois",
      "12 derniers mois",
      "Depuis le début",
    ]);
    const rows = table.findAll("tbody tr").map((tr) => tr.findAll("th, td").map((c) => c.text()));
    expect(rows).toEqual([
      ["One-shots", "2", "9", "31"],
      ["Campagnes", "1", "1", "1"],
      ["Séances jouées", "4", "11", "33"],
      ["Joueur·euses différent·es", "4", "18", "62"],
    ]);
    expect(wrapper.get("time").attributes("datetime")).toBe("2027-01-25T19:00:00+00:00");
    expect(wrapper.text()).toContain("Dernière séance : il y a 2 semaines, le 25 janvier 2027.");
  });

  it("says when the club never played the system, without a table of zeros", async () => {
    const wrapper = await mountAt("/systemes/3/");
    expect(wrapper.find('table[aria-labelledby="activity-heading"]').exists()).toBe(false);
    expect(wrapper.text()).toContain("Aucune séance de ce système jouée au club pour l'instant.");
  });

  it("invites anonymous visitors to log in instead of the toggles", async () => {
    const wrapper = await mountAt("/systemes/3/");
    expect(wrapper.find("button").exists()).toBe(false);
    expect(wrapper.get('a[href^="/login/"]').text()).toBe("Connectez-vous");
  });

  it("toggles a member's interest and refreshes the lists", async () => {
    session.status = "authenticated";
    session.user = { is_gm: false };
    apiPost.mockImplementation(async () => {
      mine.player = true;
      return { added: true };
    });
    const wrapper = await mountAt("/systemes/3/");

    const buttons = wrapper.findAll("button");
    expect(buttons).toHaveLength(1); // no GM toggle for a player
    expect(buttons[0]!.attributes("aria-pressed")).toBe("false");
    await buttons[0]!.trigger("click");
    await flushPromises();

    expect(apiPost).toHaveBeenCalledWith("/systems/{id}/interests/", { id: 3 }, { role: "player" });
    expect(wrapper.get("button").attributes("aria-pressed")).toBe("true");
    expect(wrapper.get("button").text()).toBe("Intéressé·e pour jouer");
    expect(wrapper.get('[role="status"]').text()).toBe("Intérêt enregistré.");
    expect(wrapper.text()).toContain("Alice");
  });

  it("sends a double-clicked toggle once", async () => {
    session.status = "authenticated";
    session.user = { is_gm: false };
    apiPost.mockResolvedValue({ added: true });
    const wrapper = await mountAt("/systemes/3/");

    // Both clicks land before the disabled state is rendered.
    const button = wrapper.get("button").element as HTMLButtonElement;
    button.click();
    button.click();
    await flushPromises();

    expect(apiPost).toHaveBeenCalledOnce();
  });

  it("offers GMs the GM toggle too", async () => {
    session.status = "authenticated";
    session.user = { is_gm: true };
    const wrapper = await mountAt("/systemes/3/");
    expect(wrapper.findAll("button").map((b) => b.text())).toEqual([
      "Je veux jouer à ce système",
      "Je veux faire tourner ce système",
    ]);
  });

  it("reports an unknown system", async () => {
    respond({ systemStatus: 404 });
    const wrapper = await mountAt("/systemes/999/");
    expect(wrapper.findAll("h1").map((h1) => h1.text())).toEqual(["Système introuvable"]);
    expect(wrapper.get('a[href="/systemes/"]').text()).toContain("Voir les systèmes");
  });
});

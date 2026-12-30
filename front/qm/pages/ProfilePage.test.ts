import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, reactive } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

import type { Schemas } from "@shared/api/client";
import { ApiError } from "@shared/api/client";

import ProfilePage from "./ProfilePage.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: { id: "1", name: "Lou", is_gm: true } as { id: string; name: string; is_gm: boolean },
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
vi.mock("../components/forms/MarkdownEditor.vue", () => ({
  __esModule: true,
  default: defineComponent({
    props: { modelValue: { type: String, required: true }, labelId: String },
    emits: ["update:modelValue"],
    setup(props, { emit }) {
      return () =>
        h("textarea", {
          "aria-labelledby": props.labelId,
          value: props.modelValue,
          onInput: (event: Event) => emit("update:modelValue", (event.target as HTMLTextAreaElement).value),
        });
    },
  }),
}));
vi.mock("@shared/composables/useSession", () => ({
  loginUrl: (next: string) => `/login/?next=${next}`,
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

type Profile = Schemas["MemberProfile"];
const person = (id: string, name: string) => ({ id, name, avatar: "/a.webp" });
const GAME = { id: 42, name: "La Nuit des Langoliers", slug: "langoliers" };

function stats(): Profile["stats"] {
  const empty = { sessions: [], parties: [] };
  return {
    period: { key: "all", description: "depuis le début", bucket: "year", start: null, end: null },
    since: "2024-03-08T19:30:00+00:00",
    play_hours_total: 12,
    play_hours_gm: 4,
    play_hours_player: 8,
    badges: 3,
    games_count: 2,
    sessions_count: 5,
    role: { sessions: 20, parties: 50 },
    type: { sessions: 50, parties: 50 },
    rythme: { labels: [], sessions: [], parties: [], by_type: { sessions: { oneshot: [], campaign: [] }, parties: { oneshot: [], campaign: [] } } },
    top_systems: { player: empty, gm: empty },
    network: {
      gm_count: 1,
      player_count: 1,
      gms: [{ ...person("2", "Yanis"), n: 2, games: ["brumes", "langoliers"] }],
      players: [{ ...person("4", "Lou"), n: 1, games: ["brumes"] }],
      games: [
        { slug: "brumes", name: "Les Brumes d'Ys", type: "campaign", gm: { id: "2", name: "Yanis" }, date: "2026-12-14T19:00:00+00:00" },
        { slug: "langoliers", name: "La Nuit des Langoliers", type: "oneshot", gm: { id: "2", name: "Yanis" }, date: "2026-06-30T18:00:00+00:00" },
      ],
      links: [{ ...person("2", "Yanis"), gm: 2, mine: 0, mate: 0 }, { ...person("3", "Camille"), gm: 0, mine: 1, mate: 1 }],
    },
  } as Profile["stats"];
}

function profile(overrides: Partial<Profile> = {}): Profile {
  return {
    user: { ...person("3", "Camille"), is_gm: false },
    former: false,
    age: null,
    facts: { gender: null, gender_shown: false, experience: 4, experience_shown: true },
    since: "2024-03-08T19:30:00+00:00",
    interests: {
      systems: { player: [{ id: 4, name: "Alien", note: "surtout en one-shot" }], gm: [] },
      ambiences: ["epic"],
      vtts: [{ id: 1, name: "Foundry VTT" }],
      availability: null,
    },
    games: { player: [], gm: [] },
    badges: [{ name: "Fidèle", icon: "/b.webp", quantity: 2 }],
    kudos: { count: 2 },
    stats: stats(),
    together: { games: 1, sessions: 3, shared_games: [GAME], given: [] },
    can_moderate: false,
    ...overrides,
  };
}

const OTHER_GAME = { id: 43, name: "Aliens", slug: "aliens" };
const kudos = (id: number, giver: string, receiver: string, game = GAME): Schemas["Kudos"] => ({
  id,
  giver: person(giver, giver === "1" ? "Lou" : "Yanis"),
  receiver: person(receiver, receiver === "1" ? "Lou" : "Camille"),
  game,
  campaign: null,
  anonymous: false,
  message: `Merci n°${id} !`,
  message_html: `<p>Merci n°${id} !</p>`,
  created_at: "2026-11-26T21:30:00+00:00",
  reported: false,
});
const LETTER: Schemas["Letter"] = {
  id: 50,
  campaign: { id: 3, name: "Lettres de gratitude 2027", emoji: "🎄", color: 0xbe2f30, closes_at: "2027-12-20T23:00:00+00:00" },
  giver: null,
  receiver: person("1", "Lou"),
  message: "Merci pour cette année !",
  message_html: "<p>Merci pour cette année !</p>",
  anonymous: true,
  status: "approved",
  created_at: "2027-12-05T21:30:00+00:00",
  reported: false,
};
const page = (items: Schemas["Kudos"][]) => ({ items, total: items.length, page: 1, per_page: 20, pages: 1 });

let answer: Profile = profile();

async function mountAt(url: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/profil/", component: ProfilePage },
      { path: "/membres/:id(\\d+)/", component: ProfilePage },
      { path: "/:rest(.*)*", component: { template: "<p />" } },
    ],
  });
  await router.push(url);
  const wrapper = mount(ProfilePage, { global: { plugins: [router] }, attachTo: document.body });
  await flushPromises();
  return { wrapper, router };
}

beforeEach(() => {
  apiGet.mockReset();
  apiSend.mockReset();
  answer = profile();
  apiGet.mockImplementation(async (path: string) => {
    if (path === "/users/{userId}/profile/") return answer;
    throw new Error(`unexpected ${path}`);
  });
});

describe("ProfilePage", () => {
  it("shows a member's profile, the shared games and the thumbs-up button", async () => {
    const { wrapper } = await mountAt("/membres/3/");

    expect(apiGet).toHaveBeenCalledWith("/users/{userId}/profile/", { userId: "3" }, { period: "all" });
    expect(wrapper.get("h1").text()).toBe("Camille");
    expect(wrapper.text()).toContain("Vous avez joué ensemble : 1 annonce, 3 sessions.");
    expect(wrapper.text()).toContain("Membre depuis mars 2024");
    expect(document.title).toBe("QuestMaster - Profil de Camille");
    expect(wrapper.find("button.btn-primary").text()).toContain("Laisser un pouce");
    wrapper.unmount();
  });

  it("leaves a thumbs-up with a message, then reloads the profile", async () => {
    apiSend.mockResolvedValue({});
    const { wrapper } = await mountAt("/membres/3/");

    await wrapper.get("button.btn-primary").trigger("click");
    await flushPromises();
    await wrapper.get("textarea").setValue("  Super partie  ");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/users/{userId}/kudos/", { userId: "3" }, { game_id: 42, message: "Super partie" });
    expect(apiGet).toHaveBeenCalledTimes(2);
    expect(wrapper.get('[role="status"]').text()).toBe("Pouce envoyé à Camille. Merci !");
    wrapper.unmount();
  });

  it("words a refused thumbs-up in French", async () => {
    apiSend.mockRejectedValue(new ApiError(409, "KUDOS_ALREADY_GIVEN", "Already"));
    const { wrapper } = await mountAt("/membres/3/");

    await wrapper.get("button.btn-primary").trigger("click");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(wrapper.get('[role="alert"]').text()).toBe("Vous avez déjà laissé un pouce pour cette partie.");
    wrapper.unmount();
  });

  it("tells a stranger they may thank after a session together", async () => {
    answer = profile({ together: { games: 0, sessions: 0, shared_games: [], given: [] } });
    const { wrapper } = await mountAt("/membres/3/");

    expect(wrapper.text()).toContain("Vous pourrez laisser un pouce à Camille après une session ensemble.");
    expect(wrapper.findAll("button").some((button) => button.text().includes("Laisser un pouce"))).toBe(false);
    wrapper.unmount();
  });

  it("opens one's own profile on /profil/, with the wishes to edit and the availability", async () => {
    answer = profile({
      user: { ...person("1", "Lou"), is_gm: true },
      together: null,
      interests: { ...profile().interests, availability: [{ weekday: 2, start: "20:30", end: "00:00" }] },
    });
    const { wrapper } = await mountAt("/profil/?onglet=envies");

    expect(apiGet).toHaveBeenCalledWith("/users/{userId}/profile/", { userId: "1" }, { period: "all" });
    expect(document.title).toBe("QuestMaster - Mon profil");
    expect(wrapper.text()).toContain("Mardi · 20h30 – 00h00");
    expect(wrapper.text()).toContain("« surtout en one-shot »");
    wrapper.unmount();
  });

  it("edits one's play wishes in place, kept while another section is read", async () => {
    answer = profile({ user: { ...person("1", "Lou"), is_gm: true }, together: null });
    apiGet.mockImplementation(async (path: string) => {
      if (path === "/users/{userId}/profile/") return answer;
      if (path === "/users/me/player-preferences/") return { system_ids: [], ambiences: [], vtt_ids: [], availability: [] };
      return [];
    });
    apiSend.mockImplementation(async (_m: string, _p: string, _params: unknown, body: unknown) => body);
    const { wrapper, router } = await mountAt("/profil/?onglet=envies");
    const edit = () => wrapper.findAll("button").find((button) => button.text() === "Modifier mes envies de jeu");

    await edit()!.trigger("click");
    await vi.waitFor(() => expect(wrapper.find("form[aria-labelledby=profile-interests]").exists()).toBe(true));
    expect(document.activeElement?.id).toBe("profile-interests");
    await wrapper.get('input[value="epic"]').setValue(true);
    await router.push("/profil/?onglet=badges");
    await router.push("/profil/?onglet=envies");
    await flushPromises();
    expect((wrapper.get('input[value="epic"]').element as HTMLInputElement).checked).toBe(true);

    await wrapper.get("form[aria-labelledby=profile-interests]").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith(
      "put",
      "/users/me/player-preferences/",
      {},
      expect.objectContaining({ ambiences: ["epic"] }),
    );
    expect(wrapper.get('[role="status"]').text()).toBe("Envies de jeu mises à jour.");
    expect(document.activeElement).toBe(edit()!.element);
    wrapper.unmount();
  });

  it("keeps one's own settings to oneself, the game defaults for a GM", async () => {
    const menu = (wrapper: Awaited<ReturnType<typeof mountAt>>["wrapper"]) =>
      wrapper.get("nav[aria-label='Sections du profil']").findAll("a").map((link) => link.text());
    const other = await mountAt("/membres/3/?onglet=recherches");
    expect(menu(other.wrapper)).not.toContain("Mes recherches");
    expect(other.wrapper.get("a[aria-current=page]").text()).toContain("Parties en cours");
    other.wrapper.unmount();

    answer = profile({ user: { ...person("1", "Lou"), is_gm: true }, together: null });
    const { wrapper } = await mountAt("/profil/?onglet=recherches");
    expect(menu(wrapper).slice(-2)).toEqual(["Mes recherches", "Mes annonces par défaut"]);
    await vi.waitFor(() => expect(wrapper.find("#saved-searches-title").exists()).toBe(true));
    wrapper.unmount();

    session.user.is_gm = false;
    const player = await mountAt("/profil/?onglet=annonces");
    expect(menu(player.wrapper)).not.toContain("Mes annonces par défaut");
    expect(player.wrapper.get("a[aria-current=page]").text()).toContain("Parties en cours");
    player.wrapper.unmount();
    session.user.is_gm = true;
  });

  it("shows the facts given, and edits them on one's own profile only", async () => {
    const label = "Modifier mes infos";
    const other = await mountAt("/membres/3/");
    expect(other.wrapper.text()).not.toContain(label);
    expect(other.wrapper.get("[aria-label=Rôles]").text()).toContain("JDR : Expérimenté·e");
    other.wrapper.unmount();

    answer = profile({
      user: { ...person("1", "Lou"), is_gm: true },
      together: null,
      facts: { gender: "woman", gender_shown: false, experience: null, experience_shown: false },
    });
    const { wrapper } = await mountAt("/profil/");
    expect(wrapper.text()).toContain(label);
    expect(wrapper.get("[aria-label=Rôles]").text()).toContain("Femme(non affiché aux membres)");
    wrapper.unmount();
  });

  it("keeps another member's kudos private: their count only", async () => {
    const { wrapper } = await mountAt("/membres/3/?onglet=remerciements");

    expect(wrapper.get("#remerciements").text()).toContain("2 pouces reçus");
    expect(wrapper.text()).toContain("Les remerciements sont privés : seul·e Camille peut les lire.");
    expect(apiGet).toHaveBeenCalledTimes(1);
    wrapper.unmount();
  });

  it("lists one's received kudos grouped by game, then the sent ones to rewrite", async () => {
    answer = profile({ user: { ...person("1", "Lou"), is_gm: true }, together: null });
    apiGet.mockImplementation(async (path: string) => {
      if (path === "/users/{userId}/profile/") return answer;
      if (path === "/users/{userId}/kudos/") return page([kudos(8, "2", "1", OTHER_GAME), kudos(7, "2", "1")]);
      if (path === "/users/me/kudos/sent/") return page([kudos(9, "1", "3")]);
      if (path === "/users/{userId}/gratitude/") return [LETTER];
      throw new Error(`unexpected ${path}`);
    });
    apiSend.mockResolvedValue({});
    const { wrapper, router } = await mountAt("/profil/");

    await router.push("/profil/?onglet=remerciements");
    await flushPromises();
    expect(apiGet).toHaveBeenCalledWith("/users/{userId}/kudos/", { userId: "1" }, { sort: "date", page: 1, per_page: 20 });
    await wrapper.get("select").setValue("game");
    await flushPromises();
    expect(apiGet).toHaveBeenCalledWith("/users/{userId}/kudos/", { userId: "1" }, { sort: "game", page: 1, per_page: 20 });
    expect(wrapper.findAll("#remerciements h3").map((h) => h.text())).toEqual(["Aliens", "La Nuit des Langoliers"]);
    expect(wrapper.get("#lettres h3").text()).toContain("Lettres de gratitude 2027 · 1 lettre");
    expect(wrapper.get("#lettres").text()).toContain("Une personne anonyme");
    expect(wrapper.get("#lettres").text()).toContain("Merci pour cette année !");

    await router.push("/profil/?onglet=remerciements&liste=envoyes");
    await flushPromises();
    expect(apiGet).toHaveBeenCalledWith("/users/me/kudos/sent/", {}, { sort: "game", page: 1, per_page: 20 });
    expect(wrapper.get('a[aria-current="page"].view-switch-item').text()).toBe("Envoyés");
    await wrapper.get('button[aria-label="Modifier le pouce laissé à Camille pour La Nuit des Langoliers"]').trigger("click");
    await flushPromises();
    const rewrite = wrapper.findAll("#remerciements form").find((form) => form.text().includes("Enregistrer"))!;
    await rewrite.get("textarea").setValue("Merci encore");
    await rewrite.trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/kudos/{kudosId}/", { kudosId: 9 }, { message: "Merci encore" });
    expect(wrapper.get('[role="status"]').text()).toBe("Pouce modifié.");
    wrapper.unmount();
  });

  it("links the network's people to their profile", async () => {
    const { wrapper } = await mountAt("/membres/3/?onglet=entourage");

    expect(wrapper.find('a[href="/membres/2/"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("MJ → joueur·euse de sa table");
    wrapper.unmount();
  });

  it("unfolds the games behind a count, and folds them back", async () => {
    const { wrapper } = await mountAt("/membres/3/?onglet=entourage");
    const count = wrapper.get('button[aria-label="2 annonces avec Yanis"]');

    expect(count.attributes("aria-expanded")).toBe("false");
    await count.trigger("click");
    const detail = wrapper.get(`#${count.attributes("aria-controls")}`);
    expect(count.attributes("aria-expanded")).toBe("true");
    expect(detail.findAll("a").map((a) => a.attributes("href"))).toEqual(["/annonces/brumes/", "/annonces/langoliers/"]);
    expect(detail.text()).toContain("MJ : Yanis · Camille à sa table");
    expect(detail.text()).toContain("14/12/2026");

    await count.trigger("click");
    expect(wrapper.find(`#${count.attributes("aria-controls")}`).exists()).toBe(false);
    wrapper.unmount();
  });

  it("says when the member does not exist", async () => {
    apiGet.mockRejectedValue(new ApiError(404, "NOT_FOUND", "nope"));
    const { wrapper } = await mountAt("/membres/9/");

    expect(wrapper.get("h1").text()).toBe("Membre introuvable");
    wrapper.unmount();
  });
});

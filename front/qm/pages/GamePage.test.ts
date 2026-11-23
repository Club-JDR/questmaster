import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import { createMemoryHistory, createRouter, type Router } from "vue-router";

import { ApiError } from "@shared/api/client";

import { takePendingFlashes } from "../flash";
import GamePage from "./GamePage.vue";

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

const GM = { id: "9", name: "Notsag", avatar: "/gm.webp" };
const PLAYER = { id: "5", name: "Jadow", avatar: "/p.webp" };
const TALLY = { oneshots: 1, campaigns: 0, sessions: 3 };

function gamePage(overrides: Record<string, unknown> = {}) {
  return {
    id: 1,
    slug: "la-nuit",
    name: "La Nuit des Dés",
    type: "campaign",
    status: "open",
    length: "3 sessions",
    gm_id: GM.id,
    system_id: 3,
    vtt_id: null,
    special_event_id: null,
    description: "**Gras**",
    restriction: "16+",
    restriction_tags: "gore",
    party_size: 4,
    party_selection: false,
    open_to_viewers: true,
    xp: "all",
    date: "2031-12-05T19:30:00+00:00",
    session_length: 4,
    frequency: "weekly",
    characters: "with_gm",
    classification: { action: 2 },
    ambience: ["epic"],
    complement: null,
    img: null,
    channel: "123",
    msg_id: "456",
    role: null,
    trophies_awarded: false,
    player_ids: [PLAYER.id],
    gm: GM,
    system: { id: 3, name: "L'Appel de Cthulhu", icon: null },
    vtt: null,
    special_event: null,
    players: [PLAYER],
    viewers: [],
    sessions: [{ id: 11, start: "2031-12-05T19:30:00+00:00", end: "2031-12-05T23:30:00+00:00" }],
    description_html: "<p><strong>Gras</strong></p>",
    complement_html: null,
    discord_sync: "done",
    channel_url: null,
    system_stats: { gm: TALLY, players: { [PLAYER.id]: TALLY } },
    ...overrides,
  };
}

let current = gamePage();
const pages: Record<string, ReturnType<typeof gamePage>> = {};

function respond() {
  apiGet.mockImplementation(async (path: string, params: { slug: string }) => {
    if (path === "/games/{slug}/page/") {
      const found = params.slug === current.slug ? current : pages[params.slug];
      if (!found) throw new ApiError(404, "NOT_FOUND", "nope");
      return found;
    }
    if (path === "/games/{slug}/events/") {
      return [
        {
          id: 1,
          timestamp: "2031-11-01T10:00:00+00:00",
          action: "register",
          game_id: 1,
          description: "Inscription",
          user_id: PLAYER.id,
          user: PLAYER,
        },
      ];
    }
    throw new Error(`unexpected ${path}`);
  });
}

function login(user: { id: string; is_gm?: boolean; is_admin?: boolean }) {
  session.status = "authenticated";
  session.user = { is_gm: false, is_admin: false, ...user };
}

async function mountAt(url = "/annonces/la-nuit/") {
  const router: Router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/annonces/:slug/", component: GamePage, meta: { title: "Annonce" } },
      { path: "/mes_annonces/", component: { template: "<p>liste</p>" } },
    ],
  });
  await router.push(url);
  const wrapper = mount(GamePage, { global: { plugins: [router] }, attachTo: document.body });
  await flushPromises();
  return { wrapper, router };
}

beforeEach(() => {
  apiGet.mockReset();
  apiSend.mockReset();
  apiSend.mockResolvedValue(undefined);
  current = gamePage();
  session.status = "anonymous";
  session.user = null;
  respond();
});
afterEach(() => {
  vi.useRealTimers();
  document.body.innerHTML = "";
});

describe("GamePage", () => {
  it("shows the game to anonymous visitors, with a login link to sign up", async () => {
    const { wrapper } = await mountAt();

    expect(wrapper.find("h1").text()).toBe("La Nuit des Dés");
    expect(wrapper.html()).toContain("<strong>Gras</strong>");
    expect(wrapper.find('a[href^="/login/"]').text()).toContain("Connectez-vous");
    expect(wrapper.find("#actionsPanel").exists()).toBe(false);
    expect(wrapper.find("#event-list").exists()).toBe(false);
    expect(document.title).toContain("La Nuit des Dés");
  });

  it("says when the game does not exist", async () => {
    const { wrapper } = await mountAt("/annonces/inconnue/");
    expect(wrapper.text()).toContain("Annonce introuvable.");
  });

  it("lets a member sign up once the reading countdown is over", async () => {
    vi.useFakeTimers();
    login({ id: "77" });
    const { wrapper } = await mountAt();
    const button = wrapper.find("#signup-btn");
    expect(button.attributes("disabled")).toBeDefined();

    await vi.advanceTimersByTimeAsync(10_000);
    expect(button.attributes("disabled")).toBeUndefined();

    current = gamePage({ players: [PLAYER, { id: "77", name: "Moi", avatar: "/m.webp" }] });
    await button.trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/games/{slug}/register/", { slug: "la-nuit" });
    expect(wrapper.find('[role="status"]').text()).toContain("Vous êtes inscrit·e.");
    expect(wrapper.find("#signup-btn").exists()).toBe(false);
  });

  it("sends a double-clicked sign-up once", async () => {
    vi.useFakeTimers();
    login({ id: "77" });
    const { wrapper } = await mountAt();
    await vi.advanceTimersByTimeAsync(10_000);

    // Both clicks land before the disabled state is rendered.
    const button = wrapper.find("#signup-btn").element as HTMLButtonElement;
    button.click();
    button.click();
    await flushPromises();

    expect(apiSend).toHaveBeenCalledOnce();
  });

  it("words a refused sign-up in French", async () => {
    vi.useFakeTimers();
    login({ id: "77" });
    apiSend.mockRejectedValue(new ApiError(409, "SCHEDULE_CONFLICT", "conflict"));
    const { wrapper } = await mountAt();
    await vi.advanceTimersByTimeAsync(10_000);

    await wrapper.find("#signup-btn").trigger("click");
    await flushPromises();

    expect(wrapper.find('[role="alert"]').text()).toContain(
      "Vous avez déjà une partie prévue à cette date et heure.",
    );
  });

  it("gives the GM the panel and the activity", async () => {
    login({ id: GM.id, is_gm: true });
    const { wrapper } = await mountAt();

    expect(wrapper.find("#actionsPanel").exists()).toBe(true);
    expect(wrapper.find("#signup-btn").exists()).toBe(false);
    expect(wrapper.find("#event-list").text()).toContain("joueur·euse : Jadow");
    expect(wrapper.find("#branchButton").attributes("href")).toBe("/annonces/la-nuit/brancher/");
    expect(wrapper.text()).toContain("1/3 sessions renseignées");
  });

  it("removes the marked players, past a refusal and someone already gone", async () => {
    login({ id: GM.id, is_gm: true });
    const others = ["6", "7"].map((id) => ({ id, name: `J${id}`, avatar: "/p.webp" }));
    current = gamePage({ players: [PLAYER, ...others] });
    const { wrapper } = await mountAt();
    for (const name of [PLAYER.name, "J6", "J7"])
      await wrapper.get(`button[aria-label="Retirer ${name}"]`).trigger("click");

    apiSend.mockImplementation(async (_method: string, _path: string, { userId }: { userId: string }) => {
      if (userId === PLAYER.id) throw new ApiError(400, "NOT_REGISTERED", "gone");
      if (userId === "6") throw new ApiError(500, "INTERNAL_ERROR", "no");
      current = gamePage({ players: [others[0]] });
    });
    const confirm = wrapper.findAll("#roster-removal button")[0]!;
    await confirm.trigger("click");
    await flushPromises();

    expect(apiSend.mock.calls.map(([, , params]) => params.userId)).toEqual([PLAYER.id, "6", "7"]);
    expect(wrapper.get("#roster-removal").text()).toContain("1 joueur·euse : J6");
    expect(wrapper.get("#playerListCard [role=alert]").text()).not.toBe("");
  });

  it("closes registrations", async () => {
    login({ id: GM.id, is_gm: true });
    const { wrapper } = await mountAt();

    await wrapper.find("#statusButton").trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/games/{slug}/close/", { slug: "la-nuit" });
    expect(wrapper.text()).toContain("Annonce La Nuit des Dés fermée.");
  });

  it("adds a session one week after the latest", async () => {
    login({ id: GM.id, is_gm: true });
    const { wrapper } = await mountAt();

    await wrapper.find("#addSessionButton").trigger("click");
    const inputs = wrapper.findAll('input[type="datetime-local"]');
    expect((inputs[0]?.element as HTMLInputElement).value).toBe("2031-12-12T20:30");
    await inputs[0]?.element.closest("form")?.dispatchEvent(new Event("submit"));
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith(
      "post",
      "/games/{slug}/sessions/",
      { slug: "la-nuit" },
      { start: "2031-12-12T20:30", end: "2031-12-13T00:30" },
    );
  });

  it("reports the notification's overflow in the dialog", async () => {
    login({ id: GM.id, is_gm: true });
    apiSend.mockRejectedValue(
      new ApiError(400, "MESSAGE_TOO_LONG", "too long", { field: "message", overflow: 12 }),
    );
    const { wrapper } = await mountAt();

    await wrapper.find("#notifyButton").trigger("click");
    const textarea = wrapper.find("textarea[maxlength]");
    await textarea.setValue("Ce soir !");
    await textarea.element.closest("form")?.dispatchEvent(new Event("submit"));
    await flushPromises();

    expect(wrapper.text()).toContain("trop long de 12 caractères");
  });

  it("deletes a draft and goes to the GM's games with a message", async () => {
    login({ id: GM.id, is_gm: true });
    current = gamePage({ status: "draft", discord_sync: null });
    const { wrapper, router } = await mountAt();

    await wrapper.find("#archiveButton").trigger("click");
    const confirm = wrapper.findAll("button").find((b) => b.text() === "Supprimer");
    await confirm?.trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("delete", "/games/{slug}/", { slug: "la-nuit" });
    expect(router.currentRoute.value.path).toBe("/mes_annonces/");
    expect(takePendingFlashes()).toEqual([
      { category: "success", message: "Annonce supprimée avec succès." },
    ]);
  });

  it("offers the campaign's players after branching a one-shot", async () => {
    login({ id: GM.id, is_gm: true });
    pages["la-campagne"] = gamePage({ slug: "la-campagne", players: [PLAYER, GM] });
    const { wrapper, router } = await mountAt("/annonces/la-nuit/?branch_from=la-campagne");

    expect(wrapper.text()).toContain("Reporter les joueur·euses");
    await wrapper.find("#branch-9").setValue(false);
    const confirm = wrapper.findAll("button").find((b) => b.text().includes("Confirmer"));
    await confirm?.trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith(
      "post",
      "/games/{slug}/players/carry-over/",
      { slug: "la-nuit" },
      { source_slug: "la-campagne", player_ids: [PLAYER.id] },
    );
    expect(router.currentRoute.value.query).toEqual({});
  });

  it("shows what changed when going back to the tab, not under an open dialog", async () => {
    login({ id: GM.id, is_gm: true });
    const { wrapper } = await mountAt();
    current = gamePage({ players: [PLAYER, { id: "6", name: "Nouvelle", avatar: "/n.webp" }] });

    await wrapper.find("#notifyButton").trigger("click");
    document.dispatchEvent(new Event("visibilitychange"));
    await flushPromises();
    expect(wrapper.find("#playerListCard").text()).not.toContain("Nouvelle");
    wrapper.unmount();

    current = gamePage();
    const again = await mountAt();
    current = gamePage({ players: [PLAYER, { id: "6", name: "Nouvelle", avatar: "/n.webp" }] });
    document.dispatchEvent(new Event("visibilitychange"));
    await flushPromises();
    expect(again.wrapper.find("#playerListCard").text()).toContain("Nouvelle");
  });

  it("polls while the Discord setup is pending", async () => {
    vi.useFakeTimers();
    login({ id: GM.id, is_gm: true });
    current = gamePage({ discord_sync: "pending", channel_url: null });
    const { wrapper } = await mountAt();
    expect(wrapper.text()).toContain("Salon Discord en cours de création");

    current = gamePage({ channel_url: "https://discord.com/channels/1/123" });
    await vi.advanceTimersByTimeAsync(5_000);
    await flushPromises();

    expect(wrapper.find("#channel-btn").attributes("href")).toBe(
      "https://discord.com/channels/1/123",
    );
  });
});

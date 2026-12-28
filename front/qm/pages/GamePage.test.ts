import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, reactive } from "vue";
import { createMemoryHistory, createRouter, type Router } from "vue-router";

import { ApiError } from "@shared/api/client";
import { clearCache } from "@shared/resourceCache";

import { takePendingFlashes } from "../flash";
import { resetAcceptedRules } from "../rules";
import GamePage from "./GamePage.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();
const session = reactive({
  status: "anonymous" as "anonymous" | "authenticated",
  user: null as Record<"id" | "name" | "avatar", string> & Record<"is_gm" | "is_admin", boolean> | null,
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

// CodeMirror does not run in jsdom: a plain textarea stands for the editor.
vi.mock("../components/forms/MarkdownEditor.vue", () => ({
  default: defineComponent({
    props: { modelValue: { type: String, required: true } },
    setup: (props) => () => h("textarea", { value: props.modelValue }),
  }),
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
    discord_retry: null as { remaining: number; available_at: string } | null,
    channel_url: null,
    system_stats: { gm: TALLY, players: { [PLAYER.id]: TALLY } },
    declared_experience: {} as Record<string, number>,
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
    if (path === "/games/{slug}/") return current;
    if (path === "/systems/") return [{ id: 3, name: "L'Appel de Cthulhu", icon: null }];
    if (path === "/vtts/" || path === "/special-events/") return [];
    throw new Error(`unexpected ${path}`);
  });
}

function login(user: { id: string; is_gm?: boolean; is_admin?: boolean; rules_to_accept?: string[] }) {
  session.status = "authenticated";
  session.user = { name: "Moi", avatar: "/m.webp", is_gm: false, is_admin: false, rules_to_accept: [], ...user };
}

type Wrapper = Awaited<ReturnType<typeof mountAt>>["wrapper"];

function button(wrapper: Wrapper, text: string) {
  const found = wrapper.findAll("button").find((each) => each.text() === text);
  if (!found) throw new Error(`no button ${text}`);
  return found;
}

async function mountAt(url = "/annonces/la-nuit/") {
  const router: Router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/annonces/:slug/", component: GamePage, meta: { title: "Annonce" } },
      { path: "/", component: { template: "<p>tableau de bord</p>" } },
    ],
  });
  await router.push(url);
  const wrapper = mount(GamePage, { global: { plugins: [router] }, attachTo: document.body });
  await flushPromises();
  return { wrapper, router };
}

enableAutoUnmount(afterEach);

beforeEach(() => {
  apiGet.mockReset();
  apiSend.mockReset();
  apiSend.mockImplementation(async () => current);
  current = gamePage();
  session.status = "anonymous";
  session.user = null;
  respond();
});
afterEach(() => {
  vi.useRealTimers();
  resetAcceptedRules();
  document.body.innerHTML = "";
});

describe("GamePage", () => {
  it("shows the game to anonymous visitors, with a login link to sign up", async () => {
    const { wrapper } = await mountAt();

    expect(wrapper.find("h1").text()).toBe("La Nuit des Dés");
    expect(wrapper.html()).toContain("<strong>Gras</strong>");
    expect(wrapper.find('a[href^="/login/"]').text()).toContain("Se connecter");
    expect(wrapper.find("#actionsPanel").exists()).toBe(false);
    expect(wrapper.find("#event-list").exists()).toBe(false);
    expect(document.title).toContain("La Nuit des Dés");
  });

  it("says when the game does not exist", async () => {
    const { wrapper } = await mountAt("/annonces/inconnue/");
    // The error stands for the page: one heading, the tab named after it, a way out.
    expect(wrapper.findAll("h1").map((h1) => h1.text())).toEqual(["Annonce introuvable"]);
    expect(wrapper.get("[data-error=not-found]").text()).toContain("Erreur 404");
    expect(document.title).toContain("Annonce introuvable");
    expect(wrapper.get('a[href="/annonces/"]').text()).toContain("Voir les annonces");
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

  it("has the club's rules accepted before a first sign-up", async () => {
    vi.useFakeTimers();
    login({ id: "77", rules_to_accept: ["general"] });
    const { wrapper } = await mountAt();
    await vi.advanceTimersByTimeAsync(10_000);

    await wrapper.get("#signup-btn").trigger("click");
    await flushPromises();
    expect(apiSend).not.toHaveBeenCalled();
    const dialog = wrapper.get("dialog[open]");
    expect(dialog.text()).toContain("Avant de vous inscrire à une partie");
    expect(dialog.get("a").attributes("href")).toBe("/reglement/");

    await button(wrapper, "J'accepte le règlement").trigger("click");
    await flushPromises();
    expect(apiSend.mock.calls.map((call) => call[1])).toEqual([
      "/rules/{document}/acceptance/",
      "/games/{slug}/register/",
    ]);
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

  describe("before the answer", () => {
    const ME = { id: "77", name: "Moi", avatar: "/m.webp" };
    let answer: (error?: Error) => void;

    function holdWrites() {
      apiSend.mockImplementation(
        () =>
          new Promise((resolve, reject) => {
            answer = (error) => (error ? reject(error) : resolve(current));
          }),
      );
    }
    async function signUp() {
      vi.useFakeTimers();
      login({ id: "77" });
      holdWrites();
      const { wrapper } = await mountAt();
      await vi.advanceTimersByTimeAsync(10_000);
      await wrapper.get("#signup-btn").trigger("click");
      return wrapper;
    }
    const roster = (wrapper: Wrapper) => wrapper.get("#playerListCard").html();

    it("shows the new player, but neither says so nor gives the players' actions", async () => {
      const wrapper = await signUp();
      expect(roster(wrapper)).toContain("Moi");
      expect(wrapper.get("#signup-btn").text()).toBe("Inscription…");
      expect(wrapper.get("#signup-btn").attributes("disabled")).toBeDefined();
      expect(wrapper.text()).not.toContain("Vous êtes inscrit·e.");
      expect(wrapper.find("#alert-btn").exists()).toBe(false);

      current = gamePage({ players: [PLAYER, ME], status: "closed" });
      answer();
      await flushPromises();
      expect(wrapper.text()).toContain("Vous êtes inscrit·e.");
      expect(wrapper.find("#alert-btn").exists()).toBe(true);
      expect(wrapper.find("#signup-btn").exists()).toBe(false);
    });

    it("takes a refused sign-up back, without another countdown", async () => {
      const wrapper = await signUp();
      current = gamePage({ players: [PLAYER, { id: "6", name: "Rapide", avatar: "/r.webp" }] });
      answer(new ApiError(409, "GAME_FULL", "full"));
      await flushPromises();
      expect(roster(wrapper)).not.toContain("Moi");
      expect(roster(wrapper)).toContain("Rapide");
      expect(wrapper.get('[role="alert"]').text()).not.toBe("");
      expect(wrapper.get("#signup-btn").text()).toBe("S'inscrire");
      expect(wrapper.get("#signup-btn").attributes("disabled")).toBeUndefined();
    });

    it("keeps showing an accepted sign-up when the reload fails, until the next one", async () => {
      const wrapper = await signUp();
      apiGet.mockRejectedValue(new Error("network"));
      answer();
      await flushPromises();
      expect(roster(wrapper)).toContain("Moi");
      expect(wrapper.get("#signup-btn").text()).toBe("Inscrit·e");
      expect(wrapper.get("#signup-btn").attributes("disabled")).toBeDefined();

      current = gamePage({ players: [PLAYER, ME] });
      respond();
      document.dispatchEvent(new Event("visibilitychange"));
      await flushPromises();
      expect(wrapper.find("#signup-btn").exists()).toBe(false);
    });

    it("follows, and takes a refused follow back", async () => {
      login({ id: "77" });
      holdWrites();
      const { wrapper } = await mountAt();
      await button(wrapper, "Suivre en tant que spectateur·ice").trigger("click");
      expect(roster(wrapper)).toContain("Moi");
      button(wrapper, "Ne plus suivre");

      answer(new Error("network"));
      await flushPromises();
      expect(roster(wrapper)).not.toContain("Moi");
      button(wrapper, "Suivre en tant que spectateur·ice");
      expect(wrapper.get('[role="alert"]').text()).toContain("Impossible de suivre");
    });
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

    await wrapper.find("#statusSwitch").setValue(false);
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/games/{slug}/close/", { slug: "la-nuit" });
    expect(wrapper.text()).toContain("Annonce La Nuit des Dés fermée.");
  });

  it("adds a session one week after the latest", async () => {
    login({ id: GM.id, is_gm: true });
    const { wrapper } = await mountAt();

    await wrapper.find("#addSessionButton").trigger("click");
    const form = wrapper.get('form[aria-label="Ajouter une session"]');
    expect((form.get('input[type="date"]').element as HTMLInputElement).value).toBe("2031-12-12");
    expect(form.text()).toContain("vendredi 12/12/2031, 20:30 → 00:30 le lendemain (4h)");
    await form.get('input[type="text"]').setValue("2h30");
    await form.trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith(
      "post",
      "/games/{slug}/sessions/",
      { slug: "la-nuit" },
      { start: "2031-12-12T20:30", duration: "2h30" },
    );
    expect(wrapper.find('form[aria-label="Ajouter une session"]').exists()).toBe(true);
  });

  it("moves a session, keeping its duration", async () => {
    login({ id: GM.id, is_gm: true });
    const { wrapper } = await mountAt();

    await wrapper.get('button[aria-label="Éditer la session 1"]').trigger("click");
    const form = wrapper.get('form[aria-label="Éditer la session 1"]');
    await form.get('input[type="date"]').setValue("2031-12-06");
    await form.trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith(
      "patch",
      "/games/{slug}/sessions/{sessionId}/",
      { slug: "la-nuit", sessionId: 11 },
      { start: "2031-12-06T20:30", duration: "4h" },
    );
    expect(wrapper.find('form[aria-label="Éditer la session 1"]').exists()).toBe(false);
  });

  it("cancels a session once confirmed in its row", async () => {
    login({ id: GM.id, is_gm: true });
    const { wrapper } = await mountAt();

    await wrapper.get('button[aria-label="Supprimer la session 1"]').trigger("click");
    expect(apiSend).not.toHaveBeenCalled();
    const group = wrapper.get('[role="group"][aria-label="Annuler la session 1"]');
    expect(document.activeElement?.textContent).toContain("Garder");
    await group.findAll("button")[0]!.trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("delete", "/games/{slug}/sessions/{sessionId}/", {
      slug: "la-nuit",
      sessionId: 11,
    });
  });

  it("keeps a refused session's form open with the reason", async () => {
    login({ id: GM.id, is_gm: true });
    apiSend.mockRejectedValue(new ApiError(409, "SESSION_CONFLICT", "no"));
    const { wrapper } = await mountAt();

    await wrapper.get("#addSessionButton").trigger("click");
    const form = wrapper.get('form[aria-label="Ajouter une session"]');
    await form.trigger("submit");
    await flushPromises();
    expect(form.get('[role="alert"]').text()).toContain("chevauche");
  });

  it("folds the past sessions behind the coming ones", async () => {
    const old = { id: 10, start: "2020-01-01T19:30:00+00:00", end: "2020-01-01T23:30:00+00:00" };
    current = gamePage({ sessions: [old, ...gamePage().sessions] });
    const { wrapper } = await mountAt();
    expect(wrapper.findAll("#sessions-list > li")).toHaveLength(1);

    await wrapper.get('button[aria-controls="sessions-list"]').trigger("click");
    expect(wrapper.findAll("#sessions-list > li")).toHaveLength(2);
    wrapper.unmount();

    current = gamePage({ sessions: [old] });
    const again = await mountAt();
    expect(again.wrapper.findAll("#sessions-list > li")).toHaveLength(1);
  });

  it("offers to publish only a game opened without its announcement", async () => {
    login({ id: GM.id, is_gm: true });
    current = gamePage({ msg_id: null });
    const { wrapper } = await mountAt();
    await wrapper.get("#publishButton").trigger("click");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("post", "/games/{slug}/publish/", { slug: "la-nuit" }, {});
    wrapper.unmount();

    // The GM accepts the GMs' rules first; an admin publishing for them is not asked.
    apiSend.mockClear();
    clearCache();
    login({ id: GM.id, is_gm: true, rules_to_accept: ["gm"] });
    const gm = await mountAt();
    await gm.wrapper.get("#publishButton").trigger("click");
    await flushPromises();
    expect(apiSend).not.toHaveBeenCalled();
    expect(gm.wrapper.get("dialog[open]").text()).toContain("Avant de publier une annonce");
    gm.wrapper.unmount();

    for (const hidden of [gamePage(), gamePage({ msg_id: null, status: "closed" })]) {
      clearCache();
      current = hidden;
      const again = await mountAt();
      expect(again.wrapper.find("#publishButton").exists()).toBe(false);
      again.wrapper.unmount();
    }
  });

  it("reports the notification's overflow in the dialog", async () => {
    login({ id: GM.id, is_gm: true });
    apiSend.mockRejectedValue(
      new ApiError(400, "MESSAGE_TOO_LONG", "too long", { field: "message", overflow: 12 }),
    );
    const { wrapper } = await mountAt();

    await wrapper.find("#notifyButton").trigger("click");
    const textarea = wrapper.find("textarea[maxlength='1800']");
    await textarea.setValue("Ce soir !");
    await textarea.element.closest("form")?.dispatchEvent(new Event("submit"));
    await flushPromises();

    expect(wrapper.text()).toContain("trop long de 12 caractères");
  });

  it("reports the GM from a template, after a preview of what the admins get", async () => {
    login({ id: PLAYER.id });
    apiSend.mockResolvedValue(undefined);
    const { wrapper } = await mountAt();

    await wrapper.get("#alert-btn").trigger("click");
    await button(wrapper, "Problème avec le MJ").trigger("click");
    const textarea = wrapper.get("dialog textarea");
    expect((textarea.element as HTMLTextAreaElement).value).toContain("Ce qui s'est passé");
    const target = wrapper.get("dialog select");
    expect((target.element as HTMLSelectElement).value).toBe(GM.id);
    await textarea.setValue("Le MJ n'est pas venu.");
    await textarea.element.closest("form")?.dispatchEvent(new Event("submit"));
    await flushPromises();

    const preview = wrapper.get("dialog section");
    expect(preview.get("h3").text()).toBe("Signalement : Problème avec le MJ");
    expect(preview.text()).toContain("Vous (Joueur·euse)");
    expect(preview.text()).toContain("Notsag (MJ)");
    expect(preview.text()).toContain("Le MJ n'est pas venu.");
    expect(apiSend).not.toHaveBeenCalled();

    await button(wrapper, "Envoyer le signalement").trigger("click");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith(
      "post",
      "/games/{slug}/alert/",
      { slug: "la-nuit" },
      { message: "Le MJ n'est pas venu.", reason: "gm_issue", target_id: GM.id, session_id: 11 },
    );
  });

  it("offers the GM the players, not the templates about a GM", async () => {
    login({ id: GM.id, is_gm: true });
    const { wrapper } = await mountAt();

    await wrapper.get("#alert-btn").trigger("click");
    const labels = wrapper.findAll("dialog fieldset button").map((each) => each.text());
    expect(labels).toContain("Joueur·euse absent·e");
    expect(labels).not.toContain("Problème avec le MJ");
    await button(wrapper, "Joueur·euse absent·e").trigger("click");
    const options = wrapper.findAll("dialog select option").map((each) => each.text());
    expect(options).toContain("Jadow (Joueur·euse)");
    expect(options.join()).not.toContain("Notsag");
  });

  it("deletes a draft and goes to the dashboard with a message", async () => {
    login({ id: GM.id, is_gm: true });
    current = gamePage({ status: "draft", discord_sync: null });
    const { wrapper, router } = await mountAt();

    await wrapper.find("#archiveButton").trigger("click");
    const confirm = wrapper.findAll("button").find((b) => b.text() === "Supprimer");
    await confirm?.trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("delete", "/games/{slug}/", { slug: "la-nuit" });
    expect(router.currentRoute.value.path).toBe("/");
    expect(takePendingFlashes()).toEqual([
      { category: "success", message: "Annonce supprimée avec succès." },
    ]);
  });

  it("hands out no badges for a game without sessions, and says so", async () => {
    login({ id: GM.id, is_gm: true });
    current = gamePage({ sessions: [] });
    const { wrapper } = await mountAt();

    await wrapper.find("#archiveButton").trigger("click");
    const toggle = wrapper
      .findAll("label")
      .find((label) => label.text() === "Distribuer les badges")
      ?.find("input");

    expect(toggle?.attributes("disabled")).toBeDefined();
    expect(toggle?.attributes("aria-describedby")).toBe("no-badges");
    expect(wrapper.find("#no-badges").text()).toContain("aucun badge ne sera distribué");
  });

  it("lets the GM hand out the badges of a game with sessions", async () => {
    login({ id: GM.id, is_gm: true });
    const { wrapper } = await mountAt();

    await wrapper.find("#archiveButton").trigger("click");

    expect(wrapper.find("#no-badges").exists()).toBe(false);
    const toggle = wrapper
      .findAll("label")
      .find((label) => label.text() === "Distribuer les badges")
      ?.find("input");
    expect(toggle?.attributes("disabled")).toBeUndefined();
  });

  it("pauses a campaign until a day, then resumes it", async () => {
    login({ id: GM.id, is_gm: true });
    const { wrapper } = await mountAt();
    expect(wrapper.find("#pauseBanner").exists()).toBe(false);

    await wrapper.get("#pauseButton").trigger("click");
    await wrapper.get('input[type="date"]').setValue("2031-12-20");
    current = gamePage({ paused_at: "2031-12-06T10:00:00+00:00", paused_until: "2031-12-20" });
    await wrapper.get('input[type="date"]').element.closest("form")?.requestSubmit();
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith(
      "post",
      "/games/{slug}/pause/",
      { slug: "la-nuit" },
      { until: "2031-12-20" },
    );
    const banner = wrapper.get("#pauseBanner");
    expect(banner.text()).toContain("Campagne en pause jusqu'au 20 décembre 2031");
    expect(wrapper.find("#pauseButton").exists()).toBe(false);
    expect(wrapper.text()).not.toContain("pensez à planifier");

    current = gamePage();
    await button(wrapper, "Reprendre").trigger("click");
    await flushPromises();
    expect(apiSend).toHaveBeenLastCalledWith("post", "/games/{slug}/resume/", { slug: "la-nuit" });
    expect(wrapper.find("#pauseBanner").exists()).toBe(false);
  });

  it("words a resume refused while viewing as the GM", async () => {
    login({ id: GM.id, is_gm: true });
    current = gamePage({ paused_at: "2031-12-06T10:00:00+00:00", paused_until: null });
    const { wrapper } = await mountAt();
    apiSend.mockRejectedValueOnce(new ApiError(403, "VIEWING_AS", "x"));

    await button(wrapper, "Reprendre").trigger("click");
    await flushPromises();

    expect(wrapper.text()).toContain("Quittez l'incarnation pour changer le statut de cette annonce.");
  });

  it("tells a visitor about the pause, without its buttons, and pauses no one-shot", async () => {
    current = gamePage({ paused_at: "2031-12-06T10:00:00+00:00", paused_until: null });
    const visitor = await mountAt();
    expect(visitor.wrapper.get("#pauseBanner").text()).toBe("Campagne en pause.");
    expect(visitor.wrapper.find("#pauseBanner button").exists()).toBe(false);
    visitor.wrapper.unmount();

    login({ id: GM.id, is_gm: true });
    current = gamePage({ type: "oneshot" });
    const { wrapper } = await mountAt();
    expect(wrapper.find("#pauseButton").exists()).toBe(false);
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

  it("reopens from the cache, with its title, its polling and a reload", async () => {
    vi.useFakeTimers();
    login({ id: GM.id, is_gm: true });
    current = gamePage({ discord_sync: "pending" });
    (await mountAt()).wrapper.unmount();
    vi.advanceTimersByTime(20_000);

    document.title = "";
    current = gamePage({ name: "Renommée", discord_sync: "pending" });
    let answer: () => void = () => {};
    apiGet.mockImplementation(
      (path: string) =>
        new Promise((resolve) => {
          if (path === "/games/{slug}/page/") answer = () => resolve(current);
          else resolve([]);
        }),
    );
    const { wrapper } = await mountAt();
    expect(wrapper.get("h1").text()).toBe("La Nuit des Dés");
    expect(document.title).toContain("La Nuit des Dés");
    answer();
    await flushPromises();
    expect(wrapper.get("h1").text()).toBe("Renommée");

    respond();
    current = gamePage({ channel_url: "https://discord.com/channels/1/123" });
    await vi.advanceTimersByTimeAsync(5_000);
    expect(wrapper.find("#channel-btn").exists()).toBe(true);
  });

  describe("after a failed Discord setup", () => {
    const failed = (remaining: number, waitMs: number) =>
      gamePage({
        discord_sync: "failed",
        discord_retry: {
          remaining,
          available_at: new Date(Date.now() + waitMs).toISOString(),
        },
      });

    it("lets the GM retry, once the delay is over, then polls", async () => {
      vi.useFakeTimers();
      login({ id: GM.id, is_gm: true });
      current = failed(2, 60_000);
      const { wrapper } = await mountAt();
      const retry = () => wrapper.find("#retrySetupButton");
      expect(retry().attributes("disabled")).toBeDefined();
      expect(wrapper.text()).toContain("Nouvel essai possible à");
      await vi.advanceTimersByTimeAsync(60_000);
      expect(retry().attributes("disabled")).toBeUndefined();

      current = gamePage({ discord_sync: "pending" });
      await retry().trigger("click");
      await flushPromises();
      expect(apiSend).toHaveBeenCalledWith("post", "/games/{slug}/discord-setup/retry/", {
        slug: "la-nuit",
      });
      expect(wrapper.text()).toContain("Salon Discord en cours de création");
      current = failed(1, 900_000);
      await vi.advanceTimersByTimeAsync(5_000);
      expect(wrapper.text()).toContain("1 essai restant");
      expect(retry().attributes("disabled")).toBeDefined();
    });

    it("sends the GM to the admins once out of retries, and the players to either", async () => {
      login({ id: GM.id, is_gm: true });
      current = failed(0, -1);
      const { wrapper } = await mountAt();
      expect(wrapper.find("#retrySetupButton").exists()).toBe(false);
      expect(wrapper.text()).toContain("Contactez un·e administrateur·rice.");
      wrapper.unmount();

      clearCache();
      login({ id: PLAYER.id });
      current = gamePage({ discord_sync: "failed" });
      const player = await mountAt();
      expect(player.wrapper.find("#retrySetupButton").exists()).toBe(false);
      expect(player.wrapper.text()).toContain("Prévenez le·a MJ");
    });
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
    expect(wrapper.get('[role="status"]').text()).toContain("Le salon Discord est prêt.");
  });

  it("says when the Discord setup fails meanwhile", async () => {
    vi.useFakeTimers();
    login({ id: GM.id, is_gm: true });
    current = gamePage({ discord_sync: "pending" });
    const { wrapper } = await mountAt();
    current = gamePage({ discord_sync: "failed" });
    await vi.advanceTimersByTimeAsync(5_000);
    expect(wrapper.get('[role="alert"]').text()).toContain("Le salon Discord n'a pas pu être créé.");
  });

  describe("live updates", () => {
    class FakeStream {
      static CLOSED = 2;
      static all: FakeStream[] = [];
      readyState = 0;
      onopen: (() => void) | null = null;
      onmessage: (() => void) | null = null;
      onerror: (() => void) | null = null;
      constructor(public url: string) {
        FakeStream.all.push(this);
      }
      close() {
        this.readyState = FakeStream.CLOSED;
      }
    }
    const opened = () => FakeStream.all.filter((each) => each.readyState !== FakeStream.CLOSED);
    function only(): FakeStream {
      const [stream, ...others] = opened();
      if (!stream || others.length) throw new Error(`${opened().length} streams open`);
      return stream;
    }

    beforeEach(() => {
      FakeStream.all = [];
      vi.stubGlobal("EventSource", FakeStream);
    });
    afterEach(() => vi.unstubAllGlobals());

    it("follows the game, and says who signed up meanwhile, once", async () => {
      vi.useFakeTimers();
      login({ id: PLAYER.id });
      const { wrapper } = await mountAt();
      const stream = only();
      expect(stream.url).toBe("/api/v1/events/?game=1");
      stream.readyState = 1;
      stream.onopen?.();
      await flushPromises();
      expect(wrapper.get('[role="switch"]').attributes("aria-label")).toBe("Actualisation automatique");
      expect(wrapper.html()).toContain("Actualisation automatique : en direct");

      const ada = { id: "7", name: "Ada", avatar: "/a.webp" };
      current = gamePage({ players: [PLAYER, ada], player_ids: [PLAYER.id, ada.id] });
      stream.onmessage?.();
      await flushPromises();

      const region = wrapper.get('p[aria-live="polite"].sr-only');
      expect(region.text()).toBe("Ada s'est inscrit·e à la partie.");
      expect(wrapper.text()).toContain("Ada");
      stream.onmessage?.(); // nothing new: nothing more said
      await flushPromises();
      expect(region.text()).toBe("Ada s'est inscrit·e à la partie.");
      wrapper.unmount();
      expect(opened()).toEqual([]);
    });

    it("waits for the dialog to close", async () => {
      vi.useFakeTimers();
      login({ id: PLAYER.id });
      const { wrapper } = await mountAt();
      const stream = only();
      stream.onopen?.();
      const dialog = document.createElement("dialog");
      dialog.setAttribute("open", "");
      document.body.append(dialog);
      const loads = () => apiGet.mock.calls.filter(([path]) => path === "/games/{slug}/page/").length;
      const before = loads();

      stream.onmessage?.();
      await vi.advanceTimersByTimeAsync(3_000);
      expect(loads()).toBe(before);
      dialog.remove();
      await vi.advanceTimersByTimeAsync(1_000);
      expect(loads()).toBe(before + 1);
      wrapper.unmount();
    });

    it("leaves a draft alone", async () => {
      login({ id: GM.id, is_gm: true });
      current = gamePage({ status: "draft", discord_sync: null });
      const { wrapper } = await mountAt();
      expect(opened()).toEqual([]);
      expect(wrapper.find('[role="switch"][aria-label="Actualisation automatique"]').exists()).toBe(
        false,
      );
      wrapper.unmount();
    });
  });

  it("stops promising the Discord channel after two minutes", async () => {
    vi.useFakeTimers();
    login({ id: GM.id, is_gm: true });
    current = gamePage({ discord_sync: "pending" });
    const { wrapper } = await mountAt();
    await vi.advanceTimersByTimeAsync(120_000);
    expect(wrapper.text()).toContain("toujours en cours");
  });

  it("pins a success for a while, held under the pointer, and lets it be closed", async () => {
    vi.useFakeTimers();
    login({ id: GM.id, is_gm: true });
    const { wrapper } = await mountAt();
    await wrapper.find("#statusSwitch").setValue(false);
    await flushPromises();
    const message = wrapper.get('[role="status"]');
    const pinned = () => message.classes("sticky");
    expect(pinned()).toBe(true);

    await message.trigger("mouseenter");
    await vi.advanceTimersByTimeAsync(20_000);
    expect(pinned()).toBe(true);
    await message.trigger("mouseleave");
    await vi.advanceTimersByTimeAsync(8_000);
    expect(pinned()).toBe(false);
    expect(message.text()).toContain("fermée");

    await message.get('button[aria-label="Fermer"]').trigger("click");
    expect(message.text()).toBe("");
  });

  describe("edition in place", () => {
    const edition = (wrapper: Wrapper) =>
      wrapper.get<HTMLInputElement>("#editSwitch");

    async function edit() {
      login({ id: GM.id, is_gm: true });
      const mounted = await mountAt();
      await edition(mounted.wrapper).setValue(true);
      await settle();
      return mounted;
    }
    /** Navigation, data, then the fields' chunks. */
    async function settle() {
      await vi.dynamicImportSettled();
      await flushPromises();
    }

    it("replaces the texts with fields and sends only what changed", async () => {
      const { wrapper, router } = await edit();
      expect(router.currentRoute.value.query).toEqual({ edition: "1" });
      expect(edition(wrapper).element.checked).toBe(true);
      expect(document.title).toContain("La Nuit des Dés");
      expect(wrapper.get("#manageButton").attributes("disabled")).toBeDefined();
      expect(wrapper.get("#addSessionButton").attributes("disabled")).toBeDefined();

      await wrapper.get("#restriction_tags").setValue("gore, deuil");
      await wrapper.get("#party_size_input").setValue(5);
      expect(wrapper.text()).toContain("Modifications non enregistrées");
      await button(wrapper, "Enregistrer").trigger("click");
      await settle();

      expect(apiSend).toHaveBeenCalledExactlyOnceWith(
        "patch",
        "/games/{slug}/",
        { slug: "la-nuit" },
        { restriction_tags: "gore, deuil", party_size: 5 },
      );
      expect(wrapper.find("#restriction_tags").exists()).toBe(false);
      expect(router.currentRoute.value.query).toEqual({});
      expect(wrapper.text()).toContain("Annonce modifiée.");
    });

    it("follows a renamed announcement to its new address", async () => {
      const { wrapper, router } = await edit();
      await wrapper.get("#game_name").setValue("La Nuit Noire");
      apiSend.mockImplementation(async () => {
        current = gamePage({ slug: "la-nuit-noire", name: "La Nuit Noire" });
        return current;
      });
      await button(wrapper, "Enregistrer").trigger("click");
      await settle();
      expect(router.currentRoute.value.fullPath).toBe("/annonces/la-nuit-noire/");
      expect(wrapper.get("h1").text()).toBe("La Nuit Noire");
      expect(document.title).toContain("La Nuit Noire");
      expect(wrapper.text()).toContain("Annonce modifiée.");
    });

    it("turns off at once with nothing changed", async () => {
      const { wrapper } = await edit();
      await edition(wrapper).setValue(false);
      await settle();
      expect(wrapper.find("#restriction_tags").exists()).toBe(false);
      expect(apiSend).not.toHaveBeenCalled();
    });

    it("asks what to do with unsaved changes when turned off", async () => {
      const { wrapper } = await edit();
      await wrapper.get("#restriction_tags").setValue("autre");
      await edition(wrapper).setValue(false);
      await settle();
      expect(edition(wrapper).element.checked).toBe(true);
      expect(wrapper.text()).toContain("Enregistrer vos modifications avant de repasser en lecture ?");

      await button(wrapper, "Continuer l'édition").trigger("click");
      expect((wrapper.get("#restriction_tags").element as HTMLInputElement).value).toBe("autre");
      await edition(wrapper).setValue(false);
      await button(wrapper, "Abandonner").trigger("click");
      await settle();
      expect(wrapper.find("#restriction_tags").exists()).toBe(false);
      expect(apiSend).not.toHaveBeenCalled();
    });

    it("keeps the fields when the save is refused", async () => {
      const { wrapper } = await edit();
      apiSend.mockRejectedValue(new ApiError(400, "VALIDATION_ERROR", "img", { field: "img" }));
      await wrapper.get("#restriction_tags").setValue("autre");
      await button(wrapper, "Enregistrer").trigger("click");
      await settle();
      expect(wrapper.get(".edit-bar [role=alert]").text()).toContain("lien direct de l'image");
      expect(wrapper.find("#restriction_tags").exists()).toBe(true);
    });

    it("moves the first session with the date, unless told not to", async () => {
      const { wrapper } = await edit();
      const box = () => wrapper.find<HTMLInputElement>("#move_first_session");
      expect(box().exists()).toBe(false);
      await wrapper.get("#game_date").setValue("2031-12-12T20:30");
      expect(box().element.checked).toBe(true);
      await box().setValue(false);
      apiSend.mockRejectedValue(new ApiError(409, "SESSION_CONFLICT", "no"));
      await button(wrapper, "Enregistrer").trigger("click");
      await settle();
      expect(apiSend).toHaveBeenLastCalledWith("patch", "/games/{slug}/", { slug: "la-nuit" }, { date: "2031-12-12T20:30" });

      await box().setValue(true);
      await button(wrapper, "Enregistrer").trigger("click");
      await settle();
      expect(apiSend).toHaveBeenLastCalledWith("patch", "/games/{slug}/", { slug: "la-nuit" }, {
        date: "2031-12-12T20:30",
        move_first_session: true,
      });
      expect(wrapper.get(".edit-bar [role=alert]").text()).toContain("La première session chevaucherait");
    });

    it("refuses an invalid field", async () => {
      const { wrapper } = await edit();
      await wrapper.get("#party_size_input").setValue("");
      await button(wrapper, "Enregistrer").trigger("click");
      await settle();
      expect(apiSend).not.toHaveBeenCalled();
    });

    it("is neither for players nor for drafts", async () => {
      login({ id: PLAYER.id });
      const { wrapper } = await mountAt("/annonces/la-nuit/?edition=1");
      await settle();
      expect(wrapper.find("#editSwitch").exists()).toBe(false);
      expect(wrapper.find("#restriction_tags").exists()).toBe(false);
      wrapper.unmount();

      login({ id: GM.id, is_gm: true });
      clearCache();
      current = gamePage({ status: "draft", discord_sync: null });
      const draft = await mountAt();
      expect(draft.wrapper.find("#editSwitch").exists()).toBe(false);
      expect(draft.wrapper.get("#editButton").attributes("href")).toBe("/annonces/la-nuit/editer/");
    });
  });
});

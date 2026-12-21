import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, reactive } from "vue";
import { createMemoryHistory, createRouter, type Router } from "vue-router";

import { ApiError } from "@shared/api/client";

import { takePendingFlashes } from "../flash";
import { closeDrafts, DRAFT_DELAY_MS, DRAFT_MAX_AGE_MS, reopenDrafts } from "../gameDraft";
import { resetAcceptedRules } from "../rules";
import GameFormPage from "./GameFormPage.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: { id: "9", is_gm: true, is_admin: false, can_post_games: true, rules_to_accept: [] } as Record<string, unknown>,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));
// CodeMirror does not run in jsdom: a plain textarea stands for the editor.
vi.mock("../components/forms/MarkdownEditor.vue", () => ({
  default: defineComponent({
    props: { modelValue: { type: String, required: true }, labelId: String, invalid: Boolean },
    emits: ["update:modelValue"],
    setup(props, { emit, expose }) {
      expose({ focus: () => undefined });
      return () =>
        h("textarea", {
          "aria-labelledby": props.labelId,
          "data-invalid": props.invalid,
          value: props.modelValue,
          onInput: (event: Event) => emit("update:modelValue", (event.target as HTMLTextAreaElement).value),
        });
    },
  }),
}));

const DEFAULTS = {
  type: "oneshot",
  system_id: 3,
  vtt_id: null,
  session_length: 3.5,
  party_size: 4,
  party_selection: false,
  xp: "all",
  characters: "with_gm",
  ambience: [],
  description: "Mon canevas",
  complement: "",
};

function game(overrides: Record<string, unknown> = {}) {
  return {
    id: 1,
    slug: "la-nuit",
    name: "La Nuit",
    type: "oneshot",
    status: "draft",
    length: "1 session",
    gm_id: "9",
    system_id: 3,
    vtt_id: null,
    special_event_id: null,
    description: "Desc",
    restriction: "all",
    restriction_tags: null,
    party_size: 4,
    party_selection: false,
    open_to_viewers: false,
    date: "2031-07-01T18:30:00+00:00",
    frequency: null,
    img: null,
    xp: "all",
    characters: "with_gm",
    session_length: 4,
    classification: {},
    ambience: [],
    complement: null,
    special_event: null,
    ...overrides,
  };
}

let current = game();

function respond() {
  apiGet.mockImplementation(async (path: string) => {
    if (path === "/users/me/game-form-defaults/") return DEFAULTS;
    if (path === "/games/{slug}/") return current;
    if (path === "/games/{slug}/branch-defaults/") {
      if (current.type !== "campaign") throw new ApiError(409, "GAME_NOT_BRANCHABLE", "no");
      return { source: { slug: current.slug, name: current.name }, defaults: { ...DEFAULTS, party_size: 2 } };
    }
    if (path === "/systems/") return [{ id: 3, name: "Cthulhu", icon: null }];
    if (path === "/vtts/") return [];
    if (path === "/special-events/") return [{ id: 7, name: "Halloween", emoji: "🎃", color: 0xff8800, active: true }];
    throw new Error(`unexpected ${path}`);
  });
  apiSend.mockImplementation(async (method: string, path: string, params: { slug?: string }, body: { name?: string }) => {
    if (path === "/games/") return { ...current, slug: "nouvelle", name: body.name };
    if (path === "/games/{slug}/") return { ...current, ...body };
    if (path === "/games/{slug}/publish/") return { ...current, slug: params.slug };
    if (path === "/rules/{document}/acceptance/") return { document: "gm", number: 1, already: false };
    throw new Error(`unexpected ${method} ${path}`);
  });
}

const FORM_PATHS = [
  ["/annonce/", "new"],
  ["/annonces/:slug/editer/", "edit"],
  ["/annonces/:slug/cloner/", "clone"],
  ["/annonces/:slug/brancher/", "branch"],
] as const;

async function mountAt(url: string) {
  const router: Router = createRouter({
    history: createMemoryHistory(),
    routes: [
      ...FORM_PATHS.map(([path, mode]) => ({ path, component: GameFormPage, meta: { gameForm: mode } })),
      { path: "/annonces/:slug/", component: { template: "<p>page</p>" } },
    ],
  });
  await router.push(url);
  const wrapper = mount(GameFormPage, { global: { plugins: [router] }, attachTo: document.body });
  await flushPromises();
  return { wrapper, router };
}

async function submit(wrapper: Awaited<ReturnType<typeof mountAt>>["wrapper"], action: string) {
  const button = wrapper.find(`button[type=submit][value="${action}"]`);
  await wrapper.find("form:not([method=dialog])").trigger("submit", { submitter: button.element });
  await flushPromises();
}

beforeEach(() => {
  current = game();
  session.user = { id: "9", is_gm: true, is_admin: false, can_post_games: true, rules_to_accept: [] };
  respond();
});
// A form left mounted keeps its draft timer: on a slow run (coverage), it would fire in a later test.
enableAutoUnmount(afterEach);
afterEach(() => {
  vi.clearAllMocks();
  takePendingFlashes();
  resetAcceptedRules();
  document.body.innerHTML = "";
});

describe("new game", () => {
  it("starts from the GM's defaults and saves a draft", async () => {
    const { wrapper, router } = await mountAt("/annonce/");
    expect(wrapper.find("h1").text()).toContain("Nouvelle annonce");
    expect((wrapper.find("#game_system").element as HTMLInputElement).value).toBe("Cthulhu");
    expect((wrapper.find("textarea").element as HTMLTextAreaElement).value).toBe("Mon canevas");

    await wrapper.find("#game_name").setValue("Ma partie");
    await submit(wrapper, "draft");

    expect(apiSend).toHaveBeenCalledWith("post", "/games/", {}, expect.objectContaining({ name: "Ma partie", system_id: 3 }));
    expect(apiSend).toHaveBeenCalledTimes(1);
    expect(router.currentRoute.value.fullPath).toBe("/annonces/nouvelle/");
    expect(takePendingFlashes()).toEqual([{ category: "success", message: "Annonce Ma partie enregistrée." }]);
  });

  it("publishes after creating", async () => {
    const { wrapper } = await mountAt("/annonce/");
    await wrapper.find("#game_name").setValue("Ma partie");
    await wrapper.find("#game_date").setValue("2031-01-01T20:30");
    await submit(wrapper, "open");

    expect(apiSend).toHaveBeenLastCalledWith("post", "/games/{slug}/publish/", { slug: "nouvelle" }, {
      silent: false,
      allow_past_date: false,
    });
  });

  it("has the GMs' rules accepted before a first publish", async () => {
    session.user = { id: "9", is_gm: true, is_admin: false, can_post_games: true, rules_to_accept: ["gm"] };
    const { wrapper } = await mountAt("/annonce/");
    await wrapper.find("#game_name").setValue("Ma partie");
    await wrapper.find("#game_date").setValue("2031-01-01T20:30");
    await submit(wrapper, "open");

    expect(apiSend).not.toHaveBeenCalled();
    const dialog = wrapper.get("dialog[open]");
    expect(dialog.text()).toContain("Avant de publier une annonce");
    await dialog.findAll("button").find((b) => b.text() === "J'accepte le règlement")!.trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenNthCalledWith(1, "post", "/rules/{document}/acceptance/", { document: "gm" });
    expect(apiSend).toHaveBeenLastCalledWith("post", "/games/{slug}/publish/", { slug: "nouvelle" }, {
      silent: false,
      allow_past_date: false,
    });
  });

  it("asks before publishing at a past date, then confirms it", async () => {
    const { wrapper } = await mountAt("/annonce/");
    await wrapper.find("#game_name").setValue("Ma partie");
    await wrapper.find("#game_date").setValue("2020-01-01T20:30");
    await submit(wrapper, "open-silent");

    expect(apiSend).not.toHaveBeenCalled();
    const dialog = wrapper.find("dialog");
    expect(dialog.text()).toContain("Date dans le passé");
    await dialog.findAll("button").find((b) => b.text().includes("Publier quand même"))!.trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenLastCalledWith("post", "/games/{slug}/publish/", { slug: "nouvelle" }, {
      silent: true,
      allow_past_date: true,
    });
  });

  it("sends the GM to the draft's edit form when publishing fails", async () => {
    const { wrapper, router } = await mountAt("/annonce/");
    apiSend.mockImplementation(async (_m: string, path: string) => {
      if (path === "/games/") return { ...current, slug: "nouvelle" };
      throw new ApiError(403, "GAME_POSTING_BLOCKED", "blocked");
    });
    await wrapper.find("#game_name").setValue("Ma partie");
    await wrapper.find("#game_date").setValue("2031-01-01T20:30");
    await submit(wrapper, "open");

    expect(router.currentRoute.value.fullPath).toBe("/annonces/nouvelle/editer/");
    expect(takePendingFlashes()[0]).toMatchObject({ category: "warning", message: expect.stringContaining("pas autorisé·e") });
  });

  it("requires a description", async () => {
    const { wrapper } = await mountAt("/annonce/");
    await wrapper.find("#game_name").setValue("Ma partie");
    await wrapper.find("textarea").setValue("  ");
    await submit(wrapper, "draft");

    expect(apiSend).not.toHaveBeenCalled();
    expect(wrapper.find("textarea").attributes("data-invalid")).toBe("true");
  });

  it("shows an invalid image error in French", async () => {
    apiSend.mockRejectedValue(new ApiError(400, "VALIDATION_ERROR", "img", { field: "img" }));
    const { wrapper } = await mountAt("/annonce/");
    await wrapper.find("#game_name").setValue("Ma partie");
    await submit(wrapper, "draft");

    expect(wrapper.find("[role=alert]").text()).toContain("lien direct de l'image");
  });

  it("is refused to a GM barred from posting", async () => {
    session.user = { id: "9", is_gm: true, is_admin: false, can_post_games: false, rules_to_accept: [] };
    const { wrapper } = await mountAt("/annonce/");
    expect(wrapper.find("#game_name").exists()).toBe(false);
    expect(wrapper.find("[role=alert]").text()).toContain("pas autorisé·e à poster");
  });

  it("is refused to a player", async () => {
    session.user = { id: "5", is_gm: false, is_admin: false, can_post_games: true, rules_to_accept: [] };
    const { wrapper } = await mountAt("/annonce/");
    expect(wrapper.find("[role=alert]").text()).toContain("Vous devez être MJ");
    expect(apiGet).not.toHaveBeenCalledWith("/users/me/game-form-defaults/");
  });

  it("is refused to an admin who is not a GM", async () => {
    session.user = { id: "9", is_gm: false, is_admin: true, can_post_games: true, rules_to_accept: [] };
    const { wrapper } = await mountAt("/annonce/");
    expect(wrapper.find("[role=alert]").text()).toContain("Vous devez être MJ");
  });
});

describe("edit", () => {
  it("saves a draft's changes and may publish it", async () => {
    const { wrapper, router } = await mountAt("/annonces/la-nuit/editer/");
    expect((wrapper.find("#game_name").element as HTMLInputElement).value).toBe("La Nuit");
    expect((wrapper.find("#game_date").element as HTMLInputElement).value).toBe("2031-07-01T20:30");
    await submit(wrapper, "open");

    expect(apiSend).toHaveBeenNthCalledWith(1, "patch", "/games/{slug}/", { slug: "la-nuit" }, expect.any(Object));
    expect(apiSend).toHaveBeenNthCalledWith(2, "post", "/games/{slug}/publish/", { slug: "la-nuit" }, expect.any(Object));
    expect(router.currentRoute.value.fullPath).toBe("/annonces/la-nuit/");
    expect(takePendingFlashes()[0]!.message).toMatch(/^Annonce modifiée et postée\./);
  });

  it("sends an open game to its page's edition", async () => {
    current = game({ status: "open" });
    const { router } = await mountAt("/annonces/la-nuit/editer/");
    expect(router.currentRoute.value.fullPath).toBe("/annonces/la-nuit/?edition=1");
  });

  it("locks the event and publishing of an archived game", async () => {
    current = game({ status: "archived", special_event_id: 7, special_event: { id: 7, name: "Halloween", active: true } });
    const { wrapper } = await mountAt("/annonces/la-nuit/editer/");
    expect(wrapper.find('button[value="open"]').attributes("disabled")).toBeDefined();
    expect(wrapper.find('input[value="campaign"]').attributes("disabled")).toBeDefined();
    expect((wrapper.find('input[value="event-7"]').element as HTMLInputElement).checked).toBe(true);

    await submit(wrapper, "draft");
    expect(apiSend).toHaveBeenCalledTimes(1);
  });

  it("is refused to another GM", async () => {
    current = game({ gm_id: "1" });
    const { wrapper } = await mountAt("/annonces/la-nuit/editer/");
    expect(wrapper.find("#game_name").exists()).toBe(false);
    expect(wrapper.find("[role=alert]").text()).toContain("Seul·e le·a MJ");
  });

  it("is open to an admin", async () => {
    current = game({ gm_id: "1" });
    session.user = { id: "9", is_gm: false, is_admin: true, can_post_games: true };
    const { wrapper } = await mountAt("/annonces/la-nuit/editer/");
    expect(wrapper.find("#game_name").exists()).toBe(true);
  });
});

describe("clone and branch", () => {
  it("clones into a new game", async () => {
    const { wrapper } = await mountAt("/annonces/la-nuit/cloner/");
    expect((wrapper.find("#game_name").element as HTMLInputElement).value).toBe("La Nuit");
    await submit(wrapper, "draft");
    expect(apiSend).toHaveBeenCalledWith("post", "/games/", {}, expect.objectContaining({ name: "La Nuit" }));
  });

  it("branches a campaign: created, opened silently, then the roster step", async () => {
    current = game({ type: "campaign", status: "open" });
    const { wrapper, router } = await mountAt("/annonces/la-nuit/brancher/");
    expect(wrapper.find("h1").text()).toContain("One-shot ponctuel pour « La Nuit »");
    expect((wrapper.find("#party_size_input").element as HTMLInputElement).value).toBe("2");

    await wrapper.find("#game_name").setValue("Rattrapage");
    await wrapper.find("#game_date").setValue("2031-01-01T20:30");
    await submit(wrapper, "open-silent");

    expect(apiSend).toHaveBeenLastCalledWith("post", "/games/{slug}/publish/", { slug: "nouvelle" }, {
      silent: true,
      allow_past_date: false,
    });
    expect(router.currentRoute.value.fullPath).toBe("/annonces/nouvelle/?branch_from=la-nuit");
    expect(takePendingFlashes()[0]!.message).toBe("One-shot « Rattrapage » créé.");
  });

  it.each(["cloner", "brancher"])("lets an admin who is not a GM in (%s)", async (action) => {
    current = game({ type: "campaign", status: "open", gm_id: "1" });
    session.user = { id: "9", is_gm: false, is_admin: true, can_post_games: true };
    const { wrapper } = await mountAt(`/annonces/la-nuit/${action}/`);
    expect(wrapper.find("#game_name").exists()).toBe(true);
  });

  it.each(["cloner", "brancher"])("is refused to a player (%s)", async (action) => {
    session.user = { id: "5", is_gm: false, is_admin: false, can_post_games: true };
    const { wrapper } = await mountAt(`/annonces/la-nuit/${action}/`);
    expect(wrapper.find("[role=alert]").text()).toContain("Vous devez être MJ");
  });

  it("refuses to branch a one-shot", async () => {
    const { wrapper } = await mountAt("/annonces/la-nuit/brancher/");
    expect(wrapper.find("[role=alert]").text()).toContain("Seule une campagne publiée");
    expect(wrapper.find("a").attributes("href")).toBe("/annonces/la-nuit/");
  });
});

describe("an unsaved form", () => {
  const KEY = "qm_game_draft:9:new:";
  const stored = () => JSON.parse(localStorage.getItem(KEY) ?? "null") as { values: { name: string } } | null;
  const name = (wrapper: Awaited<ReturnType<typeof mountAt>>["wrapper"]) =>
    wrapper.get<HTMLInputElement>("#game_name");

  beforeEach(() => {
    localStorage.clear();
    reopenDrafts();
  });
  afterEach(() => {
    vi.useRealTimers();
    localStorage.clear();
  });

  async function type(text: string, url = "/annonce/") {
    const mounted = await mountAt(url);
    vi.useFakeTimers();
    await name(mounted.wrapper).setValue(text);
    vi.advanceTimersByTime(DRAFT_DELAY_MS);
    return mounted;
  }

  it("is kept, then offered and put back", async () => {
    (await type("La Brume")).wrapper.unmount();
    expect(stored()?.values.name).toBe("La Brume");

    const { wrapper } = await mountAt("/annonce/");
    expect(name(wrapper).element.value).toBe("");
    expect(wrapper.text()).toContain("« La Brume »");
    await name(wrapper).setValue("Autre");
    vi.advanceTimersByTime(DRAFT_DELAY_MS);
    expect(stored()?.values.name).toBe("La Brume"); // undecided

    await wrapper.get("#restoreDraft").trigger("click");
    await flushPromises();
    expect(name(wrapper).element.value).toBe("La Brume");
    expect(wrapper.find("#restoreDraft").exists()).toBe(false);
    expect(document.activeElement).toBe(name(wrapper).element);
  });

  it("is forgotten on request", async () => {
    (await type("La Brume")).wrapper.unmount();
    const { wrapper } = await mountAt("/annonce/");
    await wrapper.get("#dropDraft").trigger("click");
    expect(stored()).toBeNull();
    expect(wrapper.find("#dropDraft").exists()).toBe(false);
  });

  it("is kept when the page closes before the delay, forgotten once saved", async () => {
    const { wrapper } = await mountAt("/annonce/");
    await name(wrapper).setValue("La Brume");
    window.dispatchEvent(new Event("pagehide"));
    expect(stored()?.values.name).toBe("La Brume");

    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledOnce();
    expect(stored()).toBeNull();
  });

  it("tells when the game was modified since", async () => {
    (await type("La Brume", "/annonces/la-nuit/editer/")).wrapper.unmount();
    current = game({ description: "Réécrite par un admin" });
    const { wrapper } = await mountAt("/annonces/la-nuit/editer/");
    expect(wrapper.text()).toContain("L'annonce a été modifiée depuis");
  });

  it.each([
    ["expired", () => ({ ...JSON.parse(localStorage.getItem(KEY)!), savedAt: Date.now() - DRAFT_MAX_AGE_MS })],
    ["from another version", () => ({ savedAt: Date.now(), base: {}, values: { name: "x" } })],
  ])("is not offered when %s", async (_why, draft) => {
    (await type("La Brume")).wrapper.unmount();
    localStorage.setItem(KEY, JSON.stringify(draft()));
    const { wrapper } = await mountAt("/annonce/");
    expect(wrapper.find("#restoreDraft").exists()).toBe(false);
    expect(stored()).toBeNull();
  });

  it("is never kept after a logout, nor by an admin viewing as the member", async () => {
    const { wrapper } = await type("La Brume");
    closeDrafts();
    window.dispatchEvent(new Event("pagehide"));
    expect(stored()).toBeNull();
    wrapper.unmount();

    reopenDrafts();
    const member = session.user;
    session.user = { ...member, impersonator: { id: "1", name: "Admin" } };
    (await type("La Brume")).wrapper.unmount();
    session.user = member;
    expect(stored()).toBeNull();
  });
});

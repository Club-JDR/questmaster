import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, reactive } from "vue";
import { createMemoryHistory, createRouter, type Router } from "vue-router";

import { ApiError } from "@shared/api/client";

import PreferencesPage from "./PreferencesPage.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: { id: "9", is_gm: true } as Record<string, unknown>,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));
vi.mock("../components/forms/MarkdownEditor.vue", () => ({
  default: defineComponent({
    props: { modelValue: { type: String, required: true }, labelId: String },
    emits: ["update:modelValue"],
    setup(props, { emit, expose }) {
      expose({ focus: () => undefined });
      return () =>
        h("textarea", {
          id: props.labelId,
          value: props.modelValue,
          onInput: (event: Event) => emit("update:modelValue", (event.target as HTMLTextAreaElement).value),
        });
    },
  }),
}));

const SAVED = { game_defaults: { type: "campaign", system_id: 3, party_size: 5, ambience: ["epic"] } };
const PLAYER = { system_ids: [3], ambiences: ["chill"], vtt_ids: [], availability: [{ weekday: 2, start: "20:00", end: "23:30" }] };
const GM_FORM = "form[aria-labelledby=game-defaults-title]";
const PLAYER_FORM = "form[aria-labelledby=player-prefs-title]";

beforeEach(() => {
  session.user = { id: "9", is_gm: true };
  apiGet.mockImplementation(async (path: string) => {
    if (path === "/users/me/preferences/") return SAVED;
    if (path === "/users/me/player-preferences/") return PLAYER;
    if (path === "/systems/") return [{ id: 3, name: "Cthulhu", icon: null }];
    if (path === "/vtts/") return [];
    throw new Error(`unexpected ${path}`);
  });
  apiSend.mockImplementation(async (_m: string, _p: string, _params: unknown, body: unknown) => body);
});
afterEach(() => vi.clearAllMocks());

async function mountAt(url = "/preferences/"): Promise<{ wrapper: ReturnType<typeof mount>; router: Router }> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/preferences/", component: PreferencesPage },
      { path: "/annonces/", component: { template: "<p />" } },
    ],
  });
  await router.push(url);
  const wrapper = mount(PreferencesPage, { global: { plugins: [router] } });
  await flushPromises();
  return { wrapper, router };
}

describe("PreferencesPage", () => {
  it("shows the saved preferences and saves only the fields set", async () => {
    const { wrapper } = await mountAt("/preferences/?onglet=annonces");
    expect((wrapper.find("#pref_type").element as HTMLSelectElement).value).toBe("campaign");
    expect((wrapper.find("#pref_party_size").element as HTMLInputElement).value).toBe("5");
    expect((wrapper.find(`${GM_FORM} input[value="epic"]`).element as HTMLInputElement).checked).toBe(true);

    await wrapper.find("#pref_type").setValue("");
    await wrapper.find("textarea#pref_description_label").setValue("## Pitch");
    await wrapper.find(GM_FORM).trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("put", "/users/me/preferences/", {}, {
      game_defaults: { system_id: 3, party_size: 5, ambience: ["epic"], description: "## Pitch" },
    });
    expect(wrapper.find(`${GM_FORM} [aria-live=polite]`).text()).toContain("Préférences mises à jour.");
  });

  it("says when saving failed", async () => {
    apiSend.mockRejectedValue(new ApiError(500, "INTERNAL_ERROR", "x"));
    const { wrapper } = await mountAt("/preferences/?onglet=annonces");
    await wrapper.find(GM_FORM).trigger("submit");
    await flushPromises();
    expect(wrapper.find(`${GM_FORM} [aria-live=polite]`).text()).toContain("Une erreur est survenue");
  });

  it("gives a member who is not a GM their player preferences only", async () => {
    session.user = { id: "5", is_gm: false };
    const { wrapper } = await mountAt();
    expect(wrapper.find(GM_FORM).exists()).toBe(false);
    expect(wrapper.find(PLAYER_FORM).exists()).toBe(true);
    const menu = wrapper.get("nav[aria-label='Sections des préférences']");
    expect(menu.findAll("a").map((link) => link.text())).toEqual(["Mes envies de jeu", "Mes recherches"]);
    expect(apiGet).not.toHaveBeenCalledWith("/users/me/preferences/");
  });

  it("picks a section in the side menu, through the URL", async () => {
    const { wrapper, router } = await mountAt();
    const links = () => wrapper.findAll("nav[aria-label='Sections des préférences'] a");
    expect(links()[0]!.attributes("aria-current")).toBe("page");
    expect(wrapper.find(GM_FORM).exists()).toBe(false); // drawn on its first visit

    await links()[2]!.trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({ onglet: "annonces" });
    expect(links()[2]!.attributes("aria-current")).toBe("page");
    expect(wrapper.find(GM_FORM).exists()).toBe(true);

    await links()[0]!.trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({});
    expect((wrapper.find(GM_FORM).element.parentElement as HTMLElement).style.display).toBe("none");
  });

  it("shows and saves the player preferences", async () => {
    const { wrapper } = await mountAt();
    const form = wrapper.find(PLAYER_FORM);
    expect(form.find("[aria-label='Mes systèmes']").text()).toContain("Cthulhu");
    expect((form.find("#avail-2-0-start").element as HTMLInputElement).value).toBe("20:00");
    expect(form.find("[role=group][aria-label=Lundi]").text()).toContain("Pas disponible");
    expect((form.find('input[value="chill"]').element as HTMLInputElement).checked).toBe(true);

    await form.find("button[aria-label='Retirer Cthulhu']").trigger("click");
    await form.find("button[aria-label='Ajouter un créneau le samedi']").trigger("click");
    await form.find("button[aria-label='Ajouter un créneau le samedi']").trigger("click");
    expect(form.find("button[aria-label='Ajouter un créneau le samedi']").exists()).toBe(false); // two at most
    await form.find("#avail-6-1-end").setValue("19:00");
    await form.find("#avail-6-0-end").setValue("01:00");
    expect(form.find("[role=group][aria-label=Samedi]").text()).toContain("lendemain");
    await form.trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("put", "/users/me/player-preferences/", {}, {
      system_ids: [],
      ambiences: ["chill"],
      vtt_ids: [],
      availability: [
        { weekday: 2, start: "20:00", end: "23:30" },
        { weekday: 6, start: "20:00", end: "01:00" },
        { weekday: 6, start: "14:00", end: "19:00" },
      ],
    });
    expect(form.find("[aria-live=polite]").text()).toContain("Envies de jeu mises à jour.");
  });

  it("refuses a window ending when it starts, ends an emptied one at midnight", async () => {
    const { wrapper } = await mountAt();
    const form = wrapper.find(PLAYER_FORM);
    await form.find("#avail-2-0-end").setValue("20:00");
    await form.trigger("submit");
    await flushPromises();
    expect(apiSend).not.toHaveBeenCalled();
    expect(form.find("[aria-live=polite]").text()).toContain("Créneau à corriger (Mardi)");

    await form.find("#avail-2-0-end").setValue("");
    await form.find("#avail-2-0-end").trigger("blur");
    expect((form.find("#avail-2-0-end").element as HTMLInputElement).value).toBe("00:00");
    expect(form.find("[role=group][aria-label=Mardi]").text()).not.toContain("lendemain");
    await form.trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith(
      "put",
      "/users/me/player-preferences/",
      {},
      expect.objectContaining({ availability: [{ weekday: 2, start: "20:00", end: "00:00" }] }),
    );
  });

  it("flags two windows of a day that overlap, and does not save them", async () => {
    const { wrapper } = await mountAt();
    const form = wrapper.find(PLAYER_FORM);
    await form.find("button[aria-label='Ajouter un créneau le mardi']").trigger("click");
    await form.find("#avail-2-1-end").setValue("21:00"); // 14:00-21:00 over 20:00-23:30
    const day = form.find("[role=group][aria-label=Mardi]");
    expect(day.text()).toContain("Ces deux créneaux se chevauchent.");
    expect(form.find("#avail-2-1-start").attributes("aria-invalid")).toBe("true");
    expect(form.find("#avail-2-1-start").attributes("aria-describedby")).toBe("avail-2-overlap");

    await form.trigger("submit");
    await flushPromises();
    expect(apiSend).not.toHaveBeenCalled();
    expect(form.find("[aria-live=polite]").text()).toContain("Des créneaux se chevauchent (Mardi)");

    await form.find("#avail-2-1-end").setValue("20:00"); // back to back: fine
    expect(form.find("[role=group][aria-label=Mardi]").text()).not.toContain("chevauchent");
  });

  it("adds a system from the list", async () => {
    apiGet.mockImplementation(async (path: string) => {
      if (path === "/users/me/player-preferences/") return { ...PLAYER, system_ids: [] };
      if (path === "/users/me/preferences/") return SAVED;
      if (path === "/systems/") return [{ id: 3, name: "Cthulhu", icon: null }];
      return [];
    });
    const { wrapper } = await mountAt();
    await wrapper.find("#player_pref_system").setValue("cthu");
    await wrapper.find("#player_pref_system").trigger("keydown", { key: "Enter" });
    expect(wrapper.find("[aria-label='Mes systèmes']").text()).toContain("Cthulhu");
    // The field empties, and the system added is no longer offered.
    expect((wrapper.find("#player_pref_system").element as HTMLInputElement).value).toBe("");
    await wrapper.find("#player_pref_system").setValue("cthu");
    expect(wrapper.findAll("#player_pref_system-list [role=option]")).toHaveLength(0);
  });
});

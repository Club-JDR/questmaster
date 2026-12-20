import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import PlayerPreferencesEditor from "./PlayerPreferencesEditor.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));

const PLAYER = { system_ids: [3], ambiences: ["chill"], vtt_ids: [], availability: [{ weekday: 2, start: "20:00", end: "23:30" }] };

beforeEach(() => {
  apiGet.mockImplementation(async (path: string) => {
    if (path === "/users/me/player-preferences/") return PLAYER;
    if (path === "/systems/") return [{ id: 3, name: "Cthulhu", icon: null }];
    if (path === "/vtts/") return [];
    throw new Error(`unexpected ${path}`);
  });
  apiSend.mockImplementation(async (_m: string, _p: string, _params: unknown, body: unknown) => body);
});
afterEach(() => vi.clearAllMocks());

async function mountEditor() {
  const wrapper = mount(PlayerPreferencesEditor);
  await flushPromises();
  return wrapper;
}

describe("PlayerPreferencesEditor", () => {
  it("shows and saves the player preferences", async () => {
    const wrapper = await mountEditor();
    const form = wrapper.find("form");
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
    expect(wrapper.emitted("saved")).toEqual([["Envies de jeu mises à jour."]]);
  });

  it("refuses a window ending when it starts, ends an emptied one at midnight", async () => {
    const wrapper = await mountEditor();
    const form = wrapper.find("form");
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
    const wrapper = await mountEditor();
    const form = wrapper.find("form");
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
      if (path === "/systems/") return [{ id: 3, name: "Cthulhu", icon: null }];
      return [];
    });
    const wrapper = await mountEditor();
    await wrapper.find("#player_pref_system").setValue("cthu");
    await wrapper.find("#player_pref_system").trigger("keydown", { key: "Enter" });
    expect(wrapper.find("[aria-label='Mes systèmes']").text()).toContain("Cthulhu");
    // The field empties, and the system added is no longer offered.
    expect((wrapper.find("#player_pref_system").element as HTMLInputElement).value).toBe("");
    await wrapper.find("#player_pref_system").setValue("cthu");
    expect(wrapper.findAll("#player_pref_system-list [role=option]")).toHaveLength(0);
  });
  it("gives up without saving", async () => {
    const wrapper = await mountEditor();
    await wrapper.findAll("button").find((button) => button.text() === "Annuler")!.trigger("click");
    expect(wrapper.emitted("cancel")).toHaveLength(1);
    expect(apiSend).not.toHaveBeenCalled();
  });
});

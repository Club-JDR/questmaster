import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import { asTitle, ERROR_KINDS, shownKind } from "../errorStates";
import ErrorState from "./ErrorState.vue";

function setOnline(online: boolean): void {
  vi.spyOn(navigator, "onLine", "get").mockReturnValue(online);
}

afterEach(() => {
  vi.restoreAllMocks();
  document.title = "";
});

describe("error words", () => {
  it("says offline what failed for want of a network, nothing else", () => {
    expect(shownKind("failed", false)).toBe("offline");
    expect(shownKind("stale", false)).toBe("offline");
    expect(shownKind("not-found", false)).toBe("not-found");
    expect(shownKind("failed", true)).toBe("failed");
  });

  it("makes a title of a sentence", () => {
    expect(asTitle("Annonce introuvable. ")).toBe("Annonce introuvable");
  });
});

describe("ErrorState", () => {
  it.each(ERROR_KINDS)("draws %s, the drawing hidden from screen readers", async (kind) => {
    const wrapper = mount(ErrorState, { props: { kind } });
    // The drawing is loaded apart.
    await vi.dynamicImportSettled();
    await flushPromises();
    const svg = wrapper.get("svg");
    expect(svg.attributes("aria-hidden")).toBe("true");
    expect(svg.findAll("path").length).toBeGreaterThan(2);
    expect(wrapper.get("[data-error]").attributes("data-error")).toBe(kind);
  });

  it("stands for the page: its h1, named in the tab, no alert", () => {
    const wrapper = mount(ErrorState, {
      props: { kind: "not-found", title: "Annonce introuvable", documentTitle: "Annonce introuvable" },
    });
    const heading = wrapper.get("h1");
    expect(heading.text()).toBe("Annonce introuvable");
    expect(wrapper.get("section").attributes("aria-labelledby")).toBe(heading.attributes("id"));
    expect(wrapper.find("[role=alert]").exists()).toBe(false);
    expect(document.title).toBe("QuestMaster - Annonce introuvable");
    wrapper.unmount();
    expect(document.title).toBe("QuestMaster");
  });

  it("leaves the tab to a page that named it meanwhile", () => {
    const wrapper = mount(ErrorState, { props: { kind: "failed", documentTitle: "Erreur" } });
    document.title = "QuestMaster - La Nuit des Dés";
    wrapper.unmount();
    expect(document.title).toBe("QuestMaster - La Nuit des Dés");
  });

  it("sits under the page's title as an alert, with small buttons", () => {
    const wrapper = mount(ErrorState, { props: { kind: "failed", level: "section" } });
    expect(wrapper.find("h1").exists()).toBe(false);
    expect(wrapper.get("[role=alert] h2").text()).toBe("Échec critique");
    expect(wrapper.get("button").classes()).toContain("btn-sm");
  });

  it("tries again in place, or reloads the page", async () => {
    const retry = vi.fn();
    const wrapper = mount(ErrorState, { props: { kind: "failed", retry } });
    await wrapper.get("button").trigger("click");
    expect(retry).toHaveBeenCalledOnce();

    const reload = vi.fn();
    vi.spyOn(window, "location", "get").mockReturnValue({ ...window.location, reload });
    const plain = mount(ErrorState, { props: { kind: "failed" } });
    expect(plain.get("button").text()).toBe("Recharger la page");
    await plain.get("button").trigger("click");
    expect(reload).toHaveBeenCalledOnce();
  });

  it("offers a new version as a full load of the page", () => {
    const wrapper = mount(ErrorState, { props: { kind: "stale", reloadHref: "/annonces/" } });
    expect(wrapper.get("a").attributes("href")).toBe("/annonces/");
    expect(wrapper.get("h1").text()).toBe("Une nouvelle édition des règles est sortie");
  });

  it("says when the device is offline, and tries again once it is back", async () => {
    setOnline(false);
    const retry = vi.fn();
    const wrapper = mount(ErrorState, { props: { kind: "failed", title: "Échec", retry }, attachTo: document.body });
    expect(wrapper.get("h1").text()).toBe("Le lien avec la table est rompu");
    expect(wrapper.get("[data-error]").attributes("data-error")).toBe("offline");

    window.dispatchEvent(new Event("online"));
    await wrapper.vm.$nextTick();
    expect(retry).toHaveBeenCalledOnce();
    expect(wrapper.get("h1").text()).toBe("Échec");
    wrapper.unmount();
  });

  it("leads home and back with the router, home without it", async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: "/:any(.*)*", component: { template: "<div />" } }],
    });
    await router.push("/annonces/");
    await router.push("/annonces/inconnue/");
    vi.spyOn(window.history, "state", "get").mockReturnValue({ back: "/annonces/" });
    const back = vi.spyOn(router, "back").mockImplementation(() => {});
    const wrapper = mount(ErrorState, { props: { kind: "forbidden" }, global: { plugins: [router] } });
    expect(wrapper.get("a").attributes("href")).toBe("/");
    await wrapper.get("button").trigger("click");
    expect(back).toHaveBeenCalledOnce();

    const alone = mount(ErrorState, { props: { kind: "not-found" } });
    expect(alone.get("a").attributes("href")).toBe("/");
    expect(alone.find("button").exists()).toBe(false);
  });

  it("gives its buttons' size to the actions that replace them", () => {
    const wrapper = mount(ErrorState, {
      props: { kind: "not-found", level: "section" },
      slots: { actions: `<template #actions="{ size }"><a :class="size" href="/x/">Ailleurs</a></template>` },
    });
    expect(wrapper.get("a").classes()).toContain("btn-sm");
    expect(wrapper.text()).not.toContain("Revenir à l'accueil");
  });
});

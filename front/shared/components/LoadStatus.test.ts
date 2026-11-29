import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";

import LoadStatus from "./LoadStatus.vue";
import type { SkeletonKind } from "./skeleton";

const KINDS: SkeletonKind[] = ["grid", "table", "boards", "form", "card", "stats", "game", "lines"];

describe("LoadStatus", () => {
  it.each(KINDS)("draws what is loading (%s), and says it to screen readers only", async (skeleton) => {
    const wrapper = mount(LoadStatus, { props: { state: "loading", loading: "Chargement…", skeleton } });
    // The shapes load apart from the first page (an async component).
    await vi.dynamicImportSettled();
    await flushPromises();
    const status = wrapper.get('[role="status"]');
    expect(status.text()).toBe("Chargement…");
    expect(status.classes()).toContain("sr-only");
    const shape = wrapper.get(".skeleton-page");
    expect(shape.attributes("aria-hidden")).toBe("true");
    expect(shape.findAll(".skeleton").length).toBeGreaterThan(3);
  });

  it("shows the message without a shape, and nothing else once loaded", async () => {
    const wrapper = mount(LoadStatus, { props: { state: "loading" } });
    expect(wrapper.get('[role="status"]').classes()).not.toContain("sr-only");
    expect(wrapper.find(".skeleton-page").exists()).toBe(false);

    await wrapper.setProps({ skeleton: "table", state: "ready" });
    expect(wrapper.find(".skeleton-page").exists()).toBe(false);
    await wrapper.setProps({ state: "failed" });
    expect(wrapper.find(".skeleton-page").exists()).toBe(false);
    expect(wrapper.find('[role="alert"]').exists()).toBe(true);
  });

  it("says what is missing, refused or failed under the page's title", async () => {
    const wrapper = mount(LoadStatus, { props: { state: "not-found", notFound: "Système introuvable." } });
    expect(wrapper.get("[role=alert] h2").text()).toBe("Système introuvable");
    expect(wrapper.get("[data-error]").attributes("data-error")).toBe("not-found");

    await wrapper.setProps({ state: "forbidden" });
    expect(wrapper.get("h2").text()).toBe("Cette porte est scellée");

    await wrapper.setProps({ state: "failed", failed: "Impossible de charger les systèmes." });
    expect(wrapper.get("h2").text()).toBe("Échec critique");
    expect(wrapper.text()).toContain("Impossible de charger les systèmes. Relancez les dés");
  });

  it("loads again in place", async () => {
    const retry = vi.fn();
    const wrapper = mount(LoadStatus, { props: { state: "failed", retry } });
    await wrapper.get("button").trigger("click");
    expect(retry).toHaveBeenCalledOnce();
  });

  it("stands for the page whose title comes from the data", () => {
    const wrapper = mount(LoadStatus, { props: { state: "not-found", notFound: "Annonce introuvable.", page: true } });
    expect(wrapper.get("h1").text()).toBe("Annonce introuvable");
    expect(document.title).toBe("QuestMaster - Annonce introuvable");
    wrapper.unmount();
  });
});

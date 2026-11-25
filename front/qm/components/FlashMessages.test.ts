import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import { flashNow, flashOnNextPage, type Flash } from "../flash";
import FlashMessages from "./FlashMessages.vue";

const Empty = { template: "<div />" };

async function mountWith(flashes: Flash[]) {
  flashes.forEach(flashOnNextPage);
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/annonces/", component: Empty },
      { path: "/stats/", component: Empty },
    ],
  });
  // Mounted before the first navigation, like the app.
  const wrapper = mount(FlashMessages, { global: { plugins: [router] } });
  await router.push("/annonces/");
  await flushPromises();
  return { wrapper, router };
}

describe("FlashMessages", () => {
  it("shows the messages queued before the page load", async () => {
    const { wrapper } = await mountWith([
      { category: "success", message: "Annonce supprimée." },
      { category: "danger", message: "Refusé." },
    ]);
    const alerts = wrapper.findAll('[role="alert"]');
    expect(alerts.map((alert) => alert.text())).toEqual(["Annonce supprimée.", "Refusé."]);
    expect(alerts[0]!.classes()).toContain("alert-success");
    expect(alerts[1]!.classes()).toContain("alert-error");
  });

  it("links where a message sends the visitor", async () => {
    const link = { label: "Rejoindre", href: "https://discord.gg/abc" };
    const { wrapper } = await mountWith([{ category: "danger", message: "Refusé.", link }]);
    expect(wrapper.get('[role="alert"] a').attributes("href")).toBe(link.href);
    expect(wrapper.get('[role="alert"]').text()).toContain("Refusé. Rejoindre");
  });

  it("can be dismissed, and is gone on the next page", async () => {
    const { wrapper, router } = await mountWith([
      { category: "info", message: "Un." },
      { category: "warning", message: "Deux." },
    ]);
    await wrapper.get('button[aria-label="Fermer"]').trigger("click");
    expect(wrapper.findAll('[role="alert"]')).toHaveLength(1);

    await router.push("/annonces/?page=2"); // same page: still there
    expect(wrapper.findAll('[role="alert"]')).toHaveLength(1);
    await router.push("/stats/");
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
  });

  it("shows an immediate message at once, again once dismissed, until the next page", async () => {
    const { wrapper, router } = await mountWith([]);
    flashNow({ category: "danger", message: "Erreur." });
    flashNow({ category: "danger", message: "Erreur." });
    await flushPromises();
    expect(wrapper.findAll('[role="alert"]')).toHaveLength(1);
    expect(wrapper.find(".flash-pinned").exists()).toBe(true);

    await wrapper.get('button[aria-label="Fermer"]').trigger("click");
    flashNow({ category: "danger", message: "Erreur." });
    await flushPromises();
    expect(wrapper.findAll('[role="alert"]')).toHaveLength(1);

    await router.push("/stats/");
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
  });

  it("shows a message after the next navigation only", async () => {
    const { wrapper, router } = await mountWith([]);
    flashOnNextPage({ category: "success", message: "Annonce supprimée avec succès." });
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);

    await router.push("/stats/");

    expect(wrapper.get('[role="alert"]').text()).toBe("Annonce supprimée avec succès.");
  });
});

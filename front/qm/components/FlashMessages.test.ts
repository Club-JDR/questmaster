import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import { flashOnNextPage } from "../flash";
import FlashMessages from "./FlashMessages.vue";

const Empty = { template: "<div />" };

async function mountWith(flashes: { category: string; message: string }[]) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/annonces/", component: Empty },
      { path: "/stats/", component: Empty },
    ],
  });
  // Mounted before the first navigation, like the app.
  const wrapper = mount(FlashMessages, { props: { flashes }, global: { plugins: [router] } });
  await router.push("/annonces/");
  await flushPromises();
  return { wrapper, router };
}

describe("FlashMessages", () => {
  it("shows the flashed messages on the page they landed on", async () => {
    const { wrapper } = await mountWith([
      { category: "success", message: "Annonce supprimée." },
      { category: "danger", message: "Refusé." },
    ]);
    const alerts = wrapper.findAll('[role="alert"]');
    expect(alerts.map((alert) => alert.text())).toEqual(["Annonce supprimée.", "Refusé."]);
    expect(alerts[0]!.classes()).toContain("alert-success");
    expect(alerts[1]!.classes()).toContain("alert-error");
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

  it("shows the front's own messages after the next navigation", async () => {
    const { wrapper, router } = await mountWith([]);
    flashOnNextPage({ category: "success", message: "Annonce supprimée avec succès." });
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);

    await router.push("/stats/");

    expect(wrapper.get('[role="alert"]').text()).toBe("Annonce supprimée avec succès.");
  });
});

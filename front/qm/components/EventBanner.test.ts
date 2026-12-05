import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import { clearCache } from "@shared/resourceCache";

import EventBanner from "./EventBanner.vue";

const apiGet = vi.fn();

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session: { user: null } }),
}));

const event = (active: boolean) => ({ id: "3", name: "Halloween", emoji: "🎃", color: 0xff8800, active });

async function mountBanner() {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: "/:path(.*)*", component: { template: "<p />" } }] });
  await router.push("/");
  const wrapper = mount(EventBanner, { global: { plugins: [router] } });
  await flushPromises();
  return { wrapper, router };
}

afterEach(() => vi.resetAllMocks());

describe("EventBanner", () => {
  it("shows a band per running event", async () => {
    apiGet.mockResolvedValue([event(true)]);
    const { wrapper } = await mountBanner();
    expect(wrapper.get("section").attributes("aria-label")).toBe("Événement en cours : Halloween");
  });

  it("drops the band of an event switched off, at the next page", async () => {
    apiGet.mockResolvedValue([event(true)]);
    const { wrapper, router } = await mountBanner();

    // A write forgets the cache (api/client), then the admin form goes back to its list.
    apiGet.mockResolvedValue([event(false)]);
    clearCache();
    await router.push("/admin/special-events/");
    await flushPromises();

    expect(wrapper.find("section").exists()).toBe(false);
  });

  it("does not ask again for a page change right after a load", async () => {
    apiGet.mockResolvedValue([event(true)]);
    const { router } = await mountBanner();
    const calls = apiGet.mock.calls.length;

    await router.push("/annonces/");
    await flushPromises();

    expect(apiGet.mock.calls).toHaveLength(calls);
  });
});

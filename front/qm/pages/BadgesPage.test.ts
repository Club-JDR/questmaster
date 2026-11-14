import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import { ApiError } from "@shared/api/client";

import BadgesPage from "./BadgesPage.vue";

const apiGet = vi.fn();
const session = { status: "authenticated", user: { id: "111111111111111111", name: "Alice" } };

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

const NAMES: Record<string, string> = { "111111111111111111": "Alice", "222222222222222222": "Bob" };

beforeEach(() => {
  apiGet.mockReset();
  apiGet.mockImplementation(async (path: string, params: { userId: string }) => {
    const name = NAMES[params.userId];
    if (!name) throw new ApiError(404, "NOT_FOUND", "User not found");
    if (path === "/users/{userId}/") return { id: params.userId, name };
    return [
      { name: "Badge Campagne", icon: "/c.webp", quantity: 2 },
      { name: "Badge Aventurier", icon: "/a.webp", quantity: 1 },
    ];
  });
});

async function mountAt(url: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/badges/", component: BadgesPage }],
  });
  await router.push(url);
  const wrapper = mount(BadgesPage, { global: { plugins: [router] } });
  await flushPromises();
  return { wrapper, router };
}

describe("BadgesPage", () => {
  it("shows the viewer's own badges, sorted by name", async () => {
    const { wrapper } = await mountAt("/badges/");
    expect(wrapper.get("h1").text()).toBe("Badges de Alice");
    expect(wrapper.findAll("li h2").map((h) => h.text())).toEqual([
      "Badge Aventurier",
      "Badge Campagne",
    ]);
    expect(wrapper.text()).toContain("×2");
  });

  it("shows someone else's badges from ?user_id=", async () => {
    const { wrapper } = await mountAt("/badges/?user_id=222222222222222222");
    expect(wrapper.get("h1").text()).toBe("Badges de Bob");
  });

  it("looks up a raw Discord id typed in the search", async () => {
    const { wrapper, router } = await mountAt("/badges/");
    await wrapper.get("#badgeUserSearch").setValue("222222222222222222");
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(router.currentRoute.value.query.user_id).toBe("222222222222222222");
    expect(wrapper.get("h1").text()).toBe("Badges de Bob");
  });

  it("asks for a pick when the search is neither a pick nor an id", async () => {
    const { wrapper, router } = await mountAt("/badges/");
    await wrapper.get("#badgeUserSearch").setValue("bo");
    await wrapper.get("form").trigger("submit");
    expect(wrapper.get('[role="alert"]').text()).toContain("Choisissez une personne");
    expect(router.currentRoute.value.query.user_id).toBeUndefined();
  });

  it("explains how to find an id when the user is unknown", async () => {
    const { wrapper } = await mountAt("/badges/?user_id=999999999999999999");
    const alert = wrapper.get('[role="alert"]');
    expect(alert.text()).toContain("Utilisateur introuvable.");
    expect(alert.get("a").attributes("href")).toContain("support.discord.com");
  });
});

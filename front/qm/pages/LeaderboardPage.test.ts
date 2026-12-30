import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import { ApiError } from "@shared/api/client";

import LeaderboardPage from "./LeaderboardPage.vue";

const apiGet = vi.fn();

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
}));

const entry = (name: string, count: number) => ({
  user: { id: name, name, avatar: "/static/img/avatar.webp" },
  count,
});
const EVENT = { id: 7, name: "Halloween", emoji: "🎃", color: 0xff8000, active: false };

function respond({ eventStatus = 200 } = {}) {
  apiGet.mockImplementation(async (path: string) => {
    switch (path) {
      case "/leaderboards/":
        return {
          oneshot_players: [entry("Alice", 7)],
          campaign_players: [],
          oneshot_gms: [entry("Bob", 5)],
          campaign_gms: [],
        };
      case "/special-events/":
        return [EVENT];
      case "/special-events/{id}/leaderboard/":
        if (eventStatus !== 200) throw new ApiError(eventStatus, "NOT_FOUND", "nope");
        return { event: EVENT, players: [entry("Alice", 2)], gms: [entry("Bob", 1)] };
    }
    throw new Error(`unexpected ${path}`);
  });
}

async function mountAt(url: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/badges/classement/", component: LeaderboardPage }],
  });
  await router.push(url);
  const wrapper = mount(LeaderboardPage, { global: { plugins: [router] } });
  await flushPromises();
  return { wrapper, router };
}

beforeEach(() => {
  apiGet.mockReset();
  respond();
});

describe("LeaderboardPage", () => {
  it("shows the four global tables, padded to ten ranks", async () => {
    const { wrapper } = await mountAt("/badges/classement/");
    const tables = wrapper.findAll("table");
    expect(tables).toHaveLength(4);
    expect(tables[0]!.text()).toContain("Alice");
    expect(tables[0]!.findAll("tbody tr")).toHaveLength(10);
    expect(wrapper.get('[aria-current="page"]').text()).toBe("Global");
  });

  it("puts the scope in the URL and follows the back button", async () => {
    const { wrapper, router } = await mountAt("/badges/classement/");
    await wrapper.findAll('nav[aria-label="Portée du classement"] a')[1]!.trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({ scope: "events" });
    expect(wrapper.find("select").exists()).toBe(true);

    router.back();
    await flushPromises();
    expect(wrapper.get('[aria-current="page"]').text()).toBe("Global");
  });

  it("opens on the event of ?event= and labels finished events", async () => {
    const { wrapper } = await mountAt("/badges/classement/?event=7");
    expect(wrapper.get('[aria-current="page"]').text()).toBe("Événements");
    expect(wrapper.get("h2.text-lg").text()).toContain("Halloween");
    expect(wrapper.get("option[value='7']").text()).toBe("🎃 Halloween (terminé)");
    expect(apiGet).toHaveBeenCalledWith("/special-events/{id}/leaderboard/", { id: 7 });
  });

  it("puts the picked event in the URL", async () => {
    const { wrapper, router } = await mountAt("/badges/classement/");
    await wrapper.findAll('nav[aria-label="Portée du classement"] a')[1]!.trigger("click");
    await flushPromises();
    await wrapper.get("select").setValue("7");
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(router.currentRoute.value.query.event).toBe("7");
    expect(wrapper.text()).toContain("Top 10 MJs");
  });

  it("reports an unknown event", async () => {
    respond({ eventStatus: 404 });
    const { wrapper } = await mountAt("/badges/classement/?event=99");
    expect(wrapper.get('[role="alert"] h2').text()).toBe("Événement introuvable");
  });

  it("reports a failed load", async () => {
    apiGet.mockRejectedValue(new Error("network"));
    const { wrapper } = await mountAt("/badges/classement/");
    expect(wrapper.get('[role="alert"]').text()).toContain("Impossible de charger");
  });
});

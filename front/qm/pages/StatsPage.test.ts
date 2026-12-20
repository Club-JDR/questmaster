import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import StatsPage from "./StatsPage.vue";

const apiGet = vi.fn();

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
}));

const ranked = (name: string) => [{ name, n: 4 }];

function stats(period: string) {
  const month = period === "month";
  return {
    period: {
      key: period,
      description: month ? "en novembre 2026" : "depuis le début",
      bucket: month ? "day" : "year",
      start: month ? "2026-10-31T23:00:00+00:00" : null,
      end: null,
    },
    counts: { oneshot: 5, campaign: 3, total: 8 },
    oneshot_games: month
      ? { "D&D 5e": { a: { name: "La Crypte", gm: "Notsag", count: 1 } } }
      : null,
    campaign_games: month
      ? {
          "L'Appel de Cthulhu": {
            b: { name: "Les Masques", gm: "Jadow", count: 1 },
            c: { name: "Horreur à Arkham", gm: "Notsag", count: 3 },
          },
        }
      : null,
    gm_leaderboard: [
      { name: "Notsag", count: 4 },
      { name: "Jadow", count: 2 },
    ],
    overview: {
      catalogue: { games: 12, sessions: 30, users: 50, systems: 8, vtts: 3, trophies: 90 },
      play: { hours: 42, sessions: 28 },
      type: { sessions: 60, parties: 75 },
      role: { sessions: 20, parties: 25 },
      top_systems: { all: ranked("D&D 5e"), oneshot: ranked("Tales"), campaign: ranked("CoC") },
      top_vtts: { all: ranked("Foundry"), oneshot: [], campaign: [] },
      rythme: {
        labels: ["2025", "2026"],
        sessions: [10, 20],
        parties: [4, 8],
        by_type: {
          sessions: { oneshot: [6, 12], campaign: [4, 8] },
          parties: { oneshot: [3, 6], campaign: [1, 2] },
        },
      },
      restriction: {
        rows: [
          { value: "all", label: "Tout public", n: 9, pct: 75 },
          { value: "16+", label: "16 ans et +", n: 3, pct: 25 },
          { value: "18+", label: "18 ans et +", n: 0, pct: 0 },
        ],
        total: 12,
      },
      ages: [{ bracket: "18+", label: "18 ans et plus", n: 7 }],
      genders: [],
      experiences: [{ key: "3", label: "Habitué·e", n: 6 }],
    },
  };
}

async function mountAt(url: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/stats/", component: StatsPage }],
  });
  await router.push(url);
  const wrapper = mount(StatsPage, { global: { plugins: [router] } });
  await flushPromises();
  return { wrapper, router };
}

beforeEach(() => {
  apiGet.mockReset();
  apiGet.mockImplementation(async (_path: string, _params: unknown, query: { period: string }) =>
    stats(query.period),
  );
});

describe("StatsPage", () => {
  it("counts what the members say of themselves, a block absent without any answer", async () => {
    const { wrapper } = await mountAt("/stats/");
    expect(wrapper.get("[aria-labelledby=ages-title]").text()).toContain("18 ans et plus (sans précision)");
    expect(wrapper.get("[aria-labelledby=experiences-title]").text()).toContain("Habitué·e");
    expect(wrapper.find("[aria-labelledby=genders-title]").exists()).toBe(false);

    apiGet.mockImplementation(async () => ({ ...stats("year"), overview: { ...stats("year").overview, ages: [] } }));
    const { wrapper: empty } = await mountAt("/stats/?period=year");
    expect(empty.find("[aria-labelledby=ages-title]").exists()).toBe(false);
  });

  it("shows all-time stats by default, without per-game lists", async () => {
    const { wrapper } = await mountAt("/stats/");
    expect(apiGet).toHaveBeenCalledWith("/stats/", {}, { period: "all" });
    expect(wrapper.get('[aria-current="page"]').text()).toBe("Depuis le début");
    expect(wrapper.text()).toContain("~42 h");
    expect(wrapper.text()).toContain("Sessions depuis le début");
    expect(wrapper.text()).not.toContain("Liste des campagnes");
    expect(wrapper.text()).not.toContain("toutes périodes confondues");
    const firstRow = wrapper.findAll("tbody tr")[0]!;
    expect(firstRow.text()).toContain("🥇");
    expect(firstRow.text()).toContain("Notsag");
  });

  it("falls back to all time on an unknown period", async () => {
    await mountAt("/stats/?period=week");
    expect(apiGet).toHaveBeenCalledWith("/stats/", {}, { period: "all" });
  });

  it("lists a month's games per system, most sessions first", async () => {
    const { wrapper } = await mountAt("/stats/?period=month");
    expect(wrapper.get('[aria-current="page"]').text()).toBe("Mois");
    expect(wrapper.text()).toContain("toutes périodes confondues");
    const campaigns = wrapper.findAll("section").find((s) => s.text().includes("Liste des campagnes"))!;
    const rows = campaigns.findAll("tbody tr").map((row) => row.text());
    expect(rows[0]).toContain("Horreur à Arkham");
    expect(campaigns.text()).toContain("(2 campagnes)");
  });

  it("switches the ratios between games and sessions", async () => {
    const { wrapper } = await mountAt("/stats/");
    const donut = () => wrapper.get('[role="img"][aria-label^="OS"]').attributes("aria-label");
    expect(donut()).toBe("OS 75%, Campagne 25%");

    await wrapper.findAll("button").find((b) => b.text() === "Par session")!.trigger("click");
    expect(donut()).toBe("OS 60%, Campagne 40%");
    const pressed = wrapper.get('[aria-pressed="true"]');
    expect(pressed.text()).toBe("Par session");
  });

  it("filters the top 10 by game type", async () => {
    const { wrapper } = await mountAt("/stats/");
    expect(wrapper.text()).toContain("D&D 5e");
    await wrapper.get("select").setValue("campaign");
    expect(wrapper.text()).toContain("CoC");
  });

  it("describes the age-rating pie for screen readers", async () => {
    const { wrapper } = await mountAt("/stats/");
    expect(wrapper.get('[aria-label^="Répartition"]').attributes("aria-label")).toBe(
      "Répartition par avertissement : Tout public 75%, 16 ans et + 25%, 18 ans et + 0%",
    );
  });
});

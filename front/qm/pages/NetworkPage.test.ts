import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import NetworkPage from "./NetworkPage.vue";

const apiGet = vi.fn();

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
}));

// jsdom has no WebGL: a stand-in for sigma, which keeps what the page asked.
type Options = import("../components/network/clubSigma").ClubGraphOptions;
const graph = {
  options: null as Options | null,
  setFocus: vi.fn(),
  centreOn: vi.fn(),
  zoomIn: vi.fn(),
  zoomOut: vi.fn(),
  reset: vi.fn(),
  setPalette: vi.fn(),
  kill: vi.fn(),
};
const mountClubGraph = vi.fn((_box: HTMLElement, options: Options) => {
  graph.options = options;
  return graph;
});
vi.mock("../components/network/clubSigma", () => ({
  mountClubGraph: (box: HTMLElement, options: Options) => mountClubGraph(box, options),
  readPalette: () => ({ gm: "", mate: "", node: "", focus: "", text: "", halo: "" }),
}));

const member = (id: string, name: string, games: number) => ({ id, name, games });

// Ann ran 2 games for Bob, Bob and Chloé played once together.
const NETWORK = {
  members: [member("1", "Ann", 3), member("2", "Bob", 3), member("3", "Chloé", 1)],
  links: [
    [0, 1, 2, 0, 0, 0],
    [1, 2, 0, 0, 1, 0],
  ],
};

async function mountAt(url: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/stats/reseau/", component: NetworkPage },
      { path: "/stats/", component: { template: "<p />" } },
      { path: "/membres/:id/", component: { template: "<p />" } },
    ],
  });
  await router.push(url);
  const wrapper = mount(NetworkPage, { global: { plugins: [router] } });
  await flushPromises();
  return { wrapper, router };
}

/** The layout and sigma load on demand: wait until the graph is drawn. */
async function drawn() {
  await vi.waitFor(() => expect(mountClubGraph).toHaveBeenCalled());
  await flushPromises();
}

beforeEach(() => {
  apiGet.mockReset();
  apiGet.mockResolvedValue(NETWORK);
  mountClubGraph.mockClear();
  graph.options = null;
  for (const spy of [graph.setFocus, graph.centreOn, graph.zoomIn, graph.kill]) spy.mockClear();
});

function screen(compact: boolean) {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: compact && query.includes("max-width"),
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
}

describe("NetworkPage", () => {
  it("loads the graph and draws every link", async () => {
    const { wrapper } = await mountAt("/stats/reseau/");

    expect(apiGet).toHaveBeenCalledWith("/stats/network/");
    expect(wrapper.text()).toContain("3 membres · 2 liens");
    expect(wrapper.get('[role="img"]').attributes("aria-label")).toContain("3 membres (2 liens)");
    await drawn();
    expect(mountClubGraph).toHaveBeenCalledOnce();
    expect(graph.options!.view.links).toHaveLength(2);
    expect(graph.options!.positions).toHaveLength(6);
  });

  it("selects and centres a member clicked on the graph, and drives the zoom", async () => {
    const { wrapper, router } = await mountAt("/stats/reseau/");
    await drawn();

    graph.options!.onClick(2);
    await flushPromises();
    expect(router.currentRoute.value.query.membre).toBe("3");
    expect(graph.centreOn).toHaveBeenCalledWith(2, 3);
    expect(graph.setFocus).toHaveBeenLastCalledWith(2);

    graph.options!.onZoom(2);
    await flushPromises();
    expect(wrapper.text()).toContain("200 %");
    await wrapper.get('[aria-label="Zoom avant"]').trigger("click");
    expect(graph.zoomIn).toHaveBeenCalled();

    graph.options!.onClick(null);
    await flushPromises();
    expect(router.currentRoute.value.query.membre).toBeUndefined();
  });

  it("waits to be asked on a small screen, the table already there", async () => {
    screen(true);
    try {
      const { wrapper } = await mountAt("/stats/reseau/?membre=1");

      expect(mountClubGraph).not.toHaveBeenCalled();
      expect(wrapper.findAll("tbody tr")).toHaveLength(3);
      expect(wrapper.get("aside h2").text()).toBe("Ann");

      await flushPromises();
      expect(mountClubGraph).not.toHaveBeenCalled();
      await wrapper.findAll("button").find((button) => button.text().includes("Afficher le graphe"))!.trigger("click");
      await drawn();
      expect(mountClubGraph).toHaveBeenCalledOnce();
      expect(graph.setFocus).toHaveBeenLastCalledWith(0);
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("says when the browser cannot draw it", async () => {
    mountClubGraph.mockImplementationOnce(() => {
      throw new Error("no WebGL");
    });
    vi.spyOn(console, "error").mockImplementation(() => {});

    const { wrapper } = await mountAt("/stats/reseau/");
    await drawn();

    expect(wrapper.text()).toContain("Ce navigateur ne peut pas dessiner le graphe");
    expect(wrapper.findAll("tbody tr")).toHaveLength(3);
  });

  it("lists every member, the most connected first, linked to their profile", async () => {
    const { wrapper } = await mountAt("/stats/reseau/");

    const rows = wrapper.findAll("tbody tr");
    expect(rows.map((row) => row.get("th").text())).toEqual(["Bob", "Ann", "Chloé"]);
    expect(rows[0]!.text()).toContain("Ann (2), Chloé (1)");
    expect(rows[1]!.get("a").attributes("href")).toBe("/membres/1/");
    expect(wrapper.findAll("th[aria-sort]").map((th) => [th.text(), th.attributes("aria-sort")])).toEqual([
      ["Personnes croisées", "descending"],
    ]);
  });

  it("sorts the table by the clicked column, then the other way", async () => {
    const { wrapper } = await mountAt("/stats/reseau/");
    const header = () => wrapper.findAll("thead th").find((th) => th.text() === "Membre")!;
    const names = () => wrapper.findAll("tbody tr").map((row) => row.get("th").text());

    await header().get("button").trigger("click");
    expect(names()).toEqual(["Ann", "Bob", "Chloé"]);
    expect(header().attributes("aria-sort")).toBe("ascending");

    await header().get("button").trigger("click");
    expect(names()).toEqual(["Chloé", "Bob", "Ann"]);
    expect(header().attributes("aria-sort")).toBe("descending");
  });

  it("filters the table by name", async () => {
    const { wrapper } = await mountAt("/stats/reseau/");

    await wrapper.get("#network-table-filter").setValue("chlo");

    expect(wrapper.findAll("tbody tr").map((row) => row.get("th").text())).toEqual(["Chloé"]);
  });

  it("selects a searched member and lists their ties, each a step further", async () => {
    const { wrapper, router } = await mountAt("/stats/reseau/");

    await wrapper.get("#network-search").setValue("bo");
    await wrapper.get('[aria-label="Membres trouvés"] button').trigger("click");
    await flushPromises();

    expect(router.currentRoute.value.query.membre).toBe("2");
    const panel = wrapper.get("aside");
    expect(panel.get("h2").text()).toBe("Bob");
    expect(panel.text()).toContain("MJ de Bob (2 annonces)");
    expect(panel.get('a[href="/membres/2/"]').text()).toContain("Voir son profil");

    await panel.findAll("li button").find((button) => button.text() === "Ann")!.trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.query.membre).toBe("1");
  });

  it("opens on the member of the address", async () => {
    const { wrapper } = await mountAt("/stats/reseau/?membre=1");

    expect(wrapper.get("aside h2").text()).toBe("Ann");
  });

  it("says when it cannot load", async () => {
    apiGet.mockRejectedValue(new Error("down"));
    vi.spyOn(console, "error").mockImplementation(() => {});

    const { wrapper } = await mountAt("/stats/reseau/");

    expect(wrapper.get('[role="alert"]').text()).toContain("Impossible de charger le réseau du club.");
  });
});

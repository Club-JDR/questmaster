import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import { ApiError } from "@shared/api/client";

import { clearCache } from "@shared/resourceCache";

import { groupArticles, type HelpSummary } from "../help";
import HelpArticlePage from "./HelpArticlePage.vue";
import HelpPage from "./HelpPage.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();
vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));

function summary(slug: string, changes: Partial<HelpSummary> = {}): HelpSummary {
  return {
    slug,
    source: "faq",
    title: `Question ${slug}`,
    summary_html: `<p>Réponse ${slug}</p>`,
    category: "Jouer",
    audience: "all",
    link_path: null,
    ...changes,
  };
}

const ARTICLES = [
  summary("a"),
  summary("b", { category: "Le Club" }),
  summary("c", { source: "guide", category: "Mener", audience: "gm" }),
];
let articles: HelpSummary[] = ARTICLES;

async function mountAt(url: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/aide/", component: HelpPage },
      { path: "/aide/:slug/", component: HelpArticlePage },
      { path: "/annonces/", component: HelpPage },
    ],
  });
  await router.push(url);
  const component = url === "/aide/" || url.startsWith("/aide/?") ? HelpPage : HelpArticlePage;
  const wrapper = mount(component, { global: { plugins: [router] } });
  await flushPromises();
  return { wrapper, router };
}

beforeEach(() => {
  clearCache();
  articles = ARTICLES;
  apiSend.mockReset().mockResolvedValue(undefined);
  apiGet.mockReset().mockImplementation(async (path: string, params?: { slug?: string }) => {
    if (path === "/help/") return { articles, featured: ["c"], gm_role_mode: "given" };
    if (path === "/help/search/") return [{ ...summary("b"), rank: 0.5 }];
    if (path === "/help/{slug}/") {
      if (params?.slug === "gone") throw new ApiError(404, "NOT_FOUND", "nope");
      return {
        ...summary("a", { link_path: "/annonces/" }),
        body_html: "<p>Le détail</p>",
        updated_at: "2026-12-20T21:00:00+00:00",
        related: [summary("b")],
      };
    }
    throw new Error(`unexpected ${path}`);
  });
});

afterEach(() => {
  vi.useRealTimers();
});

describe("groupArticles", () => {
  it("puts the FAQ first, then the guide, each by category in order", () => {
    const groups = groupArticles(ARTICLES);
    expect(groups.map((group) => group.label)).toEqual(["Vie du club", "Utiliser QuestMaster"]);
    expect(groups[0]!.categories.map((c) => c.name)).toEqual(["Jouer", "Le Club"]);
  });
});

describe("HelpPage", () => {
  it("puts forward the featured articles, then lists every article", async () => {
    const { wrapper } = await mountAt("/aide/");
    expect(wrapper.get("#help-featured-heading").text()).toBe("Questions fréquentes");
    const featured = wrapper.get('[aria-labelledby="help-featured-heading"]').text();
    expect(featured).toContain("Question c");
    expect(featured).toContain("MJ");
    expect(wrapper.get('[aria-labelledby="help-faq-heading"]').findAll("h3").map((h) => h.text())).toEqual([
      "Jouer",
      "Le Club",
    ]);
    expect(wrapper.find('a[href="/aide/commandes-discord/"]').exists()).toBe(true);
  });

  it("lists one guide at a time: the FAQ first, the GMs' a link away", async () => {
    const { wrapper } = await mountAt("/aide/");
    const guides = wrapper.get('nav[aria-label="Guides"]').findAll("a");
    expect(guides.map((a) => a.text())).toEqual(["FAQ", "Guide des MJ"]);
    expect(guides[0]!.attributes("aria-current")).toBe("page");
    expect(wrapper.find('[aria-labelledby="help-guide-heading"]').exists()).toBe(false);

    const gm = await mountAt("/aide/?guide=mj");
    expect(gm.wrapper.find('[aria-labelledby="help-faq-heading"]').exists()).toBe(false);
    expect(gm.wrapper.get('[aria-labelledby="help-guide-heading"]').text()).toContain("Question c");
  });

  it("offers the admins' guide when the API sends it", async () => {
    articles = [...ARTICLES, summary("d", { audience: "admin", category: "Modération" })];
    const { wrapper } = await mountAt("/aide/?guide=admin");
    const guides = wrapper.get('nav[aria-label="Guides"]').findAll("a");
    expect(guides.map((a) => a.text())).toEqual(["FAQ", "Guide des MJ", "Guide des admins"]);
    expect(wrapper.get('[aria-labelledby="help-faq-heading"]').text()).toContain("Modération");
  });

  it("searches once typing stops, keeping the question in the address", async () => {
    vi.useFakeTimers();
    const { wrapper, router } = await mountAt("/aide/");
    await wrapper.get("#help-question").setValue("un joueur absent");
    expect(apiGet).not.toHaveBeenCalledWith("/help/search/", {}, expect.anything());
    await vi.advanceTimersByTimeAsync(400);
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({ q: "un joueur absent" });
    expect(apiGet).toHaveBeenCalledWith("/help/search/", {}, { q: "un joueur absent", record: "1" });
    expect(wrapper.get('[aria-labelledby="help-results-heading"]').text()).toContain("Question b");
    expect(wrapper.get('[role="status"]').text()).toBe("1 réponse.");
  });

  it("says when nothing answers", async () => {
    apiGet.mockImplementation(async (path: string) => (path === "/help/" ? { articles: [], featured: [] } : []));
    const { wrapper } = await mountAt("/aide/?q=dragons");
    expect(wrapper.text()).toContain("Aucune réponse à « dragons ».");
  });
});

describe("HelpArticlePage", () => {
  it("shows the answer, its page, the related articles and counts the feedback", async () => {
    const { wrapper } = await mountAt("/aide/a/");
    expect(wrapper.get("h1").text()).toBe("Question a");
    expect(wrapper.text()).toContain("Le détail");
    expect(wrapper.get('a[href="/annonces/"]').text()).toContain("Y aller");
    expect(wrapper.get('a[href="/aide/b/"]').text()).toBe("Question b");
    expect(document.title).toContain("Question a");

    const no = wrapper.findAll("button").find((button) => button.text().includes("Non"))!;
    await no.trigger("click");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledExactlyOnceWith("post", "/help/{slug}/feedback/", { slug: "a" }, { helpful: false });
    expect(wrapper.text()).toContain("les admins en tiennent compte");
    expect(wrapper.findAll("button").some((button) => button.text().includes("Oui"))).toBe(false);
  });

  it("offers the guided tour of a page that has one", async () => {
    apiGet.mockResolvedValueOnce({
      ...summary("c", { link_path: "/calendrier/" }),
      body_html: "",
      updated_at: "2026-12-20T21:00:00+00:00",
      related: [],
    });
    const { wrapper } = await mountAt("/aide/c/");
    expect(wrapper.get('a[href="/calendrier/"]').text()).toContain("Y aller");
    expect(wrapper.find('a[href*="visite=1"]').exists()).toBe(false);

    apiGet.mockResolvedValueOnce({
      ...summary("t", { link_path: "/admin/", audience: "admin" }),
      body_html: "",
      updated_at: "2026-12-20T21:00:00+00:00",
      related: [],
    });
    const tour = await mountAt("/aide/t/");
    expect(tour.wrapper.get('a[href="/admin/"]').text()).toContain("Y aller");
    expect(tour.wrapper.get('a[href="/admin/?visite=1"]').text()).toContain("Visite guidée");
  });

  it("keeps the question box on an article, which leads to the answers", async () => {
    const { wrapper, router } = await mountAt("/aide/a/");
    await wrapper.get("#help-question").setValue("absent");
    await wrapper.get('form[role="search"]').trigger("submit");
    await flushPromises();
    expect(router.currentRoute.value.fullPath).toBe("/aide/?q=absent");
  });

  it("says when an answer is gone", async () => {
    const { wrapper } = await mountAt("/aide/gone/");
    expect(wrapper.text()).toContain("Cette réponse n'existe pas, ou plus");
    expect(wrapper.find('a[href="/aide/"]').exists()).toBe(true);
  });
});

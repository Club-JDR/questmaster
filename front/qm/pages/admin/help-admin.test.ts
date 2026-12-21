import { flushPromises } from "@vue/test-utils";
import { beforeEach, expect, it, vi } from "vitest";
import type { RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import { moved, type HelpArticleAdmin } from "../../admin/help";
import HelpArticleFormPage from "./HelpArticleFormPage.vue";
import HelpArticlesAdminPage from "./HelpArticlesAdminPage.vue";
import HelpSearchAdminPage from "./HelpSearchAdminPage.vue";
import { mountAdmin } from "./testing";

const apiGet = vi.fn();
const apiSend = vi.fn();
vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({
    session: { status: "authenticated", user: { id: "1", is_admin: false, permissions: ["help.manage"] } },
    ready: Promise.resolve(),
  }),
}));

const meta = { admin: { permission: "help.manage" } };
const ROUTES: RouteRecordRaw[] = [
  { path: "/admin/aide/", component: HelpArticlesAdminPage, meta },
  { path: "/admin/aide/new", component: HelpArticleFormPage, meta },
  { path: "/admin/aide/:id/edit", component: HelpArticleFormPage, meta },
  { path: "/admin/aide/recherche/", component: HelpSearchAdminPage, meta },
];

function article(id: number, changes: Partial<HelpArticleAdmin> = {}): HelpArticleAdmin {
  return {
    id,
    slug: `q${id}`,
    source: "faq",
    title: `Question ${id}`,
    summary: "Court.",
    body_md: "",
    category: "Jouer",
    audience: "all",
    link_path: null,
    related: [],
    wordings: [],
    extra_wordings: [],
    featured: false,
    position: id,
    published: true,
    discord: true,
    helpful: 0,
    unhelpful: 0,
    updated_at: "2026-12-20T21:00:00+00:00",
    ...changes,
  };
}

const ARTICLES = [
  article(1),
  article(2, { published: false, unhelpful: 3, helpful: 1 }),
  article(3, { source: "guide", title: "Guide", wordings: ["chercher"] }),
];

beforeEach(() => {
  apiSend.mockReset().mockResolvedValue({ synonyms: "MJ, meneur" });
  apiGet.mockReset().mockImplementation(async (path: string, params?: { id?: number }) => {
    if (path === "/help-articles/") return ARTICLES;
    if (path === "/help-articles/{id}/") return ARTICLES.find((a) => a.id === params?.id);
    if (path === "/help-settings/") return { synonyms: "MJ, meneur" };
    if (path === "/help-settings/try/") return [{ ...ARTICLES[1], rank: 0.6 }];
    if (path === "/help-unanswered/") return [{ id: 7, query: "pub", example: "Le Pub ?", count: 2, last_at: "2026-12-20T21:00:00+00:00" }];
    throw new Error(`unexpected ${path}`);
  });
});

it("moves an FAQ article", () => {
  expect(moved(ARTICLES.slice(0, 2), 2, -1)).toEqual([2, 1]);
  expect(moved(ARTICLES.slice(0, 2), 1, -1)).toEqual([1, 2]);
});

it("lists the FAQ, a tab away from the guide, and puts the FAQ in order", async () => {
  const { wrapper } = await mountAdmin(ROUTES, "/admin/aide/");
  const faq = wrapper.get('[aria-labelledby="faq-heading"]').text();
  expect(faq).toContain("Brouillon");
  expect(faq).toContain("Sur Discord");
  expect(faq).toContain("1 oui, 3 non");
  const tabs = wrapper.get('nav[aria-label="Sources de l\'aide"]').findAll("a");
  expect(tabs.map((tab) => tab.text())).toEqual(["FAQ du Club\u00a0(2)", "Guide de QuestMaster\u00a0(1)", "Règlement\u00a0(0)"]);
  expect(tabs[0]!.attributes("aria-current")).toBe("page");
  expect(wrapper.find('[aria-labelledby="guide-heading"]').exists()).toBe(false);

  await wrapper.get('[aria-label="Descendre Question 1"]').trigger("click");
  await flushPromises();
  expect(apiSend).toHaveBeenCalledExactlyOnceWith("put", "/help-articles/order/", {}, { ids: [2, 1] });
  expect(wrapper.text()).toContain("« Question 1 » déplacée.");
});

it("publishes and puts forward the FAQ articles ticked, at once", async () => {
  const { wrapper } = await mountAdmin(ROUTES, "/admin/aide/");
  const publish = wrapper.findAll("button").find((b) => b.text() === "Publier")!;
  expect(publish.attributes("disabled")).toBeDefined();
  await wrapper.get('[aria-label="Cocher toutes les questions"]').setValue(true);
  await wrapper.findAll("button").find((b) => b.text() === "Mettre en avant")!.trigger("click");
  await flushPromises();
  expect(apiSend).toHaveBeenCalledExactlyOnceWith("post", "/help-articles/bulk/", {}, { ids: [1, 2], featured: true });
  expect(wrapper.text()).toContain("2 question(s) mise(s) en avant.");
  expect(wrapper.text()).toContain("0 cochée(s)");
});

it("shows the guide's articles on their tab", async () => {
  const { wrapper } = await mountAdmin(ROUTES, "/admin/aide/?source=guide");
  expect(wrapper.find('[aria-labelledby="faq-heading"]').exists()).toBe(false);
  expect(wrapper.get('[aria-labelledby="guide-heading"]').text()).toContain("Guide");
});

it("writes an FAQ article", async () => {
  const { wrapper, router } = await mountAdmin(ROUTES, "/admin/aide/new");
  await wrapper.get("#title").setValue(" Un joueur absent ? ");
  await wrapper.get("#summary").setValue("Écrivez-lui.");
  await wrapper.get("#category").setValue("Mener");
  await wrapper.get("#wordings").setValue("lapin\n\nno-show");
  await wrapper.get('input[value="q1"]').setValue(true);
  await wrapper.get("form.card-body").trigger("submit");
  await flushPromises();
  expect(apiSend).toHaveBeenCalledExactlyOnceWith("post", "/help-articles/", {}, {
    extra_wordings: [],
    featured: false,
    slug: null,
    title: "Un joueur absent ?",
    summary: "Écrivez-lui.",
    body_md: "",
    category: "Mener",
    audience: "all",
    link_path: null,
    related: ["q1"],
    wordings: ["lapin", "no-show"],
    published: false,
    discord: true,
  });
  expect(router.currentRoute.value.path).toBe("/admin/aide/");
});

it("words a taken address", async () => {
  const { wrapper } = await mountAdmin(ROUTES, "/admin/aide/1/edit");
  apiSend.mockRejectedValue(new ApiError(400, "SLUG_TAKEN", "taken", { field: "slug" }));
  await wrapper.get("form.card-body").trigger("submit");
  await flushPromises();
  expect(wrapper.text()).toContain("Cette adresse est déjà prise");
});

it("changes only the search settings of a guide article", async () => {
  const { wrapper } = await mountAdmin(ROUTES, "/admin/aide/3/edit");
  expect(wrapper.find("#title").exists()).toBe(false);
  expect(wrapper.text()).toContain("qm/help/q3.md");
  expect(wrapper.text()).toContain("Formulations du fichier : chercher");
  await wrapper.get("#extra-wordings").setValue("trouver");
  await wrapper.get("form.card-body").trigger("submit");
  await flushPromises();
  expect(apiSend).toHaveBeenCalledExactlyOnceWith("patch", "/help-articles/{id}/", { id: 3 }, {
    extra_wordings: ["trouver"],
    featured: false,
  });
});

it("keeps the synonyms, tries a question and lists what the search missed", async () => {
  const { wrapper } = await mountAdmin(ROUTES, "/admin/aide/recherche/");
  expect(wrapper.get<HTMLTextAreaElement>("#synonyms").element.value).toBe("MJ, meneur");
  await wrapper.get("#synonyms").setValue("MJ, meneur\nOS, one-shot");
  await wrapper.get('[aria-labelledby="synonyms-heading"] form').trigger("submit");
  await flushPromises();
  expect(apiSend).toHaveBeenCalledWith("put", "/help-settings/", {}, { synonyms: "MJ, meneur\nOS, one-shot" });

  await wrapper.get("#try").setValue("absent");
  await wrapper.get('[aria-labelledby="try-heading"] form').trigger("submit");
  await flushPromises();
  expect(apiGet).toHaveBeenCalledWith("/help-settings/try/", {}, { q: "absent" });
  expect(wrapper.get('[aria-labelledby="try-heading"] ol').text()).toContain("brouillon");

  const unanswered = wrapper.get('[aria-labelledby="unanswered-heading"]');
  expect(unanswered.text()).toContain("Le Pub ?");
  await unanswered.get('[aria-label="Retirer « Le Pub ? » de la liste"]').trigger("click");
  await flushPromises();
  expect(apiSend).toHaveBeenCalledWith("delete", "/help-unanswered/{id}/", { id: 7 });
  expect(wrapper.get('[aria-labelledby="unhelpful-heading"]').text()).toContain("Question 2");
});

import { flushPromises, type VueWrapper } from "@vue/test-utils";
import { beforeEach, expect, it, vi } from "vitest";
import type { RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import type { RuleArticle } from "../../rules";
import RuleArticleFormPage from "./RuleArticleFormPage.vue";
import RulesAdminPage from "./RulesAdminPage.vue";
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
    session: {
      status: "authenticated",
      user: { id: "1", is_admin: false, permissions: ["rules.manage"] },
    },
    ready: Promise.resolve(),
  }),
}));

const admin = { permission: "rules.manage" };
const ROUTES: RouteRecordRaw[] = [
  {
    path: "/admin/reglement/",
    component: RulesAdminPage,
    meta: { admin, rulesDocument: "general" },
  },
  {
    path: "/admin/reglement/mj/",
    component: RulesAdminPage,
    meta: { admin, rulesDocument: "gm" },
  },
  {
    path: "/admin/reglement/mj/new",
    component: RuleArticleFormPage,
    meta: { admin, rulesDocument: "gm" },
  },
  {
    path: "/admin/reglement/:id/edit",
    component: RuleArticleFormPage,
    meta: { admin, rulesDocument: "general" },
  },
  { path: "/reglement/", component: RulesAdminPage },
];

function article(id: number, changes: Partial<RuleArticle> = {}): RuleArticle {
  return {
    id,
    document: "general",
    position: id,
    emoji: "🎲",
    title: `Article ${id}`,
    summary: "",
    body_md: "Le texte.",
    breaches: [],
    updated_at: "2026-12-21T10:00:00+00:00",
    ...changes,
  };
}

const DRAFT = {
  document: "general",
  name: "Règlement du Club JDR",
  path: "/reglement/",
  version: { number: 2, published_at: "2026-12-21T10:00:00+00:00" },
  changes: 1,
  articles: [article(1, { summary: "En bref." }), article(2)],
};

beforeEach(() => {
  apiSend
    .mockReset()
    .mockResolvedValue({
      ...DRAFT,
      version: { ...DRAFT.version, number: 3 },
      changes: 0,
    });
  apiGet
    .mockReset()
    .mockImplementation(async (path: string, params?: { id?: number }) => {
      if (path === "/rule-documents/{document}/") return DRAFT;
      if (path === "/rule-articles/{id}/")
        return DRAFT.articles.find((a) => a.id === params?.id);
      throw new Error(`unexpected ${path}`);
    });
});

async function confirmPublish(wrapper: VueWrapper): Promise<void> {
  const dialog = wrapper
    .findAll("dialog")
    .find((each) => each.text().includes("publier une nouvelle version"))!;
  await dialog
    .findAll("button")
    .find((button) => button.text() === "Publier")!
    .trigger("click");
  await flushPromises();
}

it("lists the draft numbered, moves an article and publishes after a confirmation", async () => {
  const { wrapper } = await mountAdmin(ROUTES, "/admin/reglement/");
  expect(apiGet).toHaveBeenCalledWith("/rule-documents/{document}/", {
    document: "general",
  });
  expect(wrapper.text()).toContain(
    "Version 2 en vigueur depuis le 21 décembre 2026",
  );
  expect(wrapper.text()).toContain("1 article à publier");
  const rows = wrapper.findAll("tbody tr");
  expect(rows[0]!.text()).toContain("Article 1");
  expect(rows[0]!.text()).toContain("Version courte, avec « Détail »");
  expect(rows[1]!.text()).toContain("Texte complet");

  await wrapper.get('[aria-label="Descendre Article 1"]').trigger("click");
  await flushPromises();
  expect(apiSend).toHaveBeenCalledWith(
    "put",
    "/rule-documents/{document}/order/",
    { document: "general" },
    { ids: [2, 1] },
  );

  apiSend.mockClear();
  const publish = wrapper
    .findAll("button")
    .find((b) => b.text() === "Publier")!;
  await publish.trigger("click");
  await flushPromises();
  await confirmPublish(wrapper);
  expect(apiSend).toHaveBeenCalledExactlyOnceWith(
    "post",
    "/rule-documents/{document}/publish/",
    { document: "general" },
    { ask_acceptance: false },
  );
  expect(wrapper.text()).toContain("Version 3 publiée");
});

it("asks the members to accept a new version again when told to", async () => {
  const { wrapper } = await mountAdmin(ROUTES, "/admin/reglement/");
  await wrapper.findAll("button").find((b) => b.text() === "Publier")!.trigger("click");
  await flushPromises();
  await wrapper.get('dialog input[type="checkbox"]').setValue(true);
  apiSend.mockClear();
  await confirmPublish(wrapper);
  expect(apiSend).toHaveBeenCalledWith(
    "post",
    "/rule-documents/{document}/publish/",
    { document: "general" },
    { ask_acceptance: true },
  );
});

it("words a publication refused for want of change", async () => {
  const { wrapper } = await mountAdmin(ROUTES, "/admin/reglement/");
  apiSend.mockRejectedValue(new ApiError(400, "RULES_UNCHANGED", "same"));
  await wrapper
    .findAll("button")
    .find((b) => b.text() === "Publier")!
    .trigger("click");
  await flushPromises();
  await confirmPublish(wrapper);
  expect(wrapper.text()).toContain(
    "Rien n'a changé depuis la version en vigueur.",
  );
});

it("loads the GM rules' own draft when their tab is picked, and publishes that one", async () => {
  const GM_DRAFT = {
    ...DRAFT,
    document: "gm",
    name: "Règlement des MJ",
    version: null,
    changes: 1,
    articles: [article(9, { document: "gm", title: "Annonces extérieures" })],
  };
  apiGet.mockImplementation(async (_path: string, params?: { document?: string }) =>
    params?.document === "gm" ? GM_DRAFT : DRAFT,
  );
  const { wrapper, router } = await mountAdmin(ROUTES, "/admin/reglement/");
  await wrapper.findAll("button").find((b) => b.text() === "Publier")!.trigger("click");
  await flushPromises();
  await confirmPublish(wrapper);
  expect(wrapper.text()).toContain("Version 3 publiée");

  await router.push("/admin/reglement/mj/");
  await flushPromises();
  expect(apiGet).toHaveBeenCalledWith("/rule-documents/{document}/", { document: "gm" });
  expect(wrapper.text()).toContain("Jamais publié");
  expect(wrapper.text()).toContain("Annonces extérieures");
  expect(wrapper.text()).not.toContain("Version 3 publiée");

  apiSend.mockClear();
  await wrapper.findAll("button").find((b) => b.text() === "Publier")!.trigger("click");
  await flushPromises();
  await confirmPublish(wrapper);
  expect(apiSend).toHaveBeenCalledExactlyOnceWith(
    "post",
    "/rule-documents/{document}/publish/",
    { document: "gm" },
    { ask_acceptance: false },
  );
});

it("writes an article of the GM rules", async () => {
  const { wrapper, router } = await mountAdmin(
    ROUTES,
    "/admin/reglement/mj/new",
  );
  await wrapper.get("#emoji").setValue("🎭");
  await wrapper.get("#title").setValue(" Responsabilités ");
  await wrapper.get("#body").setValue("Le MJ veille.");
  await wrapper.get("form.card-body").trigger("submit");
  await flushPromises();
  expect(apiSend).toHaveBeenCalledExactlyOnceWith(
    "post",
    "/rule-documents/{document}/articles/",
    { document: "gm" },
    {
      emoji: "🎭",
      title: "Responsabilités",
      summary: "",
      body_md: "Le MJ veille.",
      breaches: [],
    },
  );
  expect(router.currentRoute.value.path).toBe("/admin/reglement/mj/");
});

it("writes an article's sanctions table, a blank sanction closing up", async () => {
  const { wrapper } = await mountAdmin(ROUTES, "/admin/reglement/mj/new");
  await wrapper.get("#title").setValue("Comportement");
  await wrapper.get("#body").setValue("Restez poli.");
  const add = wrapper.findAll("button").find((b) => b.text() === "Ajouter un manquement")!;
  await add.trigger("click");
  await wrapper.get("#breach-0").setValue(" Débat houleux ");
  const levels = wrapper.findAll("fieldset fieldset select");
  await levels[0]!.setValue("reminder");
  await levels[2]!.setValue("role");
  await wrapper.get('[aria-label="Manquement 1, précision de la sanction la 3e fois"]').setValue(" + avertissement ");
  await add.trigger("click");
  await wrapper.get('[aria-label="Retirer le manquement 2"]').trigger("click");
  await wrapper.get("form.card-body").trigger("submit");
  await flushPromises();
  expect(apiSend.mock.calls[0]?.[3]).toMatchObject({
    breaches: [
      {
        id: null,
        label: "Débat houleux",
        steps: [
          { level: "reminder", detail: "" },
          { level: "role", detail: "+ avertissement" },
        ],
      },
    ],
  });
});

it("keeps a breach's id when the article is changed", async () => {
  const breach = { id: "b1", label: "Débat", steps: [{ level: "ban" as const, detail: "" }] };
  apiGet.mockImplementation(async (path: string) =>
    path === "/rule-articles/{id}/" ? article(1, { breaches: [breach] }) : DRAFT,
  );
  const { wrapper } = await mountAdmin(ROUTES, "/admin/reglement/1/edit");
  expect(wrapper.get<HTMLInputElement>("#breach-0").element.value).toBe("Débat");
  await wrapper.get("form.card-body").trigger("submit");
  await flushPromises();
  expect(apiSend.mock.calls[0]?.[3]).toMatchObject({ breaches: [breach] });
});

it("changes an article and words a refused field", async () => {
  const { wrapper } = await mountAdmin(ROUTES, "/admin/reglement/1/edit");
  expect(wrapper.get<HTMLTextAreaElement>("#summary").element.value).toBe(
    "En bref.",
  );
  apiSend.mockRejectedValue(
    new ApiError(400, "VALIDATION_ERROR", "bad", { field: "body_md" }),
  );
  await wrapper.get("form.card-body").trigger("submit");
  await flushPromises();
  expect(wrapper.text()).toContain("Il faut le texte complet");
});

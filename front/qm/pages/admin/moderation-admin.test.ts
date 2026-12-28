import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import type { RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import { takePendingFlashes } from "../../flash";
import InfractionFormPage from "./InfractionFormPage.vue";
import ModerationAdminPage from "./ModerationAdminPage.vue";
import UserInfractionsPage from "./UserInfractionsPage.vue";
import { confirmDelete, mountAdmin } from "./testing";

const apiGet = vi.fn();
const apiSend = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: { id: "1", is_admin: false, permissions: ["moderation.manage"] } as Record<string, unknown>,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

const MODERATION = { permission: "moderation.manage" };
const ROUTES: RouteRecordRaw[] = [
  { path: "/admin/infractions/", component: ModerationAdminPage, meta: { admin: MODERATION } },
  { path: "/admin/infractions/user/:id(\\d+)", component: UserInfractionsPage, meta: { admin: MODERATION } },
  { path: "/admin/infractions/:id(\\d+)/edit", component: InfractionFormPage, meta: { admin: MODERATION } },
];

// A Discord id beyond Number's safe integers: must reach the API unchanged.
const ALICE = { id: "123456789012345678", name: "Alice", avatar: "/a.webp" };
const INFRACTION = {
  id: 7,
  user: ALICE,
  admin: { id: "1", name: "Notsag", avatar: "/n.webp" },
  severity: 2,
  rule_article: "Art. 4",
  cited_article: null as null | Record<string, unknown>,
  message_link: "https://discord.com/channels/1/2/3",
  moderation_post_id: null as string | null,
  todo: null as null | { id: number; title: string },
  reason: "Propos déplacés",
  // 20:30 UTC is 21:30 in Paris (winter).
  created_at: "2026-11-20T20:30:00+00:00",
};
// The moderation forum's posts offered for Alice: her task's, then another (none by default).
let POSTS: unknown[] = [];
const ALICE_POSTS = [
  { id: "910", name: "[Modo] Alice", archived: false, todo: { id: 5, title: "Insulte" }, about_member: true },
  { id: "911", name: "[Modo] Bob", archived: true, todo: null, about_member: false },
];
// The general rules in force; the GM's never published.
const RULES = {
  document: "general",
  name: "Règlement du Club",
  number: 2,
  published_at: "2026-12-21T10:00:00+00:00",
  articles: [
    {
      id: 11,
      anchor: "article-1",
      label: "Article 1",
      emoji: "🤝",
      title: "Respect",
      body_html: "",
      breaches: [{ id: "b1", label: "Débat houleux", steps: [{ level: "reminder", name: "Rappel à l'ordre" }] }],
    },
    { id: 12, anchor: "article-2", label: "Article 2", emoji: "⏰", title: "Ponctualité", body_html: "", breaches: [] },
  ],
};

beforeEach(() => {
  apiGet.mockImplementation(async (path: string, params?: Record<string, unknown>) => {
    if (path === "/infractions/") return { items: [INFRACTION], page: 1, pages: 1, total: 1, per_page: 25 };
    if (path === "/users/{userId}/") return ALICE;
    if (path === "/users/{userId}/infractions/") return [INFRACTION];
    if (path === "/infractions/{infractionId}/") return INFRACTION;
    if (path === "/users/search/") return [];
    if (path === "/users/{userId}/moderation-posts/") return POSTS;
    if (path === "/users/{userId}/sanction-plan/")
      return { occurrence: 2, sanction: { level: "warning", name: "Avertissement" }, warnings: 1 };
    if (path === "/rules/{document}/") {
      if (params?.document === "general") return RULES;
      throw new ApiError(404, "NOT_FOUND", "These rules are not published.");
    }
    throw new Error(`unexpected ${path}`);
  });
  apiSend.mockResolvedValue(INFRACTION);
});
afterEach(() => {
  POSTS = [];
  vi.clearAllMocks();
  takePendingFlashes();
});

describe("the moderation log", () => {
  it("puts « Aide » beside « Visite guidée », never twice", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/infractions/");
    await flushPromises();
    const help = wrapper.findAll("[data-admin-help]");
    expect(help).toHaveLength(1);
    expect(help[0]!.attributes("href")).toBe("/aide/admin-moderation/");
    expect(help[0]!.element.nextElementSibling?.textContent).toContain("Visite guidée");
    expect(wrapper.get("h1").element.parentElement!.querySelector("[data-admin-help]")).toBeNull();
  });

  it("is searched and filtered by severity through the API", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/infractions/?q=propos&severity=2");
    expect(apiGet).toHaveBeenCalledWith("/infractions/", {}, { page: 1, per_page: 25, search: "propos", severity: 2 });
    const row = wrapper.get("tbody tr");
    expect(row.text()).toContain("2026-11-20 21:30");
    expect(row.text()).toContain("Avertissement");
    expect(row.text()).toContain("Art. 4");
    expect(row.get("a").attributes("href")).toBe(`/admin/infractions/user/${ALICE.id}`);
  });

  it("ignores an unknown severity", async () => {
    await mountAdmin(ROUTES, "/admin/infractions/?severity=9");
    expect(apiGet).toHaveBeenCalledWith("/infractions/", {}, { page: 1, per_page: 25 });
  });

  it("opens a member's history from a typed Discord id", async () => {
    const { wrapper, router } = await mountAdmin(ROUTES, "/admin/infractions/");
    await wrapper.get("#moderate-user").setValue(ALICE.id);
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(router.currentRoute.value.path).toBe(`/admin/infractions/user/${ALICE.id}`);
  });
});

describe("a member's history", () => {
  it("records an infraction, the date typed in Paris time", async () => {
    const { wrapper } = await mountAdmin(ROUTES, `/admin/infractions/user/${ALICE.id}`);
    expect(wrapper.get("h1").text()).toBe("Infractions de Alice");
    expect((wrapper.get("#severity").element as HTMLSelectElement).value).toBe("1");

    await wrapper.get("#reason").setValue("  Spam ");
    const options = wrapper.findAll("#rule_article_id option").map((option) => option.text());
    expect(options).toEqual(["Aucun", "Article 1 – Respect", "Article 2 – Ponctualité"]);
    await wrapper.get("#rule_article_id").setValue("12");
    await wrapper.get("#created_at").setValue("2026-11-01T10:00");
    await wrapper.get("#new-infraction").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/users/{userId}/infractions/", { userId: ALICE.id }, {
      reason: "Spam",
      severity: 1,
      rule_article_id: 12,
      rule_breach_id: null,
      message_link: null,
      moderation_post_id: null,
      todo_id: null,
      created_at: "2026-11-01T10:00",
    });
    expect(wrapper.text()).toContain("Infraction enregistrée.");
    expect((wrapper.get("#reason").element as HTMLTextAreaElement).value).toBe("");
  });

  it("names the breach, and says what the table plans for the member", async () => {
    const { wrapper } = await mountAdmin(ROUTES, `/admin/infractions/user/${ALICE.id}`);
    expect(wrapper.find("#rule_breach_id").exists()).toBe(false);
    await wrapper.get("#rule_article_id").setValue("11");
    await wrapper.get("#rule_breach_id").setValue("b1");
    await flushPromises();
    expect(apiGet).toHaveBeenCalledWith("/users/{userId}/sanction-plan/", { userId: ALICE.id }, { article_id: 11, breach_id: "b1" });
    expect(wrapper.get("output").text()).toBe(
      "C'est la 2e fois pour ce manquement : le tableau prévoit Avertissement. Avertissements déjà reçus : 1.",
    );
    await wrapper.get("#rule_article_id").setValue("12");
    await flushPromises();
    expect(wrapper.find("#rule_breach_id").exists()).toBe(false);
    await wrapper.get("#rule_article_id").setValue("11");
    expect((wrapper.get("#rule_breach_id").element as HTMLSelectElement).selectedIndex).toBe(0);
  });

  it("comes from a task, in its post; the others offered after the member's", async () => {
    POSTS = ALICE_POSTS;
    const { wrapper, router } = await mountAdmin(ROUTES, `/admin/infractions/user/${ALICE.id}?tache=5`);
    await flushPromises();
    const picker = wrapper.get("#moderation_post_id");
    expect((picker.element as HTMLSelectElement).value).toBe("910");
    expect(picker.findAll("optgroup").map((group) => group.attributes("label"))).toEqual(["Ses posts", "Autres posts du forum"]);
    expect(picker.text()).toContain("[Modo] Bob (archivé)");
    expect(wrapper.get("#moderation_post_hint").text()).toContain("Depuis la tâche « Insulte »");
    expect(wrapper.find("#message_link").exists()).toBe(false);

    await wrapper.get("#reason").setValue("Insulte");
    await wrapper.get("#new-infraction").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith(
      "post",
      "/users/{userId}/infractions/",
      { userId: ALICE.id },
      expect.objectContaining({ moderation_post_id: "910", todo_id: 5, message_link: null }),
    );
    expect(router.currentRoute.value.query).toEqual({});
  });

  it("keeps a free link as a last resort", async () => {
    POSTS = ALICE_POSTS;
    const { wrapper } = await mountAdmin(ROUTES, `/admin/infractions/user/${ALICE.id}`);
    await flushPromises();
    expect((wrapper.get("#moderation_post_id").element as HTMLSelectElement).value).toBe("");
    await wrapper.get("#moderation_post_id").setValue("link");
    await wrapper.get("#message_link").setValue("https://example.org/a");
    await wrapper.get("#reason").setValue("x");
    await wrapper.get("#new-infraction").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith(
      "post",
      "/users/{userId}/infractions/",
      { userId: ALICE.id },
      expect.objectContaining({ moderation_post_id: null, todo_id: null, message_link: "https://example.org/a" }),
    );
  });

  it("words a refused field", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x", { fields: { message_link: ["bad"] } }));
    const { wrapper } = await mountAdmin(ROUTES, `/admin/infractions/user/${ALICE.id}`);
    await wrapper.get("#reason").setValue("x");
    await wrapper.get("#new-infraction").trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("Le lien doit être une adresse https://.");
  });

  it("deletes an infraction after confirmation", async () => {
    const { wrapper } = await mountAdmin(ROUTES, `/admin/infractions/user/${ALICE.id}`);
    await confirmDelete(wrapper, "l'infraction du 2026-11-20 21:30");
    expect(apiSend).toHaveBeenCalledWith("delete", "/infractions/{infractionId}/", { infractionId: 7 });
    expect(wrapper.text()).toContain("Infraction supprimée.");
  });
});

describe("the infraction form", () => {
  it("edits an infraction and goes back to the member's history", async () => {
    const { wrapper, router } = await mountAdmin(ROUTES, "/admin/infractions/7/edit");
    expect((wrapper.get("#created_at").element as HTMLInputElement).value).toBe("2026-11-20T21:30");
    expect((wrapper.get("#severity").element as HTMLSelectElement).value).toBe("2");

    await wrapper.get("#severity").setValue("0");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/infractions/{infractionId}/", { infractionId: 7 }, {
      reason: "Propos déplacés",
      severity: 0,
      rule_article_id: null,
      rule_breach_id: null,
      message_link: "https://discord.com/channels/1/2/3",
      moderation_post_id: null,
      todo_id: null,
      created_at: "2026-11-20T21:30",
    });
    expect(router.currentRoute.value.path).toBe(`/admin/infractions/user/${ALICE.id}`);
    expect(takePendingFlashes()).toEqual([{ category: "success", message: "Infraction mise à jour." }]);
  });

  it("shows the text typed before the rules were in QuestMaster", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/infractions/7/edit");
    expect((wrapper.get("#rule_article_id").element as HTMLSelectElement).selectedIndex).toBe(0);
    expect(wrapper.get("#rule_article_hint").text()).toContain("« Art. 4 »");
  });

  it("keeps offering an article as it read in an older version", async () => {
    const cited = {
      id: 11,
      document: "general",
      label: "Article 3",
      emoji: "🤝",
      title: "Respect",
      version: 1,
      breach: { id: "old", label: "Insulte" },
    };
    apiGet.mockImplementation(async (path: string, params?: Record<string, unknown>) => {
      if (path === "/infractions/{infractionId}/") return { ...INFRACTION, rule_article: null, cited_article: cited };
      if (path === "/rules/{document}/" && params?.document === "general") return RULES;
      throw new ApiError(404, "NOT_FOUND", "x");
    });
    const { wrapper } = await mountAdmin(ROUTES, "/admin/infractions/7/edit");
    const select = wrapper.get("#rule_article_id");
    expect((select.element as HTMLSelectElement).value).toBe("11");
    expect(select.findAll("option").map((option) => option.text())).toContain("Article 3 – Respect (version 1)");
    expect(wrapper.find("#rule_article_hint").exists()).toBe(false);

    const breaches = wrapper.findAll("#rule_breach_id option").map((option) => option.text());
    expect(breaches).toEqual(["Aucun en particulier", "Insulte (version 1)", "Débat houleux"]);

    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(apiSend.mock.calls[0]?.[3]).toMatchObject({ rule_article_id: 11, rule_breach_id: "old" });
  });
});

describe("a deleted member", () => {
  it("keeps a readable history, without a new infraction", async () => {
    const known = apiGet.getMockImplementation()!;
    const gone = { ...INFRACTION, user: { ...ALICE, name: `Ancien membre (${ALICE.id})` } };
    apiGet.mockImplementation(async (path: string) => {
      if (path === "/users/{userId}/") throw new ApiError(404, "NOT_FOUND", "User not found");
      if (path === "/users/{userId}/infractions/") return [gone];
      return known(path);
    });
    const { wrapper } = await mountAdmin(ROUTES, `/admin/infractions/user/${ALICE.id}`);
    expect(wrapper.get("h1").text()).toContain(`Ancien membre (${ALICE.id})`);
    expect(wrapper.text()).toContain("Ce compte a été supprimé");
    expect(wrapper.text()).toContain("Propos déplacés");
    expect(wrapper.find("#new-infraction").exists()).toBe(false);
  });
});

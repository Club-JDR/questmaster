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
  message_link: "https://discord.com/channels/1/2/3",
  reason: "Propos déplacés",
  // 20:30 UTC is 21:30 in Paris (winter).
  created_at: "2026-11-20T20:30:00+00:00",
};

beforeEach(() => {
  apiGet.mockImplementation(async (path: string) => {
    if (path === "/infractions/") return { items: [INFRACTION], page: 1, pages: 1, total: 1, per_page: 25 };
    if (path === "/users/{userId}/") return ALICE;
    if (path === "/users/{userId}/infractions/") return [INFRACTION];
    if (path === "/infractions/{infractionId}/") return INFRACTION;
    if (path === "/users/search/") return [];
    throw new Error(`unexpected ${path}`);
  });
  apiSend.mockResolvedValue(INFRACTION);
});
afterEach(() => {
  vi.clearAllMocks();
  takePendingFlashes();
});

describe("the moderation log", () => {
  it("is searched and filtered by severity through the API", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/infractions/?q=propos&severity=2");
    expect(apiGet).toHaveBeenCalledWith("/infractions/", {}, { page: 1, per_page: 25, search: "propos", severity: 2 });
    const row = wrapper.get("tbody tr");
    expect(row.text()).toContain("2026-11-20 21:30");
    expect(row.text()).toContain("Avertissement");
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
    await wrapper.get("#created_at").setValue("2026-11-01T10:00");
    await wrapper.get("#new-infraction").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/users/{userId}/infractions/", { userId: ALICE.id }, {
      reason: "Spam",
      severity: 1,
      rule_article: null,
      message_link: null,
      created_at: "2026-11-01T10:00",
    });
    expect(wrapper.text()).toContain("Infraction enregistrée.");
    expect((wrapper.get("#reason").element as HTMLTextAreaElement).value).toBe("");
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
      rule_article: "Art. 4",
      message_link: "https://discord.com/channels/1/2/3",
      created_at: "2026-11-20T21:30",
    });
    expect(router.currentRoute.value.path).toBe(`/admin/infractions/user/${ALICE.id}`);
    expect(takePendingFlashes()).toEqual([{ category: "success", message: "Infraction mise à jour." }]);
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

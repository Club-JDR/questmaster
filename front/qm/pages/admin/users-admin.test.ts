import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import type { RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import { takePendingFlashes } from "../../flash";
import UserFormPage from "./UserFormPage.vue";
import UserGamesAdminPage from "./UserGamesAdminPage.vue";
import UsersAdminPage from "./UsersAdminPage.vue";
import { mountAdmin } from "./testing";

const apiGet = vi.fn();
const apiSend = vi.fn();
const viewAs = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: { id: "1", is_admin: false, permissions: ["users.view"] } as Record<string, unknown>,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
  viewAs: (...args: unknown[]) => viewAs(...args),
}));

const USERS = { permission: "users.view" };
const ROUTES: RouteRecordRaw[] = [
  { path: "/admin/users/", component: UsersAdminPage, meta: { admin: USERS } },
  { path: "/admin/users/:id(\\d+)/edit", component: UserFormPage, meta: { admin: USERS } },
  { path: "/admin/users/:id(\\d+)/games", component: UserGamesAdminPage, meta: { admin: USERS } },
];

// Discord ids beyond Number's safe integers: must reach the API unchanged.
const ALICE = {
  id: "123456789012345678",
  name: "Alice",
  username: "alice",
  // Naive UTC, as the API sends it: 23:30 UTC is the next day in Paris.
  not_player_as_of: "2026-03-31T23:30:00",
  can_post_games: false,
};
const BOB = { id: "223456789012345678", name: "Bob", username: null, not_player_as_of: null, can_post_games: true };
const GAME = {
  id: 5,
  slug: "la-nuit",
  name: "La Nuit",
  type: "oneshot",
  status: "open",
  date: "2026-10-31T19:00:00+00:00",
};

beforeEach(() => {
  session.user = { id: "1", is_admin: false, permissions: ["users.view"] };
  apiGet.mockImplementation(async (path: string, params?: { userId?: string }) => {
    if (path === "/users/") return { items: [ALICE, BOB], page: 1, pages: 1, total: 2, per_page: 25 };
    if (path === "/users/{userId}/") {
      if (params?.userId === ALICE.id) return ALICE;
      throw new ApiError(404, "NOT_FOUND", "nope");
    }
    if (path === "/users/{userId}/games/") return { gm: [GAME], player: [], viewer: [] };
    throw new Error(`unexpected ${path}`);
  });
  apiSend.mockResolvedValue(ALICE);
});
afterEach(() => {
  vi.clearAllMocks();
  takePendingFlashes();
});

describe("the users list", () => {
  it("searches through the API, and shows who stopped playing (Paris time)", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/users/?q=ali&page=2");
    expect(apiGet).toHaveBeenCalledWith("/users/", {}, { page: 2, per_page: 25, search: "ali" });
    const rows = wrapper.findAll("tbody tr");
    expect(rows[0]!.text()).toContain("2026-04-01");
    expect(rows[1]!.text()).toContain("Actif");
  });

  it("links to moderation only for moderators", async () => {
    const plain = await mountAdmin(ROUTES, "/admin/users/");
    expect(plain.wrapper.find(`[aria-label="Infractions de Alice"]`).exists()).toBe(false);

    session.user = { id: "1", is_admin: false, permissions: ["users.view", "moderation.manage"] };
    const moderator = await mountAdmin(ROUTES, "/admin/users/");
    expect(moderator.wrapper.get(`[aria-label="Infractions de Alice"]`).attributes("href")).toBe(
      `/admin/infractions/user/${ALICE.id}`,
    );
  });
});

describe("the user form", () => {
  beforeEach(() => {
    session.user = { id: "1", is_admin: false, permissions: ["users.view", "users.manage"] };
  });

  it("only shows a member without the right to edit them", async () => {
    session.user = { id: "1", is_admin: false, permissions: ["users.view"] };
    const { wrapper } = await mountAdmin(ROUTES, `/admin/users/${ALICE.id}/edit`);
    expect(wrapper.text()).toContain("réservé aux personnes ayant le droit « Modifier les utilisateurs »");
    expect(wrapper.get("fieldset").attributes("disabled")).toBeDefined();
    expect(wrapper.find('button[type="submit"]').exists()).toBe(false);
    expect(wrapper.find(`a[href="/admin/users/${ALICE.id}/games"]`).exists()).toBe(true);
  });

  it("edits a member, the date typed in Paris time and sent as an instant", async () => {
    const { wrapper, router } = await mountAdmin(ROUTES, `/admin/users/${ALICE.id}/edit`);
    expect(apiGet).toHaveBeenCalledWith("/users/{userId}/", { userId: ALICE.id });
    expect((wrapper.get("#not_player_as_of").element as HTMLInputElement).value).toBe("2026-04-01T01:30");

    await wrapper.get("#name").setValue(" Alice B. ");
    await wrapper.get("#can_post_games").setValue(true);
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/users/{userId}/", { userId: ALICE.id }, {
      name: "Alice B.",
      not_player_as_of: "2026-03-31T23:30:00.000Z",
      can_post_games: true,
    });
    expect(router.currentRoute.value.path).toBe("/admin/users/");
    expect(takePendingFlashes()).toEqual([{ category: "success", message: "Utilisateur mis à jour." }]);
  });

  it("marks a member active again by clearing the date", async () => {
    const { wrapper } = await mountAdmin(ROUTES, `/admin/users/${ALICE.id}/edit`);
    await wrapper.get("#not_player_as_of").setValue("");
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith(
      "patch",
      "/users/{userId}/",
      { userId: ALICE.id },
      expect.objectContaining({ not_player_as_of: null }),
    );
  });

  it("says when the member does not exist", async () => {
    const { wrapper } = await mountAdmin(ROUTES, `/admin/users/${BOB.id}/edit`);
    expect(wrapper.get("[data-error=not-found] h2").text()).toBe("Utilisateur introuvable");
    expect(wrapper.find("form").exists()).toBe(false);
  });
});

describe("a user's games", () => {
  it("lists them by role; the raw editor link is for admins", async () => {
    const { wrapper } = await mountAdmin(ROUTES, `/admin/users/${ALICE.id}/games`);
    expect(apiGet).toHaveBeenCalledWith("/users/{userId}/games/", { userId: ALICE.id });
    expect(wrapper.get("h1").text()).toBe("Annonces de Alice");
    const tables = wrapper.findAll("table");
    expect(tables[0]!.text()).toContain("La Nuit");
    expect(tables[1]!.text()).toContain("Aucune annonce en tant que joueur.");
    expect(wrapper.find('[aria-label="Éditer La Nuit"]').exists()).toBe(false);

    session.user = { id: "1", is_admin: true, permissions: [] };
    const admin = await mountAdmin(ROUTES, `/admin/users/${ALICE.id}/games`);
    expect(admin.wrapper.get('[aria-label="Éditer La Nuit"]').attributes("href")).toBe("/admin/games/5/edit");
  });
});

describe("view-as", () => {
  it("is offered to admins, for others than themselves, outside a view-as", async () => {
    const plain = await mountAdmin(ROUTES, "/admin/users/");
    expect(plain.wrapper.find('[aria-label="Incarner Alice"]').exists()).toBe(false);

    session.user = { id: BOB.id, is_admin: true, permissions: [], impersonator: null };
    const admin = await mountAdmin(ROUTES, "/admin/users/");
    expect(admin.wrapper.find('[aria-label="Incarner Alice"]').exists()).toBe(true);
    expect(admin.wrapper.find('[aria-label="Incarner Bob"]').exists()).toBe(false);

    session.user = { id: BOB.id, is_admin: true, permissions: [], impersonator: { id: "9", name: "Root" } };
    const nested = await mountAdmin(ROUTES, "/admin/users/");
    expect(nested.wrapper.find('[aria-label="Incarner Alice"]').exists()).toBe(false);
  });

  it("starts after confirmation, and words a refusal", async () => {
    session.user = { id: "1", is_admin: true, permissions: [], impersonator: null };
    viewAs.mockRejectedValueOnce(new ApiError(400, "ALREADY_IMPERSONATING", "x"));
    const { wrapper } = await mountAdmin(ROUTES, `/admin/users/${ALICE.id}/edit`);
    const open = wrapper.findAll("button").find((button) => button.text() === "Incarner")!;
    await open.trigger("click");
    const confirm = wrapper.get("dialog").findAll("button").find((button) => button.text() === "Incarner")!;

    await confirm.trigger("click");
    await flushPromises();
    expect(viewAs).toHaveBeenCalledWith(ALICE.id);
    expect(wrapper.get("dialog [role=alert]").text()).toBe("Vous incarnez déjà un autre utilisateur.");
  });
});

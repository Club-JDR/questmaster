import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import type { RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import PermissionsAdminPage from "./PermissionsAdminPage.vue";
import { confirmDelete, mountAdmin } from "./testing";

const apiGet = vi.fn();
const apiSend = vi.fn();
const session = reactive({
  status: "authenticated" as const,
  user: { id: "1", is_admin: true, permissions: [] } as Record<string, unknown>,
});

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
  apiSend: (...args: unknown[]) => apiSend(...args),
}));
// The shell's badges: not what these tests are about.
vi.mock("../../admin/waiting", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../admin/waiting")>()),
  refreshWaiting: () => Promise.resolve(),
}));
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

const ROUTES: RouteRecordRaw[] = [
  {
    path: "/admin/permissions/",
    component: PermissionsAdminPage,
    meta: { admin: { permission: null } },
  },
];

// Discord ids beyond Number's safe integers: must reach the API unchanged.
const ROLE_ID = "1100000000000000001";
const CATALOG = {
  catalog: [
    { key: "users.view", label: "Consulter les utilisateurs" },
    { key: "moderation.manage", label: "Gérer la modération" },
  ],
  grants: [
    {
      id: 4,
      permission_key: "moderation.manage",
      subject_type: "role",
      subject_id: ROLE_ID,
      subject_label: "Modération",
      granted_by_id: null,
      created_at: null,
    },
  ],
};

const DIRECTORY = {
  channels: [],
  roles: [
    { id: ROLE_ID, name: "Modération" },
    { id: "1100000000000000002", name: "Joueur" },
  ],
  read_at: "2026-12-26T10:00:00+00:00",
  refreshing: false,
};

beforeEach(() => {
  apiGet.mockImplementation(async (path: string) => {
    if (path === "/permissions/") return CATALOG;
    if (path === "/discord/directory/") return DIRECTORY;
    throw new Error(`unexpected ${path}`);
  });
  apiSend.mockResolvedValue({});
});
afterEach(() => vi.clearAllMocks());

describe("the permissions", () => {
  it("lists each capability with who holds it", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/permissions/");
    const rows = wrapper.findAll("tbody tr");
    expect(rows.map((row) => row.find("td span").text())).toEqual(["Consulter les utilisateurs", "Gérer la modération"]);
    // What each one opens: its admin sections.
    expect(rows[0]!.text()).toContain("Ouvre : Utilisateurs");
    expect(rows[1]!.text()).toContain("Ouvre : Modération");
    expect(rows[0]!.text()).toContain("Aucun");
    expect(rows[1]!.text()).toContain("Modération");
  });

  it("grants a capability to a user, the id kept as typed", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/permissions/");
    expect((wrapper.get("#permission_key").element as HTMLSelectElement).value).toBe("users.view");

    await wrapper.get("#permission_key").setValue("moderation.manage");
    await wrapper.get('input[value="user"]').setValue(true);
    await wrapper.get("#subject_user").setValue(` ${ROLE_ID} `);
    await wrapper.get("#grant-form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/permissions/grants/", {}, {
      permission_key: "moderation.manage",
      subject_type: "user",
      subject_id: ROLE_ID,
    });
    expect(wrapper.text()).toContain("Permission accordée.");
    expect((wrapper.get("#subject_user").element as HTMLInputElement).value).toBe("");
    expect(apiGet.mock.calls.filter((call) => call[0] === "/permissions/")).toHaveLength(2);
  });

  it("grants a capability to a Discord role picked by name, and says what it opens", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/permissions/");
    await wrapper.get("#permission_key").setValue("moderation.manage");
    expect(wrapper.get("#permission_opens").text()).toBe("« Gérer la modération » ouvre : Modération.");
    const options = wrapper.findAll("#subject_id option").map((option) => option.text());
    expect(options).toEqual(["— Choisir un rôle —", "@Modération", "@Joueur", "Autre (saisir un ID)…"]);
    await wrapper.get("#subject_id").setValue(ROLE_ID);
    await wrapper.get("#grant-form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("post", "/permissions/grants/", {}, {
      permission_key: "moderation.manage",
      subject_type: "role",
      subject_id: ROLE_ID,
    });
  });

  it("takes a role's id by hand when the server's roles are not read yet", async () => {
    apiGet.mockImplementation(async (path: string) =>
      path === "/permissions/" ? CATALOG : { channels: [], roles: [], read_at: null, refreshing: false },
    );
    const { wrapper } = await mountAdmin(ROUTES, "/admin/permissions/");
    expect(wrapper.get("#subject_id").element.tagName).toBe("INPUT");
    expect(wrapper.text()).toContain("n'ont pas encore été lus sur Discord");
  });

  it("says when a grant is refused", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x", { field: "subject_id" }));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/permissions/");
    await wrapper.get("#subject_id").setValue(ROLE_ID);
    await wrapper.get("#grant-form").trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("Permission invalide ; vérifiez les champs saisis.");
  });

  it("revokes a grant after confirmation", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/permissions/");
    await confirmDelete(wrapper, "la permission « Gérer la modération » de Modération");
    expect(apiSend).toHaveBeenCalledWith("delete", "/permissions/grants/{grantId}/", { grantId: 4 });
    expect(wrapper.text()).toContain("Permission révoquée.");
  });
});

import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import type { RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import SettingsAdminPage from "./SettingsAdminPage.vue";
import { mountAdmin } from "./testing";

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
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

const ROUTES: RouteRecordRaw[] = [
  { path: "/admin/settings/", component: SettingsAdminPage, meta: { admin: { permission: null } } },
];

const OPERATIONAL = {
  direct_permissions: false,
  role_auto_threshold: 200,
  dashboard_agenda_limit: 5,
  dashboard_open_limit: 6,
  games_per_page: 12,
  profile_refresh_batch_size: 50,
  membership_blocking_severity: 2,
  membership_infraction_window_months: 6,
  donation_url: null,
  association_text: "Une association loi 1901.",
};
const SETTINGS = {
  overrides: [
    {
      key: "POSTS_CHANNEL_ID",
      label: "ID du salon des annonces",
      group: "Salons Discord",
      env_value: "1200000000000000000",
      override: "1200000000000000001",
      effective: "1200000000000000001",
    },
    {
      key: "DISCORD_GM_ROLE_ID",
      label: "ID du rôle MJ",
      group: "Rôles Discord",
      env_value: null,
      override: null,
      effective: null,
    },
  ],
  operational: OPERATIONAL,
  limits: { discord_role_limit: 250, dashboard_limit_max: 30, games_per_page_max: 60, profile_refresh_batch_size_max: 100,
    membership_infraction_window_months_max: 36 },
  cache_targets: [
    { target: "systems", label: "Systèmes" },
    { target: "badges", label: "Badges" },
  ],
  role_count: 187,
};

beforeEach(() => {
  session.user = { id: "1", is_admin: true, permissions: [] };
  apiGet.mockResolvedValue(SETTINGS);
  apiSend.mockResolvedValue(SETTINGS);
});
afterEach(() => vi.clearAllMocks());

describe("the settings", () => {
  it("is for admins only", async () => {
    session.user = { id: "1", is_admin: false, permissions: ["permissions.manage"] };
    const { wrapper } = await mountAdmin(ROUTES, "/admin/settings/");
    expect(wrapper.get("[data-error=forbidden]").text()).toContain("n'est pas ouverte à votre compte");
    expect(apiGet).not.toHaveBeenCalled();
  });

  it("saves the operational settings", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/settings/");
    expect(wrapper.text()).toContain("187 / 250");

    await wrapper.get("#games_per_page").setValue("24");
    await wrapper.get("#direct_permissions").setValue(true);
    await wrapper.get("#operational-form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/settings/", {}, {
      operational: { ...OPERATIONAL, games_per_page: 24, direct_permissions: true },
    });
    expect(wrapper.text()).toContain("Paramètres mis à jour.");
  });

  it("saves the membership rules", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/settings/");

    await wrapper.get("#membership_blocking_severity").setValue("1");
    await wrapper.get("#membership_infraction_window_months").setValue("12");
    await wrapper.get("#operational-form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/settings/", {}, {
      operational: { ...OPERATIONAL, membership_blocking_severity: 1, membership_infraction_window_months: 12 },
    });
  });

  it("saves the donation link, and words a refused one", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/settings/");
    const url = "https://www.helloasso.com/associations/club-jdr/formulaires/1";

    await wrapper.get("#donation_url").setValue(url);
    await wrapper.get("#operational-form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("patch", "/settings/", {}, {
      operational: { ...OPERATIONAL, donation_url: url },
    });

    apiSend.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x", { field: "donation_url" }));
    await wrapper.get("#operational-form").trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("Le lien de don doit être une adresse complète");
  });

  it("saves the association's text", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/settings/");
    const field = wrapper.get("#association_text");
    expect((field.element as HTMLTextAreaElement).value).toBe(OPERATIONAL.association_text);

    await field.setValue("**Loi 1901**");
    await wrapper.get("#operational-form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("patch", "/settings/", {}, {
      operational: { ...OPERATIONAL, association_text: "**Loi 1901**" },
    });
  });

  it("words a refused value by its field, and shows what is stored", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x", { field: "games_per_page" }));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/settings/");
    await wrapper.get("#games_per_page").setValue("999");
    await wrapper.get("#operational-form").trigger("submit");
    await flushPromises();

    expect(wrapper.text()).toContain("Le nombre de cartes par page est hors limites.");
    expect((wrapper.get("#games_per_page").element as HTMLInputElement).value).toBe("12");
  });

  it("saves the overrides, a blank one going back to the environment", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/settings/");
    expect((wrapper.get("#POSTS_CHANNEL_ID").element as HTMLInputElement).value).toBe("1200000000000000001");
    expect(wrapper.text()).toContain("surchargé");

    await wrapper.get("#POSTS_CHANNEL_ID").setValue("  ");
    await wrapper.get("#DISCORD_GM_ROLE_ID").setValue(" 42 ");
    await wrapper.get("#overrides-form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/settings/", {}, {
      overrides: { POSTS_CHANNEL_ID: null, DISCORD_GM_ROLE_ID: "42" },
    });
  });

  it("words a refused Discord invite", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x", { field: "DISCORD_INVITE" }));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/settings/");
    await wrapper.get("#overrides-form").trigger("submit");
    await flushPromises();

    expect(wrapper.text()).toContain("L'invitation Discord doit être un code");
  });

  it("clears one cached surface, or all of them", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/settings/");
    const button = (text: string) => wrapper.findAll("button").find((each) => each.text() === text)!;

    await button("Badges").trigger("click");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("post", "/settings/cache/clear/", {}, { target: "badges" });
    expect(wrapper.text()).toContain("Badges : cache vidé.");

    apiSend.mockRejectedValueOnce(new ApiError(500, "INTERNAL_ERROR", "x"));
    await button("Tout vider").trigger("click");
    await flushPromises();
    expect(apiSend).toHaveBeenLastCalledWith("post", "/settings/cache/clear/", {}, { target: "all" });
    expect(wrapper.text()).toContain("Le cache n'a pas pu être vidé.");
  });
});

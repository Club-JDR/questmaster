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
  gm_role_mode: "given",
  decision_majority: "two_thirds",
  decision_min_votes: 3,
  decision_closes_early: true,
  project_reminder_hour: 10,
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
      pick: "text",
      when_empty: "les annonces des parties ne peuvent pas être postées sur Discord.",
    },
    {
      key: "DISCORD_GM_ROLE_ID",
      label: "ID du rôle MJ",
      group: "Rôles Discord",
      env_value: null,
      override: null,
      effective: null,
      pick: "role",
      when_empty: null,
    },
    {
      key: "PROJECTS_FORUM_ID",
      label: "ID du forum des projets des admins",
      group: "Salons Discord",
      env_value: null,
      override: null,
      effective: null,
      pick: "forum",
      when_empty: "aucun projet des admins ne peut être créé.",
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

// Not read yet: every Discord id is typed by hand.
const UNREAD = { channels: [], roles: [], read_at: null, refreshing: false };
const DIRECTORY = {
  channels: [
    { id: "1200000000000000000", name: "annonces-env", kind: "text", category: null },
    { id: "1200000000000000001", name: "annonces", kind: "text", category: "Parties" },
    { id: "1200000000000000002", name: "projets", kind: "forum", category: "Admins" },
  ],
  roles: [{ id: "42", name: "MJ" }],
  read_at: "2026-12-26T10:00:00+00:00",
  refreshing: false,
};
let directory: typeof UNREAD | typeof DIRECTORY = UNREAD;

beforeEach(() => {
  session.user = { id: "1", is_admin: true, permissions: [] };
  directory = UNREAD;
  apiGet.mockImplementation(async (path: string) => (path === "/discord/directory/" ? directory : SETTINGS));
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

  it("saves how members get the GM role, the votes' rules and the projects' reminder hour", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/settings/");

    await wrapper.get("#gm_role_mode").setValue("request");
    await wrapper.get("#decision_majority").setValue("simple");
    await wrapper.get("#decision_min_votes").setValue("1");
    await wrapper.get("#decision_closes_early").setValue(false);
    await wrapper.get("#project_reminder_hour").setValue("7");
    await wrapper.get("#operational-form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/settings/", {}, {
      operational: {
        ...OPERATIONAL,
        gm_role_mode: "request",
        decision_majority: "simple",
        decision_min_votes: 1,
        decision_closes_early: false,
        project_reminder_hour: 7,
      },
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
      overrides: { POSTS_CHANNEL_ID: null, DISCORD_GM_ROLE_ID: "42", PROJECTS_FORUM_ID: null },
    });
  });

  it("offers the server's channels, forums and roles by name, and says what an empty one turns off", async () => {
    directory = DIRECTORY;
    const { wrapper } = await mountAdmin(ROUTES, "/admin/settings/");
    const texts = (id: string) => wrapper.findAll(`#${id} option`).map((option) => option.text());
    expect(texts("POSTS_CHANNEL_ID")).toEqual([
      "Valeur d'environnement : #annonces-env",
      "#annonces-env",
      "#annonces",
      "Autre (saisir un ID)…",
    ]);
    expect(wrapper.findAll("#POSTS_CHANNEL_ID optgroup").map((group) => group.attributes("label"))).toEqual(["Parties"]);
    expect(texts("PROJECTS_FORUM_ID")).toEqual(["— Aucun —", "projets", "Autre (saisir un ID)…"]);
    expect(texts("DISCORD_GM_ROLE_ID")).toEqual(["— Aucun —", "@MJ", "Autre (saisir un ID)…"]);
    expect(wrapper.get("#POSTS_CHANNEL_ID_help").text()).toContain("#annonces · 1200000000000000001");
    expect(wrapper.get("#PROJECTS_FORUM_ID_help").text()).toContain("Vide : aucun projet des admins ne peut être créé.");
    expect(wrapper.get("#POSTS_CHANNEL_ID_help").text()).not.toContain("Vide");

    await wrapper.get("#PROJECTS_FORUM_ID").setValue("1200000000000000002");
    await wrapper.get("#POSTS_CHANNEL_ID").setValue("__other__");
    await wrapper.get("#POSTS_CHANNEL_ID_raw").setValue("1300000000000000000");
    await wrapper.get("#overrides-form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("patch", "/settings/", {}, {
      overrides: { POSTS_CHANNEL_ID: "1300000000000000000", DISCORD_GM_ROLE_ID: null, PROJECTS_FORUM_ID: "1200000000000000002" },
    });
  });

  it("asks Discord's names again, and waits for the scheduler's reading", async () => {
    vi.useFakeTimers();
    try {
      let reads = 0;
      apiGet.mockImplementation(async (path: string) => {
        if (path !== "/discord/directory/") return SETTINGS;
        reads += 1;
        return reads < 3 ? { ...UNREAD, refreshing: reads === 2 } : DIRECTORY;
      });
      const { wrapper } = await mountAdmin(ROUTES, "/admin/settings/");
      expect(wrapper.text()).toContain("n'ont pas encore été lus sur Discord");
      await wrapper.get("[data-discord-directory] button").trigger("click");
      await flushPromises();
      expect(apiSend).toHaveBeenCalledWith("post", "/discord/directory/refresh/", {});
      expect(wrapper.get("[data-discord-directory]").text()).toContain("Lecture des salons et des rôles");
      await vi.advanceTimersByTimeAsync(5_000);
      await flushPromises();
      expect(wrapper.get("[data-discord-directory]").text()).toContain("lus sur Discord le");
      expect(wrapper.findAll("#POSTS_CHANNEL_ID option").length).toBeGreaterThan(1);
    } finally {
      vi.useRealTimers();
    }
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

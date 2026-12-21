import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, reactive } from "vue";
import { createMemoryHistory, createRouter, RouterView, type RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import AdminShell from "../../components/admin/AdminShell.vue";
import { takePendingFlashes } from "../../flash";
import { EVENT_ACTIONS } from "../../gameDetails";
import AppLogsAdminPage from "./AppLogsAdminPage.vue";
import CategoriesAdminPage from "./CategoriesAdminPage.vue";
import CategoryFormPage from "./CategoryFormPage.vue";
import DiscordTasksAdminPage from "./DiscordTasksAdminPage.vue";
import GameEventsAdminPage from "./GameEventsAdminPage.vue";
import SpecialEventFormPage from "./SpecialEventFormPage.vue";
import SpecialEventGamesPage from "./SpecialEventGamesPage.vue";
import SystemFormPage from "./SystemFormPage.vue";
import SystemsAdminPage from "./SystemsAdminPage.vue";
import TrophiesAdminPage from "./TrophiesAdminPage.vue";
import TrophyFormPage from "./TrophyFormPage.vue";
import UserTrophiesAdminPage from "./UserTrophiesAdminPage.vue";

const apiGet = vi.fn();
const apiSend = vi.fn();
const session = reactive({
  status: "authenticated" as "loading" | "authenticated",
  user: { id: "1", is_admin: false, permissions: ["system.manage"] } as Record<string, unknown> | null,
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

// A page left mounted would refresh itself during the next tests.
enableAutoUnmount(afterEach);

const Blank = defineComponent({ render: () => h("p", "liste") });
const SYSTEM = { permission: "system.manage" };
const EVENT = { permission: "special_event.manage" };
const TROPHY = { permission: "trophy.manage" };
const CHANNEL = { permission: "channel.manage" };

const ROUTES: RouteRecordRaw[] = [
  { path: "/admin/", component: Blank, meta: { admin: "panel" } },
  { path: "/admin/systems/", component: SystemsAdminPage, meta: { admin: SYSTEM } },
  { path: "/admin/systems/new", component: SystemFormPage, meta: { admin: SYSTEM } },
  { path: "/admin/systems/:id(\\d+)/edit", component: SystemFormPage, meta: { admin: SYSTEM } },
  { path: "/admin/special-events/", component: Blank, meta: { admin: EVENT } },
  { path: "/admin/special-events/new", component: SpecialEventFormPage, meta: { admin: EVENT } },
  { path: "/admin/special-events/:id(\\d+)/edit", component: SpecialEventFormPage, meta: { admin: EVENT } },
  { path: "/admin/special-events/:id(\\d+)/games", component: SpecialEventGamesPage, meta: { admin: EVENT } },
  { path: "/admin/trophies/", component: TrophiesAdminPage, meta: { admin: TROPHY } },
  { path: "/admin/trophies/new", component: TrophyFormPage, meta: { admin: TROPHY } },
  { path: "/admin/trophies/:id(\\d+)/edit", component: TrophyFormPage, meta: { admin: TROPHY } },
  { path: "/admin/users/:id(\\d+)/trophies", component: UserTrophiesAdminPage, meta: { admin: TROPHY } },
  { path: "/admin/channels/", component: CategoriesAdminPage, meta: { admin: CHANNEL } },
  { path: "/admin/channels/new", component: CategoryFormPage, meta: { admin: CHANNEL } },
  { path: "/admin/channels/:id(\\d+)/edit", component: CategoryFormPage, meta: { admin: CHANNEL } },
  { path: "/admin/game-events/", component: GameEventsAdminPage, meta: { admin: { permission: "game_event.view" } } },
  { path: "/admin/app-logs/", component: AppLogsAdminPage, meta: { admin: { permission: "app_log.view" } } },
  {
    path: "/admin/discord/tasks/",
    component: DiscordTasksAdminPage,
    meta: { admin: { permission: "discord_task.manage" } },
  },
];

/** The app's admin rendering: the page inside the admin shell. */
const Shell = defineComponent({
  render: () => h(AdminShell, null, { default: () => h(RouterView) }),
});

async function mountAt(url: string) {
  const router = createRouter({ history: createMemoryHistory(), routes: ROUTES });
  await router.push(url);
  const wrapper = mount(Shell, { global: { plugins: [router] } });
  await flushPromises();
  return { wrapper, router };
}

const SYSTEMS = [
  { id: 1, name: "Cthulhu", icon: "/static/cthulhu.webp", icon_media_id: null },
  { id: 2, name: "Donjons & Dragons", icon: null, icon_media_id: 42 },
];
const TROPHIES = [
  { id: 1, name: "Joueur·euse de one-shot", unique: false, icon: "/static/img/trophies/oneshot.webp" },
  { id: 2, name: "Vétéran·e d'Halloween", unique: true, icon: null },
  { id: 3, name: "Conteur·euse", unique: false, icon: null },
];
// A Discord id beyond Number's safe integers: must reach the API unchanged.
const MEMBER_ID = "123456789012345678";
// Discord ids beyond Number's safe integers: must reach the API unchanged.
const CATEGORIES = [
  { id: "1150000000000000001", type: "oneshot", size: 46 },
  { id: "1150000000000000002", type: "campaign", size: 12 },
];
const CATEGORY_SETTINGS = {
  auto_threshold: 45,
  channel_limit: 50,
  name_templates: { oneshot: "🎲 ONE-SHOTS {n}", campaign: "🎲 CAMPAGNES {n} 📖" },
};
const IMAGES = [{ id: 42, original_name: "dnd.png", alt_text: "Dé à vingt faces", thumbnail_url: "https://m/dnd-320.webp" }];

beforeEach(() => {
  session.status = "authenticated";
  session.user = { id: "1", is_admin: false, permissions: ["system.manage"] };
  apiGet.mockImplementation(async (path: string, params?: { id?: number }) => {
    if (path === "/systems/") return SYSTEMS;
    if (path === "/systems/{id}/") {
      const system = SYSTEMS.find((row) => row.id === params?.id);
      if (!system) throw new ApiError(404, "NOT_FOUND", "nope");
      return { ...system, description: "Des *tentacules*", reference_url: null };
    }
    if (path === "/media/images/") return IMAGES;
    if (path === "/discord/categories/") return CATEGORIES;
    if (path === "/discord/categories/{categoryId}/") return CATEGORIES[1];
    if (path === "/discord/category-settings/") return CATEGORY_SETTINGS;
    if (path === "/trophies/") return TROPHIES;
    if (path === "/trophies/{trophyId}/") return TROPHIES[0];
    if (path === "/users/{userId}/") return { id: MEMBER_ID, name: "Alice" };
    if (path === "/users/{userId}/trophies/")
      return [
        { trophy: TROPHIES[0], quantity: 4 },
        { trophy: TROPHIES[1], quantity: 1 },
      ];
    if (path === "/special-events/{id}/")
      return { id: 7, name: "Halloween", emoji: "🎃", color: 0xff8000, active: true };
    if (path === "/special-events/{id}/games/")
      return [
        {
          id: 5,
          slug: "la-nuit",
          name: "La Nuit",
          type: "oneshot",
          status: "draft",
          date: "2026-10-31T19:00:00+00:00",
          gm: { id: "9", name: "Notsag", avatar: "/a.webp" },
        },
      ];
    throw new Error(`unexpected ${path}`);
  });
  apiSend.mockResolvedValue({});
});
afterEach(() => {
  vi.clearAllMocks();
  takePendingFlashes();
});

describe("AdminShell", () => {
  it("shows the page and the sections the user may open", async () => {
    const { wrapper } = await mountAt("/admin/systems/");
    const nav = wrapper.get("nav[aria-label=Administration]");
    expect(nav.findAll("a").map((link) => link.text())).toEqual(["Tableau de bord", "Systèmes"]);
    expect(nav.get('[aria-current="page"]').text()).toBe("Systèmes");
    expect(wrapper.text()).toContain("Donjons & Dragons");
  });

  it("refuses a section without its capability, without calling the API", async () => {
    session.user = { id: "1", is_admin: false, permissions: ["vtt.manage"] };
    const { wrapper } = await mountAt("/admin/systems/");
    expect(wrapper.get("[data-error=forbidden]").text()).toContain("n'est pas ouverte à votre compte");
    expect(wrapper.find("table").exists()).toBe(false);
    expect(apiGet).not.toHaveBeenCalled();
  });

  it("waits for the session before deciding", async () => {
    session.status = "loading";
    session.user = null;
    const { wrapper } = await mountAt("/admin/");
    expect(wrapper.get("[role=status]").text()).toBe("Chargement…");
  });
});

describe("SystemsAdminPage", () => {
  it("filters the list by the search in the URL", async () => {
    const { wrapper } = await mountAt("/admin/systems/?q=donjons");
    const rows = wrapper.findAll("tbody tr");
    expect(rows).toHaveLength(1);
    expect(rows[0]!.text()).toContain("Donjons & Dragons");
  });

  it("deletes after confirmation, and says why a used system cannot be deleted", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(409, "RESOURCE_IN_USE", "x"));
    const { wrapper } = await mountAt("/admin/systems/");

    await wrapper.get('button[aria-label="Supprimer Cthulhu"]').trigger("click");
    const confirm = wrapper.findAll("dialog button").find((button) => button.text() === "Supprimer")!;
    await confirm.trigger("click");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("delete", "/systems/{id}/", { id: 1 });
    expect(wrapper.get("[aria-live=polite]").text()).toContain("utilisé par des annonces");
  });
});

describe("SystemFormPage", () => {
  it("edits a system and goes back to the list with a message", async () => {
    const { wrapper, router } = await mountAt("/admin/systems/2/edit");
    expect((wrapper.get("#name").element as HTMLInputElement).value).toBe("Donjons & Dragons");
    expect((wrapper.get("#icon_media_id").element as HTMLSelectElement).value).toBe("42");
    expect(wrapper.get("img").attributes("src")).toBe("https://m/dnd-320.webp");

    await wrapper.get("#name").setValue("  D&D 5e ");
    await wrapper.get("#icon_media_id").setValue("");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/systems/{id}/", { id: 2 }, {
      name: "D&D 5e",
      icon: null,
      icon_media_id: null,
      description: "Des *tentacules*",
      reference_url: null,
    });
    expect(router.currentRoute.value.path).toBe("/admin/systems/");
    expect(takePendingFlashes()).toEqual([{ category: "success", message: "Système mis à jour." }]);
  });

  it("creates a system, staying on the form when the name is taken", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x", { field: "name" }));
    const { wrapper, router } = await mountAt("/admin/systems/new");

    await wrapper.get("#name").setValue("Cthulhu");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/systems/", {}, expect.objectContaining({ name: "Cthulhu" }));
    expect(router.currentRoute.value.path).toBe("/admin/systems/new");
    expect(wrapper.get("[aria-live=polite]").text()).toContain("Ce nom de système existe déjà.");
  });

  it("fills a system from the task asking for it, then tells that task", async () => {
    const asked = { asked_system: { name: "Mausritter", reference_url: "https://exemple.org/m" } };
    const served = apiGet.getMockImplementation()!;
    apiGet.mockImplementation((path: string, params?: object) =>
      path === "/todos/{todoId}/"
        ? Promise.resolve(asked)
        : path === "/todos/{todoId}/pictures/"
          ? Promise.resolve([1, 2].map((id) => ({ id, name: `${id}.png`, preview: "data:image/webp;base64,AA==" })))
          : served(path, params),
    );
    apiSend
      .mockResolvedValueOnce({ media_id: 5 })
      .mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x", { field: "name" }))
      .mockResolvedValueOnce({ id: 12 })
      .mockRejectedValueOnce(new ApiError(409, "TODO_DONE", "x"));
    const { wrapper, router } = await mountAt("/admin/systems/new?tache=7");
    expect(wrapper.get<HTMLInputElement>("#name").element.value).toBe("Mausritter");
    expect(wrapper.get<HTMLInputElement>("#reference_url").element.value).toBe("https://exemple.org/m");
    const choices = wrapper.findAll<HTMLInputElement>('input[name="picture"]');
    expect(choices.map((choice) => choice.element.checked)).toEqual([true, false, false]);
    expect(wrapper.find("#icon_media_id").exists()).toBe(false);
    await choices[2]!.setValue();
    expect(wrapper.find("#icon_media_id").exists()).toBe(true);
    await choices[1]!.setValue();

    // Refused then accepted: the picture joins the media library once.
    for (let sent = 0; sent < 2; sent++) {
      await wrapper.get("form").trigger("submit");
      await flushPromises();
    }
    expect(apiSend.mock.calls.filter(([, path]) => path.includes("pictures"))).toEqual([
      ["post", "/todos/{todoId}/pictures/{pictureId}/media/", { todoId: 7, pictureId: 2 }],
    ]);
    expect(apiSend).toHaveBeenCalledWith("post", "/systems/", {}, expect.objectContaining({ icon_media_id: 5 }));
    expect(apiSend).toHaveBeenLastCalledWith("post", "/todos/{todoId}/system/", { todoId: 7 }, { system_id: 12 });
    expect(router.currentRoute.value.fullPath).toBe("/admin/todo/?tache=7");
  });

  it("says when the system does not exist", async () => {
    const { wrapper } = await mountAt("/admin/systems/99/edit");
    expect(wrapper.get("[data-error=not-found] h2").text()).toBe("Système introuvable");
    expect(wrapper.find("form").exists()).toBe(false);
  });
});

describe("special events", () => {
  it("edits the colour as #rrggbb and saves it as an integer", async () => {
    session.user = { id: "1", is_admin: false, permissions: ["special_event.manage"] };
    const { wrapper } = await mountAt("/admin/special-events/7/edit");
    expect((wrapper.get("#color").element as HTMLInputElement).value).toBe("#ff8000");

    await wrapper.get("#color").setValue("#00ff00");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/special-events/{id}/", { id: 7 }, {
      name: "Halloween",
      emoji: "🎃",
      color: 0x00ff00,
      active: true,
    });
  });

  it("lists an event's games, drafts included; admin-only links for admins only", async () => {
    session.user = { id: "1", is_admin: false, permissions: ["special_event.manage"] };
    const { wrapper } = await mountAt("/admin/special-events/7/games");
    expect(wrapper.get("h1").text()).toBe("Annonces de 🎃 Halloween");
    const row = wrapper.get("tbody tr");
    expect(row.text()).toContain("La Nuit");
    expect(row.text()).toContain("2026-10-31 20:00");
    expect(row.find('a[href="/admin/games/5/edit"]').exists()).toBe(false);
    expect(row.find('a[href="/admin/users/9/games"]').exists()).toBe(false);
  });
});

async function confirmDelete(wrapper: Awaited<ReturnType<typeof mountAt>>["wrapper"], name: string) {
  await wrapper.get(`button[aria-label="Supprimer ${name}"]`).trigger("click");
  const dialog = wrapper.findAll("dialog").find((each) => each.text().includes(`Supprimer ${name}`))!;
  await dialog
    .findAll("button")
    .find((button) => button.text() === "Supprimer")!
    .trigger("click");
  await flushPromises();
}

describe("badges", () => {
  beforeEach(() => {
    session.user = { id: "1", is_admin: false, permissions: ["trophy.manage"] };
  });

  it("lists badges and says why a held one cannot be deleted", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(409, "RESOURCE_IN_USE", "x"));
    const { wrapper } = await mountAt("/admin/trophies/");
    const rows = wrapper.findAll("tbody tr");
    expect(rows).toHaveLength(3);
    expect(rows[1]!.text()).toContain("Unique");

    await confirmDelete(wrapper, TROPHIES[0]!.name);

    expect(apiSend).toHaveBeenCalledWith("delete", "/trophies/{trophyId}/", { trophyId: 1 });
    expect(wrapper.get("[aria-live=polite]").text()).toContain("Des membres possèdent ce badge");
  });

  it("edits a badge, an empty icon saved as null", async () => {
    const { wrapper, router } = await mountAt("/admin/trophies/1/edit");
    expect((wrapper.get("#name").element as HTMLInputElement).value).toBe(TROPHIES[0]!.name);
    await wrapper.get("#icon").setValue("  ");
    await wrapper.get("#unique").setValue(true);
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("patch", "/trophies/{trophyId}/", { trophyId: 1 }, {
      name: TROPHIES[0]!.name,
      icon: null,
      unique: true,
    });
    expect(router.currentRoute.value.path).toBe("/admin/trophies/");
    expect(takePendingFlashes()).toEqual([{ category: "success", message: "Badge mis à jour." }]);
  });

  it("stays on the form when the name is taken", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x", { field: "name" }));
    const { wrapper, router } = await mountAt("/admin/trophies/new");
    await wrapper.get("#name").setValue("Conteur·euse");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith("post", "/trophies/", {}, { name: "Conteur·euse", icon: null, unique: false });
    expect(router.currentRoute.value.path).toBe("/admin/trophies/new");
    expect(wrapper.get("[aria-live=polite]").text()).toContain("Ce nom de badge existe déjà.");
  });
});

describe("Discord categories", () => {
  beforeEach(() => {
    session.user = { id: "1", is_admin: false, permissions: ["channel.manage"] };
  });

  it("flags a category at the threshold, and searches by type", async () => {
    const { wrapper } = await mountAt("/admin/channels/");
    const rows = wrapper.findAll("tbody tr");
    expect(rows.map((row) => row.text().includes("Presque pleine"))).toEqual([true, false]);
    expect(rows[1]!.text()).toContain("Campagne");

    const searched = await mountAt("/admin/channels/?q=campagne");
    expect(searched.wrapper.findAll("tbody tr")).toHaveLength(1);
  });

  it("recounts on Discord and says how many were corrected, or that it failed", async () => {
    apiSend.mockResolvedValueOnce({ corrections: [{ id: CATEGORIES[0]!.id, old: 46, new: 44 }] });
    apiSend.mockRejectedValueOnce(new ApiError(502, "DISCORD_API_ERROR", "x"));
    const { wrapper } = await mountAt("/admin/channels/");
    const recount = wrapper.findAll("button").find((button) => button.text() === "Recompter les salons")!;

    await recount.trigger("click");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("post", "/discord/categories/reconcile/", {});
    expect(wrapper.text()).toContain("1 catégorie(s) corrigée(s).");

    await recount.trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("La synchronisation avec Discord a échoué.");
  });

  it("stops tracking a category after confirmation", async () => {
    const { wrapper } = await mountAt("/admin/channels/");
    await confirmDelete(wrapper, `la catégorie ${CATEGORIES[1]!.id}`);
    expect(apiSend).toHaveBeenCalledWith("delete", "/discord/categories/{categoryId}/", {
      categoryId: CATEGORIES[1]!.id,
    });
    expect(wrapper.text()).toContain("Catégorie supprimée.");
  });

  it("saves the settings, and words a refused template", async () => {
    apiSend.mockResolvedValueOnce({ ...CATEGORY_SETTINGS, auto_threshold: 40 });
    apiSend.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x", { field: "campaign" }));
    const { wrapper } = await mountAt("/admin/channels/");
    expect((wrapper.get("#template_campaign").element as HTMLInputElement).value).toBe("🎲 CAMPAGNES {n} 📖");

    await wrapper.get("#auto_threshold").setValue("40");
    await wrapper.get("#category-settings-form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("patch", "/discord/category-settings/", {}, {
      auto_threshold: 40,
      name_templates: CATEGORY_SETTINGS.name_templates,
    });
    expect(wrapper.text()).toContain("Paramètres des catégories mis à jour.");
    // At 40, the second category (12) is still fine, the first (46) still almost full.
    expect(wrapper.findAll("tbody tr")[0]!.text()).toContain("Presque pleine");

    await wrapper.get("#template_campaign").setValue("Sans numéro");
    await wrapper.get("#category-settings-form").trigger("submit");
    await flushPromises();
    expect(wrapper.text()).toContain("Le modèle de nom (Campagne) ne peut pas être vide");
  });

  it("corrects a category, its Discord id kept as a string", async () => {
    const { wrapper, router } = await mountAt(`/admin/channels/${CATEGORIES[1]!.id}/edit`);
    expect(apiGet).toHaveBeenCalledWith("/discord/categories/{categoryId}/", { categoryId: CATEGORIES[1]!.id });
    expect((wrapper.get("#id").element as HTMLInputElement).value).toBe(CATEGORIES[1]!.id);

    await wrapper.get("#size").setValue("13");
    await wrapper.get("form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith(
      "patch",
      "/discord/categories/{categoryId}/",
      { categoryId: CATEGORIES[1]!.id },
      { type: "campaign", size: 13 },
    );
    expect(router.currentRoute.value.path).toBe("/admin/channels/");
    expect(takePendingFlashes()).toEqual([{ category: "success", message: "Catégorie mise à jour." }]);
  });

  it("creates a category on Discord, and says when Discord refuses", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(502, "DISCORD_API_ERROR", "x"));
    const { wrapper, router } = await mountAt("/admin/channels/new");
    expect(wrapper.find("#size").exists()).toBe(false);
    const submit = wrapper.get('button[type="submit"]');
    expect(submit.text()).toBe("Créer la catégorie Discord");

    await wrapper.get("#type").setValue("campaign");
    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("post", "/discord/categories/", {}, { type: "campaign" });
    expect(router.currentRoute.value.path).toBe("/admin/channels/new");
    expect(wrapper.text()).toContain("La création de la catégorie Discord a échoué.");

    await wrapper.get("form").trigger("submit");
    await flushPromises();
    expect(router.currentRoute.value.path).toBe("/admin/channels/");
    expect(takePendingFlashes()).toEqual([{ category: "success", message: "Catégorie Discord créée." }]);
  });
});

describe("a user's badges", () => {
  beforeEach(() => {
    session.user = { id: "1", is_admin: false, permissions: ["trophy.manage"] };
  });

  it("offers only the badges the user does not hold, and awards one", async () => {
    const { wrapper } = await mountAt(`/admin/users/${MEMBER_ID}/trophies`);
    expect(wrapper.get("h1").text()).toBe("Badges de Alice");
    expect(wrapper.findAll("#trophy_id option").map((option) => option.text())).toEqual(["Conteur·euse"]);

    await wrapper.get("#quantity").setValue("2");
    await wrapper.get("section form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith(
      "put",
      "/users/{userId}/trophies/{trophyId}/",
      { userId: MEMBER_ID, trophyId: 3 },
      { quantity: 2 },
    );
    expect(wrapper.get("[aria-live=polite]").text()).toContain("Badge attribué.");
  });

  it("sets a cumulative badge's quantity; a unique one has no quantity field", async () => {
    const { wrapper } = await mountAt(`/admin/users/${MEMBER_ID}/trophies`);
    expect(wrapper.find("#quantity-2").exists()).toBe(false);

    await wrapper.get("#quantity-1").setValue("6");
    await wrapper.get("#ut-1").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith(
      "put",
      "/users/{userId}/trophies/{trophyId}/",
      { userId: MEMBER_ID, trophyId: 1 },
      { quantity: 6 },
    );
  });

  it("takes a badge away after confirmation", async () => {
    const { wrapper } = await mountAt(`/admin/users/${MEMBER_ID}/trophies`);
    expect(wrapper.get("dialog").text()).toContain("Retirer ce badge à l'utilisateur ?");
    await confirmDelete(wrapper, TROPHIES[1]!.name);

    expect(apiSend).toHaveBeenCalledWith("delete", "/users/{userId}/trophies/{trophyId}/", {
      userId: MEMBER_ID,
      trophyId: 2,
    });
    expect(wrapper.get("[aria-live=polite]").text()).toContain("Badge retiré.");
  });

  it("says when the user does not exist", async () => {
    apiGet.mockRejectedValueOnce(new ApiError(404, "NOT_FOUND", "nope"));
    const { wrapper } = await mountAt("/admin/users/42/trophies");
    expect(wrapper.get("[data-error=not-found] h2").text()).toBe("Utilisateur introuvable");
    expect(wrapper.find("table").exists()).toBe(false);
  });
});

describe("the games' audit trail", () => {
  const EVENTS = {
    items: [
      {
        id: 9051,
        timestamp: "2026-11-14T08:12:44+00:00",
        action: "register",
        game_id: 412,
        description: "Inscription de Jadow.",
        user_id: "7",
        user: { id: "7", name: "Jadow", avatar: "/a.webp" },
        game: { id: 412, slug: "la-nuit", name: "La Nuit" },
      },
      {
        id: 9050,
        timestamp: "2026-11-13T20:00:00+00:00",
        action: "alert",
        game_id: 412,
        description: null,
        user_id: null,
        user: null,
        game: { id: 412, slug: "la-nuit", name: "La Nuit" },
      },
    ],
    total: 60,
    page: 2,
    per_page: 25,
    pages: 3,
  };

  beforeEach(() => {
    session.user = { id: "1", is_admin: false, permissions: ["game_event.view"] };
    apiGet.mockResolvedValue(EVENTS);
  });

  it("asks the API for the page and the search of the URL, and shows Paris time", async () => {
    const { wrapper } = await mountAt("/admin/game-events/?q=nuit&page=2");
    expect(apiGet).toHaveBeenCalledWith("/game-events/", {}, { page: 2, per_page: 25, search: "nuit" });
    const rows = wrapper.findAll("tbody tr");
    expect(rows[0]!.text()).toContain("2026-11-14 09:12");
    expect(rows[0]!.text()).toContain("Jadow");
    expect(rows[0]!.get("a").attributes("href")).toBe("/annonces/la-nuit/");
    expect(rows[1]!.text()).toContain("—");
    expect(wrapper.get(`nav[aria-label="Pages de l'audit"]`).text()).toContain("60 résultats — page 2/3");
  });

  it("reloads when the search changes", async () => {
    const { wrapper, router } = await mountAt("/admin/game-events/");
    expect(apiGet).toHaveBeenLastCalledWith("/game-events/", {}, { page: 1, per_page: 25 });
    await router.push("/admin/game-events/?q=alert");
    await flushPromises();
    expect(apiGet).toHaveBeenLastCalledWith("/game-events/", {}, { page: 1, per_page: 25, search: "alert" });
    expect(wrapper.find("table").exists()).toBe(true);
  });
});

describe("the application logs", () => {
  const LOG = {
    id: 88231,
    timestamp: "2026-07-03T12:30:07+00:00",
    level: "ERROR",
    level_no: 40,
    logger: "core.services.discord_outbox",
    message: "Discord task 5120 failed\nTraceback (most recent call last):\n  boom",
    trace_id: "0b6f",
    user_id: "999",
    username: "admin_bob",
    endpoint: null,
    impersonator_id: "1",
    impersonator_username: "notsag",
    module: "discord_outbox",
    func: "drain",
    line: 431,
  };

  beforeEach(() => {
    session.user = { id: "1", is_admin: false, permissions: ["app_log.view"] };
    apiGet.mockResolvedValue({ items: [LOG], total: 1, page: 1, per_page: 25, pages: 1 });
  });

  it("sends the URL's filters to the API, the dates typed in Paris time as instants", async () => {
    await mountAt("/admin/app-logs/?start=2026-07-03T14:30&level=WARNING&logger=services&q=boom&page=2");
    expect(apiGet).toHaveBeenCalledWith("/app-logs/", {}, {
      page: 2,
      per_page: 25,
      start: "2026-07-03T12:30:00.000Z",
      level: "WARNING",
      logger: "services",
      search: "boom",
    });
  });

  it("drops a malformed date or an unknown level instead of failing", async () => {
    await mountAt("/admin/app-logs/?start=hier&level=LOUD");
    expect(apiGet).toHaveBeenCalledWith("/app-logs/", {}, { page: 1, per_page: 25 });
  });

  it("puts the form's filters in the URL, and resets them", async () => {
    const { wrapper, router } = await mountAt("/admin/app-logs/");
    await wrapper.get("#log-search").setValue("  niveau:error boom après:2026-07-03 ");
    await wrapper.get('form[role="search"]').trigger("submit");
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({ level: "ERROR", q: "boom", start: "2026-07-03T00:00" });
    expect(apiGet).toHaveBeenLastCalledWith("/app-logs/", {}, {
      page: 1,
      per_page: 25,
      start: "2026-07-02T22:00:00.000Z",
      level: "ERROR",
      search: "boom",
    });
    expect((wrapper.get("#log-search").element as HTMLInputElement).value).toBe("niveau:error après:2026-07-03 boom");

    await wrapper.findAll("button").find((button) => button.text() === "Réinitialiser")!.trigger("click");
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({});
    expect((wrapper.get("#log-search").element as HTMLInputElement).value).toBe("");
  });

  it("shows the first line, who acted (and through whom), and the details on demand", async () => {
    const { wrapper } = await mountAt("/admin/app-logs/");
    const row = wrapper.get("tbody tr");
    expect(row.text()).toContain("2026-07-03 14:30:07");
    expect(row.text()).toContain("Discord task 5120 failed");
    expect(row.text()).not.toContain("Traceback");
    expect(row.text()).toContain("admin_bob (999)");
    expect(row.text()).toContain("via notsag");

    await row.get('button[aria-label="Voir les détails du journal 88231"]').trigger("click");
    const dialog = wrapper.get("dialog");
    expect(dialog.text()).toContain("Journal #88231");
    expect(dialog.text()).toContain("discord_outbox.drain:431");
    expect(dialog.get("pre").text()).toContain("Traceback (most recent call last):");
  });
});

describe("the Discord tasks", () => {
  const TASK = {
    id: 5120,
    task_type: "game_embed",
    payload: { embed_type: "register", user_id: "234567890123456789" },
    game_id: 412,
    status: "failed",
    attempts: 8,
    next_attempt_at: "2026-11-14T08:12:44+00:00",
    last_error: "DiscordAPIError: [403] Missing Permissions",
    created_at: "2026-11-14T08:00:00+00:00",
    completed_at: "2026-11-14T08:30:00+00:00",
    game: { id: 412, slug: "la-nuit", name: "La Nuit" },
  };
  const DONE = { ...TASK, id: 5121, status: "done", last_error: null, game: null, game_id: null };

  beforeEach(() => {
    session.user = { id: "1", is_admin: false, permissions: ["discord_task.manage"] };
    apiGet.mockImplementation(async (path: string) => {
      if (path === "/discord/tasks/counts/") return { pending: 2, failed: 1, done: 30, cancelled: 0 };
      return { items: [TASK, DONE], total: 2, page: 1, per_page: 25, pages: 1 };
    });
  });

  it("filters by the URL's status, with each status' count", async () => {
    const { wrapper } = await mountAt("/admin/discord/tasks/?status=failed");
    expect(apiGet).toHaveBeenCalledWith("/discord/tasks/", {}, { page: 1, per_page: 25, status: "failed" });
    expect((wrapper.get("#task-search").element as HTMLInputElement).value).toBe("statut:echec");
    const quick = wrapper.get('[aria-label="Requêtes rapides"]');
    expect(quick.text()).toContain("Échec (1)");
    expect(quick.text()).toContain("Terminée (30)");
    const row = wrapper.findAll("tbody tr")[0]!;
    expect(row.text()).toContain("Message (inscription)");
    expect(row.text()).toContain("234567890123456789");
    expect(row.get("a").attributes("href")).toBe("/annonces/la-nuit/");
  });

  it("ignores an unknown status", async () => {
    await mountAt("/admin/discord/tasks/?status=bogus");
    expect(apiGet).toHaveBeenCalledWith("/discord/tasks/", {}, { page: 1, per_page: 25 });
  });

  it("offers retry unless done, and cancel only when pending or failed", async () => {
    const { wrapper } = await mountAt("/admin/discord/tasks/");
    expect(wrapper.find('button[aria-label="Réessayer la tâche 5120"]').exists()).toBe(true);
    expect(wrapper.find('button[aria-label="Abandonner la tâche 5120"]').exists()).toBe(true);
    expect(wrapper.find('button[aria-label="Réessayer la tâche 5121"]').exists()).toBe(false);
    expect(wrapper.find('button[aria-label="Abandonner la tâche 5121"]').exists()).toBe(false);
  });

  it("retries a task and reloads the list and the counts", async () => {
    const { wrapper } = await mountAt("/admin/discord/tasks/");
    apiGet.mockClear();
    await wrapper.get('button[aria-label="Réessayer la tâche 5120"]').trigger("click");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("post", "/discord/tasks/{taskId}/retry/", { taskId: 5120 });
    expect(wrapper.get("[aria-live=polite]").text()).toContain("Tâche remise en file");
    expect(apiGet.mock.calls.map((call) => call[0]).sort()).toEqual(["/discord/tasks/", "/discord/tasks/counts/"]);
  });

  it("cancels after confirmation, and says why a finished task cannot be", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x"));
    const { wrapper } = await mountAt("/admin/discord/tasks/");
    await wrapper.get('button[aria-label="Abandonner la tâche 5120"]').trigger("click");
    const dialog = wrapper.get("dialog");
    expect(dialog.text()).toContain("Discord ne sera pas mis à jour.");
    await dialog.findAll("button").find((button) => button.text() === "Abandonner")!.trigger("click");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("post", "/discord/tasks/{taskId}/cancel/", { taskId: 5120 });
    expect(wrapper.get("[aria-live=polite]").text()).toContain("Seule une tâche en attente ou en échec");
  });
});

describe("background refresh", () => {
  let logs: Record<string, unknown>[];
  let failed: number;
  const log = (id: number) => ({ id, timestamp: "2026-07-03T12:30:00+00:00", level: "INFO", logger: "core", message: `ligne ${id}` });
  const calls = (path: string) => apiGet.mock.calls.filter(([called]) => called === path).length;

  beforeEach(() => {
    vi.useFakeTimers();
    session.user = { id: "1", is_admin: true, permissions: [] };
    logs = [log(1)];
    failed = 1;
    localStorage.clear();
    apiGet.mockImplementation(async (path: string) => {
      if (path === "/app-logs/") return { items: logs, total: logs.length, page: 1, pages: 2, per_page: 25 };
      if (path === "/discord/tasks/") return { items: [], total: 0, page: 1, pages: 1, per_page: 25 };
      if (path === "/discord/tasks/counts/") return { pending: 0, failed, done: 0, cancelled: 0 };
      throw new Error(`unexpected ${path}`);
    });
  });
  afterEach(() => vi.useRealTimers());

  it("shows new logs, until the admin stops it", async () => {
    const { wrapper } = await mountAt("/admin/app-logs/");
    logs = [log(2), log(1)];
    await vi.advanceTimersByTimeAsync(15_000);
    expect(wrapper.text()).toContain("ligne 2");

    await wrapper.get('[role="switch"]').trigger("click");
    expect(wrapper.get('[role="switch"]').attributes("aria-checked")).toBe("false");
    const before = calls("/app-logs/");
    await vi.advanceTimersByTimeAsync(60_000);
    expect(calls("/app-logs/")).toBe(before);
  });

  it("leaves further pages still", async () => {
    const { wrapper } = await mountAt("/admin/app-logs/?page=2");
    expect(wrapper.find('[role="switch"]').exists()).toBe(false);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(calls("/app-logs/")).toBe(1);
  });

  it("refreshes the tasks and their counts, and announces new failures only", async () => {
    const { wrapper } = await mountAt("/admin/discord/tasks/");
    const announced = () => wrapper.findAll("[role=status]").map((each) => each.text()).join("");
    await vi.advanceTimersByTimeAsync(10_000);
    expect(calls("/discord/tasks/")).toBe(2);
    expect(announced()).toBe("");
    failed = 3;
    await vi.advanceTimersByTimeAsync(10_000);
    expect(announced()).toBe("3 tâche(s) en échec.");
  });
});

describe("the reference lists' filters", () => {
  it("finds the systems without a description or a link", async () => {
    apiGet.mockImplementation(async (path: string) => {
      if (path === "/systems/")
        return [
          { ...SYSTEMS[0], description: "Des tentacules", reference_url: "" },
          { ...SYSTEMS[1], description: "  ", reference_url: "https://www.legrog.org/" },
        ];
      throw new Error(`unexpected ${path}`);
    });
    const names = async (url: string) => {
      const shown = (await mountAt(url)).wrapper.get("tbody").text();
      return SYSTEMS.map((system) => system.name).filter((name) => shown.includes(name));
    };
    expect(await names("/admin/systems/?q=description:non")).toEqual(["Donjons & Dragons"]);
    expect(await names("/admin/systems/?q=lien:non")).toEqual(["Cthulhu"]);
    expect(await names("/admin/systems/?q=description:non lien:non")).toEqual([]);
  });

  it("finds the cumulative or unillustrated badges", async () => {
    session.user = { id: "1", is_admin: false, permissions: ["trophy.manage"] };
    const ids = async (url: string) =>
      (await mountAt(url)).wrapper.findAll("tbody tr").map((row) => row.find("td").text());
    expect(await ids("/admin/trophies/?q=cumulable:oui")).toEqual(["1", "3"]);
    expect(await ids("/admin/trophies/?q=illustration:non")).toEqual(["2", "3"]);
    expect(await ids("/admin/trophies/?q=cumulable:oui illustration:non")).toEqual(["3"]);
  });

  it("filters the categories by type", async () => {
    session.user = { id: "1", is_admin: false, permissions: ["channel.manage"] };
    const { wrapper } = await mountAt("/admin/channels/?q=type:one-shot");
    const rows = wrapper.findAll("tbody tr");
    expect(rows).toHaveLength(1);
    expect(rows[0]!.text()).toContain("One-shot");
  });
});

describe("the audit trail's filters", () => {
  beforeEach(() => {
    session.user = { id: "1", is_admin: false, permissions: ["game_event.view"] };
    apiGet.mockResolvedValue({ items: [], total: 0, page: 1, per_page: 25, pages: 1 });
  });

  it("sends the action, the user, the game and the period", async () => {
    await mountAt("/admin/game-events/?q=action:inscription,alerte utilisateur:jadow annonce:nuit après:2026-07-03 boom");
    expect(apiGet).toHaveBeenCalledWith(
      "/game-events/",
      {},
      {
        page: 1,
        per_page: 25,
        search: "boom",
        action: ["register", "alert"],
        user: "jadow",
        game: "nuit",
        start: "2026-07-02T22:00:00.000Z",
      },
    );
  });

  it("excludes an action by sending the others", async () => {
    await mountAt("/admin/game-events/?q=-action:alerte");
    const query = apiGet.mock.calls[0]![2] as { action: string[] };
    expect(query.action).toHaveLength(Object.keys(EVENT_ACTIONS).length - 1);
    expect(query.action).not.toContain("alert");
  });
});

describe("the Discord tasks' filters", () => {
  beforeEach(() => {
    session.user = { id: "1", is_admin: false, permissions: ["discord_task.manage"] };
    apiGet.mockImplementation(async (path: string) => {
      if (path === "/discord/tasks/counts/") return { pending: 0, failed: 1, done: 0, cancelled: 0 };
      return { items: [], total: 0, page: 1, per_page: 25, pages: 1 };
    });
  });

  it("reads the attempts and the creation days of the URL", async () => {
    const { wrapper } = await mountAt("/admin/discord/tasks/?status=failed&attempts=%3E3&after=2026-07-03");
    expect(apiGet).toHaveBeenCalledWith(
      "/discord/tasks/",
      {},
      { page: 1, per_page: 25, status: "failed", start: "2026-07-02T22:00:00.000Z", min_attempts: 4 },
    );
    expect((wrapper.get("#task-search").element as HTMLInputElement).value).toBe(
      "statut:echec tentatives:>3 après:2026-07-03",
    );
  });

  it("puts a search in the URL", async () => {
    const { wrapper, router } = await mountAt("/admin/discord/tasks/");
    await wrapper.get("#task-search").setValue("tentatives:<=2 avant:2026-07-04");
    await wrapper.get("form[role=search]").trigger("submit");
    await flushPromises();
    expect(router.currentRoute.value.query).toEqual({ attempts: "<=2", before: "2026-07-04" });
    expect(apiGet).toHaveBeenLastCalledWith(
      "/discord/tasks/",
      {},
      { page: 1, per_page: 25, end: "2026-07-04T21:59:59.000Z", max_attempts: 2 },
    );
  });
});

import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, reactive } from "vue";
import { createMemoryHistory, createRouter, RouterView, type RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import AdminShell from "../../components/admin/AdminShell.vue";
import { takePendingFlashes } from "../../flash";
import SpecialEventFormPage from "./SpecialEventFormPage.vue";
import SpecialEventGamesPage from "./SpecialEventGamesPage.vue";
import SystemFormPage from "./SystemFormPage.vue";
import SystemsAdminPage from "./SystemsAdminPage.vue";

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
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

const Blank = defineComponent({ render: () => h("p", "liste") });
const SYSTEM = { permission: "system.manage" };
const EVENT = { permission: "special_event.manage" };

const ROUTES: RouteRecordRaw[] = [
  { path: "/admin/", component: Blank, meta: { admin: "panel" } },
  { path: "/admin/systems/", component: SystemsAdminPage, meta: { admin: SYSTEM } },
  { path: "/admin/systems/new", component: SystemFormPage, meta: { admin: SYSTEM } },
  { path: "/admin/systems/:id(\\d+)/edit", component: SystemFormPage, meta: { admin: SYSTEM } },
  { path: "/admin/special-events/", component: Blank, meta: { admin: EVENT } },
  { path: "/admin/special-events/new", component: SpecialEventFormPage, meta: { admin: EVENT } },
  { path: "/admin/special-events/:id(\\d+)/edit", component: SpecialEventFormPage, meta: { admin: EVENT } },
  { path: "/admin/special-events/:id(\\d+)/games", component: SpecialEventGamesPage, meta: { admin: EVENT } },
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
    expect(wrapper.get("[role=alert]").text()).toContain("n'est pas ouverte à votre compte");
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

  it("says when the system does not exist", async () => {
    const { wrapper } = await mountAt("/admin/systems/99/edit");
    expect(wrapper.text()).toContain("Système introuvable.");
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

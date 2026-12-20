import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { reactive } from "vue";
import type { RouteRecordRaw } from "vue-router";

import { ApiError } from "@shared/api/client";

import { takePendingFlashes } from "../../flash";
import AdminGameFormPage from "./AdminGameFormPage.vue";
import GamesAdminPage from "./GamesAdminPage.vue";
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
vi.mock("@shared/composables/useSession", () => ({
  useSession: () => ({ session, ready: Promise.resolve() }),
}));

const ADMIN = { permission: null };
const ROUTES: RouteRecordRaw[] = [
  { path: "/admin/games/", component: GamesAdminPage, meta: { admin: ADMIN } },
  { path: "/admin/games/:id(\\d+)/edit", component: AdminGameFormPage, meta: { admin: ADMIN } },
];

// Discord ids beyond Number's safe integers: must reach the API unchanged.
const GM = { id: "234567890123456789", name: "Notsag", username: "notsag", avatar: "/n.webp" };
const PLAYER = { id: "345678901234567890", name: "Alice", avatar: "/a.webp" };
const VIEWER = { id: "456789012345678901", name: "Bob", avatar: "/b.webp" };
const GAME = {
  id: 5,
  slug: "la-nuit",
  name: "La Nuit",
  type: "oneshot",
  status: "archived",
  length: "1 session",
  gm_id: GM.id,
  gm: GM,
  system_id: 3,
  vtt_id: null,
  special_event_id: null,
  description: "Une nuit.",
  restriction: "16+",
  restriction_tags: "gore",
  party_size: 4,
  party_selection: false,
  open_to_viewers: true,
  xp: "all",
  // 19:00 UTC is 20:00 in Paris (winter).
  date: "2026-10-31T19:00:00+00:00",
  session_length: 3.5,
  frequency: null,
  characters: "pregen",
  classification: { action: 2, investigation: 1, interaction: 0, horror: 2 },
  ambience: ["serious"],
  complement: null,
  img: null,
  channel: "1160000000000000000",
  msg_id: null,
  role: null,
  trophies_awarded: false,
  paused_at: null as string | null,
  last_session_at: null as string | null,
  players: [PLAYER],
  viewers: [VIEWER],
};

beforeEach(() => {
  apiGet.mockImplementation(async (path: string) => {
    if (path === "/admin/games/") return { items: [GAME], page: 1, pages: 1, total: 1, per_page: 25 };
    if (path === "/admin/games/{gameId}/") return GAME;
    if (path === "/systems/") return [{ id: 3, name: "Cthulhu" }];
    if (path === "/vtts/") return [{ id: 1, name: "Foundry" }];
    if (path === "/special-events/") return [{ id: 7, name: "Halloween" }];
    if (path === "/users/search/") return [];
    throw new Error(`unexpected ${path}`);
  });
  apiSend.mockResolvedValue(GAME);
});
afterEach(() => {
  vi.clearAllMocks();
  takePendingFlashes();
});

describe("the games list", () => {
  it("is for admins only", async () => {
    session.user = { id: "1", is_admin: false, permissions: ["users.view"] };
    const { wrapper } = await mountAdmin(ROUTES, "/admin/games/");
    expect(wrapper.get("[data-error=forbidden]").text()).toContain("n'est pas ouverte à votre compte");
    session.user = { id: "1", is_admin: true, permissions: [] };
  });

  it("searches through the API and awards an archived game's badges after confirmation", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(409, "TROPHIES_ALREADY_AWARDED", "x"));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/games/?q=nuit");
    expect(apiGet).toHaveBeenCalledWith("/admin/games/", {}, { page: 1, per_page: 25, search: "nuit" });
    expect(wrapper.get("tbody tr").text()).toContain("2026-10-31 20:00");

    await wrapper.get('[aria-label="Distribuer les badges de La Nuit"]').trigger("click");
    const dialog = wrapper.findAll("dialog").find((each) => each.text().includes("Distribuer les badges"))!;
    const confirm = dialog.findAll("button").find((button) => button.text() === "Confirmer")!;
    await confirm.trigger("click");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("post", "/games/{slug}/trophies/award/", { slug: "la-nuit" });
    expect(wrapper.text()).toContain("Les badges ont déjà été distribués pour cette annonce.");
  });

  it("sends the filters of the search, a system by its id", async () => {
    await mountAdmin(ROUTES, "/admin/games/?q=statut:archivée badges:non système:cthulhu mj:notsag -type:campagne");
    expect(apiGet).toHaveBeenCalledWith(
      "/admin/games/",
      {},
      { page: 1, per_page: 25, status: ["archived"], type: ["oneshot"], system_id: "3", gm: "notsag", trophies: "false" },
    );
    // The list waits for the systems and VTTs a filter may name: one call, filtered.
    expect(apiGet.mock.calls.filter((call) => call[0] === "/admin/games/")).toHaveLength(1);
  });

  function listOf(...games: (typeof GAME)[]): void {
    const others = apiGet.getMockImplementation()!;
    apiGet.mockImplementation(async (path: string, ...rest: unknown[]) =>
      path === "/admin/games/" ? { items: games, page: 1, pages: 1, total: games.length, per_page: 25 } : others(path, ...rest),
    );
  }

  it("finds the games without a session and the long pauses, and dates them", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/games/?q=inactive:>60");
    expect(apiGet).toHaveBeenCalledWith("/admin/games/", {}, { page: 1, per_page: 25, idle_min: 61 });
    expect(wrapper.get("tbody tr").text()).not.toContain("en pause");

    listOf({ ...GAME, status: "closed", paused_at: "2026-08-01T10:00:00+00:00", last_session_at: "2026-07-12T21:00:00+00:00" });
    const paused = await mountAdmin(ROUTES, "/admin/games/?q=pause:>=90 pause:<200");
    expect(apiGet).toHaveBeenCalledWith("/admin/games/", {}, { page: 1, per_page: 25, paused_min: 90, paused_max: 199 });
    const row = paused.wrapper.get("tbody tr").text();
    expect(row).toContain("en pause depuis le");
    expect(row).toMatch(/12.*2026/);
  });

  it("words a game's type and status as their search does, never the stored value", async () => {
    listOf({ ...GAME, type: "campaign", status: "closed" });
    const { wrapper } = await mountAdmin(ROUTES, "/admin/games/");
    const row = wrapper.get("tbody tr").text();
    expect(row).toContain("Campagne");
    expect(row).toContain("Complète");
    expect(row).not.toMatch(/\b(campaign|closed)\b/);
  });

  describe("a message to the channels", () => {
    const live = (id: number, name: string, over = {}) => ({ ...GAME, id, slug: `g${id}`, name, status: "closed", ...over });

    async function openDialog(url: string) {
      const { wrapper } = await mountAdmin(ROUTES, url);
      await wrapper.findAll("button").find((button) => button.text() === "Écrire dans les salons")!.trigger("click");
      await flushPromises();
      return { wrapper, dialog: wrapper.findAll("dialog").find((each) => each.text().includes("Écrire dans les salons"))! };
    }

    it("goes to the games found, but those unchecked", async () => {
      listOf(live(1, "Une"), live(2, "Deux"), live(3, "Sans salon", { channel: null }), live(4, "Finie", { status: "archived" }));
      apiSend.mockResolvedValueOnce({ queued: 1, skipped: 0 });
      const { wrapper, dialog } = await openDialog("/admin/games/?q=inactive:>60");
      expect(apiGet).toHaveBeenCalledWith("/admin/games/", {}, expect.objectContaining({ idle_min: 61, page: 1, per_page: 100 }));
      expect(dialog.get("textarea").element.value).toContain("pas eu de session");
      expect(dialog.findAll("li").map((row) => row.text())).toEqual([expect.stringContaining("Une"), expect.stringContaining("Deux")]);
      expect(dialog.text()).toContain("sans salon : 2");
      expect(dialog.get("button[type=submit]").text()).toBe("Envoyer dans 2 salons");

      await dialog.findAll("li input")[0]!.setValue(false);
      await dialog.get("textarea").setValue("Toujours là ?");
      await dialog.get("form.mt-4").trigger("submit");
      await flushPromises();
      expect(apiSend).toHaveBeenCalledWith("post", "/admin/games/broadcast/", {}, {
        game_ids: [2],
        message: "Toujours là ?",
        mention_players: false,
      });
      expect(wrapper.text()).toContain("Message en cours d'envoi dans 1 salon.");
    });

    it("keeps the dialog open on a refusal, and cannot be sent to nobody", async () => {
      listOf(live(1, "Une"));
      apiSend.mockRejectedValueOnce(new ApiError(400, "MESSAGE_TOO_LONG", "x", { overflow: 12 }));
      const { dialog } = await openDialog("/admin/games/?q=pause:>90");
      expect(dialog.get("textarea").element.value).toContain("en pause depuis un moment");
      await dialog.get("form.mt-4").trigger("submit");
      await flushPromises();
      expect(dialog.get("[role=alert]").text()).toContain("trop long de 12 caractères");

      await dialog.findAll("button").find((button) => button.text() === "Tout décocher")!.trigger("click");
      expect(dialog.get("button[type=submit]").attributes("disabled")).toBeDefined();
    });
  });

  it("deletes a draft after confirmation, and offers no deletion for a published game", async () => {
    listOf({ ...GAME, id: 6, slug: "le-brouillon", name: "Le Brouillon", status: "draft" }, GAME);
    const { wrapper } = await mountAdmin(ROUTES, "/admin/games/");
    expect(wrapper.find('[aria-label="Supprimer La Nuit"]').exists()).toBe(false);
    await confirmDelete(wrapper, "Le Brouillon");
    expect(apiSend).toHaveBeenCalledWith("delete", "/games/{slug}/", { slug: "le-brouillon" });
    expect(wrapper.text()).toContain("Annonce supprimée.");
  });

  it("says why a draft published since the list loaded is not deleted", async () => {
    listOf({ ...GAME, status: "draft" });
    apiSend.mockRejectedValueOnce(new ApiError(400, "INVALID_STATUS", "Only a draft can be deleted"));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/games/");
    await confirmDelete(wrapper, "La Nuit");
    expect(wrapper.text()).toContain("Seul un brouillon peut être supprimé : une annonce publiée s'archive.");
  });
});

describe("the raw editor", () => {
  it("writes every column as is, the date in Paris time", async () => {
    const { wrapper, router } = await mountAdmin(ROUTES, "/admin/games/5/edit");
    expect((wrapper.get("#date").element as HTMLInputElement).value).toBe("2026-10-31T20:00");
    expect((wrapper.get("#gm_current").element as HTMLInputElement).value).toBe("Notsag (notsag)");

    await wrapper.get("#status").setValue("closed");
    await wrapper.get("#channel").setValue("");
    await wrapper.get("#admin-game-form").trigger("submit");
    await flushPromises();

    expect(apiSend).toHaveBeenCalledWith(
      "patch",
      "/admin/games/{gameId}/",
      { gameId: 5 },
      expect.objectContaining({
        status: "closed",
        channel: null,
        gm_id: GM.id,
        date: "2026-10-31T20:00",
        session_length: 3.5,
        classification: { action: 2, investigation: 1, interaction: 0, horror: 2 },
        ambience: ["serious"],
        vtt_id: null,
        restriction_tags: "gore",
      }),
    );
    expect(router.currentRoute.value.path).toBe("/admin/games/");
    expect(takePendingFlashes()).toEqual([{ category: "success", message: "Annonce mise à jour." }]);
  });

  it("edits the applicant limit of a game on selection, blank for none", async () => {
    const { wrapper } = await mountAdmin(ROUTES, "/admin/games/5/edit");
    expect(wrapper.find("#candidate_limit").exists()).toBe(false);
    const selection = wrapper.findAll("label").find((label) => label.text() === "Sur sélection")!;
    await selection.get("input").setValue(true);

    const limit = wrapper.get("#candidate_limit");
    expect(limit.attributes("min")).toBe("4");
    await limit.setValue("20");
    await wrapper.get("#admin-game-form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenLastCalledWith(
      "patch",
      "/admin/games/{gameId}/",
      { gameId: 5 },
      expect.objectContaining({ party_selection: true, candidate_limit: 20 }),
    );
  });

  it("shows a stored applicant limit, and removes it once blank", async () => {
    const others = apiGet.getMockImplementation()!;
    apiGet.mockImplementation(async (path: string, ...rest: unknown[]) =>
      path === "/admin/games/{gameId}/" ? { ...GAME, party_selection: true, candidate_limit: 12 } : others(path, ...rest),
    );
    const { wrapper } = await mountAdmin(ROUTES, "/admin/games/5/edit");
    const limit = wrapper.get("#candidate_limit");
    expect((limit.element as HTMLInputElement).value).toBe("12");
    await limit.setValue("");
    await wrapper.get("#admin-game-form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenLastCalledWith(
      "patch",
      "/admin/games/{gameId}/",
      { gameId: 5 },
      expect.objectContaining({ party_selection: true, candidate_limit: null }),
    );
  });

  it("changes the GM to a typed Discord id, and words an unknown one", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(400, "VALIDATION_ERROR", "x", { field: "gm_id" }));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/games/5/edit");
    await wrapper.findAll("button").find((button) => button.text() === "Changer")!.trigger("click");
    await wrapper.get("#gm_search").setValue("999999999999999999");
    await wrapper.get("#admin-game-form").trigger("submit");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith(
      "patch",
      "/admin/games/{gameId}/",
      { gameId: 5 },
      expect.objectContaining({ gm_id: "999999999999999999" }),
    );
    expect(wrapper.text()).toContain("Cette personne n'existe pas.");
  });

  it("adds a player at once, and words a refusal", async () => {
    apiSend.mockRejectedValueOnce(new ApiError(400, "NOT_A_PLAYER", "x"));
    const { wrapper } = await mountAdmin(ROUTES, "/admin/games/5/edit");
    await wrapper.get("#add_player").setValue("567890123456789012");
    await wrapper.findAll("button").find((button) => button.text() === "Ajouter")!.trigger("click");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("put", "/admin/games/{gameId}/players/{userId}/", {
      gameId: 5,
      userId: "567890123456789012",
    });
    expect(wrapper.text()).toContain("Cette personne n'est pas un·e joueur·euse sur le Discord.");
  });

  it("removes a spectator after confirmation", async () => {
    apiSend.mockResolvedValueOnce(undefined);
    const { wrapper } = await mountAdmin(ROUTES, "/admin/games/5/edit");
    await wrapper.get('[aria-label="Retirer Bob des spectateur·ices"]').trigger("click");
    const confirm = wrapper.get("dialog").findAll("button").find((button) => button.text() === "Retirer")!;
    await confirm.trigger("click");
    await flushPromises();
    expect(apiSend).toHaveBeenCalledWith("delete", "/admin/games/{gameId}/viewers/{userId}/", {
      gameId: 5,
      userId: VIEWER.id,
    });
    expect(wrapper.text()).toContain("Spectateur·ice retiré·e.");
  });
});

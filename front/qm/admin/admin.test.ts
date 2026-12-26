import { describe, expect, it } from "vitest";

import { ApiError, type Schemas } from "@shared/api/client";

import { adminError, matchesSearch, pageWindow, paginate } from "./lists";
import { activeSection, canOpen, headerGroups, helpOf, mayOpenPage, opensOf, visibleGroups } from "./sections";

const user = (overrides: Partial<Schemas["User"]> = {}): Schemas["User"] => ({
  id: "1",
  name: "Alice",
  username: "alice",
  avatar: "/a.webp",
  not_player_as_of: null,
  can_post_games: true,
  is_gm: false,
  is_admin: false,
  is_player: true,
  permissions: [],
  ...overrides,
});

describe("admin sections", () => {
  it("opens a section to admins and to holders of its capability only", () => {
    expect(canOpen(user({ is_admin: true }), null)).toBe(true);
    expect(canOpen(user({ permissions: ["vtt.manage"] }), "vtt.manage")).toBe(true);
    expect(canOpen(user({ permissions: ["vtt.manage"] }), "system.manage")).toBe(false);
    // Admin-only sections: no capability opens them.
    expect(canOpen(user({ permissions: ["vtt.manage"] }), null)).toBe(false);
    expect(canOpen(null, "vtt.manage")).toBe(false);
  });

  it("opens the dashboard to anyone the admin menu shows to", () => {
    expect(mayOpenPage(user({ permissions: ["app_log.view"] }), "panel")).toBe(true);
    expect(mayOpenPage(user(), "panel")).toBe(false);
    expect(mayOpenPage(user(), { permission: "vtt.manage" })).toBe(false);
  });

  it("lists only the sections a delegated user may open, dropping empty groups", () => {
    const groups = visibleGroups(user({ permissions: ["app_log.view"] }));
    expect(groups.map((group) => group.label)).toEqual(["Supervision"]);
    expect(groups[0]!.sections.map((section) => section.href)).toEqual(["/admin/app-logs/"]);
    expect(visibleGroups(user({ is_admin: true })).flatMap((group) => group.sections)).toHaveLength(26);
  });

  it("keeps only the daily groups in the header's menu, still filtered by permission", () => {
    expect(headerGroups(user({ is_admin: true })).map((group) => group.label)).toEqual([
      "Tâches courantes",
      "Parties",
    ]);
    const moderator = headerGroups(user({ permissions: ["moderation.manage", "app_log.view"] }));
    expect(moderator.map((group) => group.label)).toEqual(["Tâches courantes"]);
    expect(moderator[0]!.sections.map((section) => section.label)).toEqual(["Modération"]);
    expect(headerGroups(user({ permissions: ["app_log.view"] }))).toEqual([]);
  });

  it("highlights the longest matching section, sub-pages and extra prefixes included", () => {
    expect(activeSection("/admin/systems/3/edit")).toBe("/admin/systems/");
    expect(activeSection("/admin/discord/tasks/")).toBe("/admin/discord/tasks/");
    expect(activeSection("/admin/discord/compose")).toBe("/admin/discord/");
    expect(activeSection("/admin/site/redirects/")).toBe("/admin/site/pages/");
    expect(activeSection("/admin/")).toBeNull();
  });

  it("leads each page to its section's article of the admins' guide", () => {
    expect(helpOf("/admin/systems/3/edit")).toBe("/aide/admin-systemes-vtt/");
    expect(helpOf("/admin/discord/tasks/")).toBe("/aide/admin-file-discord/");
    expect(helpOf("/admin/site/redirects/")).toBe("/aide/admin-site/");
    expect(helpOf("/admin/")).toBe("/aide/admin-tableau-de-bord/");
    expect(helpOf("/admin/inconnue/")).toBeNull();
  });

  it("says what a capability opens: its sections, else what it widens", () => {
    expect(opensOf("site.edit")).toBe("Actualités, Accueil, Pages, Charte graphique");
    expect(opensOf("gm_role.grant")).toBe("/role-mj sur Discord");
    expect(opensOf("inconnue")).toBe("");
  });
});

describe("admin lists", () => {
  it("pages a list, clamping the page to the last one", () => {
    const rows = Array.from({ length: 30 }, (_, index) => index);
    expect(paginate(rows, 1)).toMatchObject({ page: 1, pages: 2, total: 30 });
    expect(paginate(rows, 2).items).toEqual(rows.slice(25));
    expect(paginate(rows, 9).page).toBe(2);
    expect(paginate([], 1)).toMatchObject({ items: [], page: 1, pages: 1 });
  });

  it("shows the pages around the current one and the ends, with gaps", () => {
    expect(pageWindow(1, 3)).toEqual([1, 2, 3]);
    expect(pageWindow(10, 20)).toEqual([1, 2, null, 8, 9, 10, 11, 12, 13, 14, null, 19, 20]);
  });

  it("searches by exact id or by name, case and accents ignored", () => {
    expect(matchesSearch("", 1, "Foundry")).toBe(true);
    expect(matchesSearch("12", 12, "Foundry")).toBe(true);
    expect(matchesSearch("1", 12, "Foundry")).toBe(false);
    expect(matchesSearch("evenement", 1, "Événement")).toBe(true);
    expect(matchesSearch("cthulhu", 1, null, "L'Appel de Cthulhu")).toBe(true);
  });

  it("words a refusal by the field the API names, or by its code", () => {
    const fields = { name: "Ce nom existe déjà." };
    const taken = new ApiError(400, "VALIDATION_ERROR", "x", { field: "name" });
    const schema = new ApiError(400, "VALIDATION_ERROR", "x", { fields: { name: ["Too long"] } });
    expect(adminError(taken, fields, "Invalide.")).toBe("Ce nom existe déjà.");
    expect(adminError(schema, fields, "Invalide.")).toBe("Ce nom existe déjà.");
    expect(adminError(new ApiError(400, "VALIDATION_ERROR", "x", { field: "other" }), fields, "Invalide.")).toBe(
      "Invalide.",
    );
    expect(adminError(new ApiError(409, "RESOURCE_IN_USE", "x"), {}, "Échec.", "Utilisé.")).toBe("Utilisé.");
    expect(adminError(new ApiError(403, "PERMISSION_REQUIRED", "x"), {}, "Échec.")).toContain("permission");
    expect(adminError(new Error("network"), fields, "Échec.")).toBe("Échec.");
  });
});

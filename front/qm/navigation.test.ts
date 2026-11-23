import { describe, expect, it } from "vitest";

import type { Schemas } from "@shared/api/client";

import { buildMenus, isAllowed, showsAdmin, type NavLink } from "./navigation";

const user = (overrides: Partial<Schemas["User"]> = {}): Schemas["User"] => ({
  id: "1",
  name: "Alice",
  username: "alice",
  avatar: "/static/img/avatar.webp",
  not_player_as_of: null,
  can_post_games: true,
  is_gm: false,
  is_admin: false,
  is_player: true,
  permissions: [],
  ...overrides,
});

const findLink = (menus: ReturnType<typeof buildMenus>, href: string) =>
  menus.flatMap((m) => m.entries).find((e): e is NavLink => e.kind === "link" && e.href === href)!;

describe("navigation", () => {
  it("disables member and GM entries for who may not follow them", () => {
    const menus = buildMenus(null, []);
    expect(isAllowed(findLink(menus, "/mes_parties/"), null)).toBe(false);
    expect(isAllowed(findLink(menus, "/badges/classement/"), null)).toBe(true);
    expect(isAllowed(findLink(menus, "/mes_annonces/"), user())).toBe(false);
    expect(isAllowed(findLink(menus, "/mes_annonces/"), user({ is_gm: true }))).toBe(true);
    const post = findLink(menus, "/annonce/");
    expect(isAllowed(post, user({ is_gm: true, can_post_games: false }))).toBe(false);
  });

  it("lists active events and the dashboard for members", () => {
    const event = { id: 3, name: "Halloween", emoji: "🎃", color: null, active: true };
    const menus = buildMenus(user(), [event]);
    expect(findLink(menus, "/annonces/evenement/3/").label).toBe("🎃 Halloween");
    expect(findLink(menus, "/")).toBeDefined();
    expect(buildMenus(null, []).flatMap((m) => m.entries).some((e) => "href" in e && e.href === "/")).toBe(false);
  });

  it("shows the admin menu to admins and delegated users", () => {
    expect(showsAdmin(null)).toBe(false);
    expect(showsAdmin(user())).toBe(false);
    expect(showsAdmin(user({ is_admin: true }))).toBe(true);
    expect(showsAdmin(user({ permissions: ["vtt.manage"] }))).toBe(true);
  });
});

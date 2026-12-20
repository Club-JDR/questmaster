import { describe, expect, it } from "vitest";

import type { Schemas } from "@shared/api/client";

import { buildMenus, isAllowed, mayPost, showsAdmin, type NavLink } from "./navigation";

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
    const menus = buildMenus();
    expect(isAllowed(findLink(menus, "/badges/classement/"), null)).toBe(true);
    const tour = findLink(menus, "/annonce/?visite=1");
    expect(isAllowed(tour, user())).toBe(false);
    expect(isAllowed(tour, user({ is_gm: true }))).toBe(true);
  });

  it("shows « + Annonce » to GMs allowed to post", () => {
    expect(mayPost(null)).toBe(false);
    expect(mayPost(user())).toBe(false);
    expect(mayPost(user({ is_gm: true }))).toBe(true);
    expect(mayPost(user({ is_gm: true, can_post_games: false }))).toBe(false);
  });

  it("shows the admin menu to admins and delegated users", () => {
    expect(showsAdmin(null)).toBe(false);
    expect(showsAdmin(user())).toBe(false);
    expect(showsAdmin(user({ is_admin: true }))).toBe(true);
    expect(showsAdmin(user({ permissions: ["vtt.manage"] }))).toBe(true);
    expect(showsAdmin(user({ permissions: ["member.welcome"] }))).toBe(false);
  });
});

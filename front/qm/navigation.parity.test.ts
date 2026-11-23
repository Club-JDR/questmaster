/**
 * The Vue menus against `navigation.parity.json`, the expected menus that
 * `tests/views/test_nav_parity.py` also checks `base.j2` against: a menu
 * changed in one shell only fails one of the two tests.
 */
import { describe, expect, it } from "vitest";

import type { Schemas } from "@shared/api/client";

import { buildMenus, isAllowed, type NavEntry } from "./navigation";
import parity from "./navigation.parity.json";

type Expected = (string | boolean)[];

interface Profile {
  user: { is_gm: boolean; can_post_games: boolean } | null;
  active_events?: Schemas["SpecialEvent"][];
  menus: { id: string; label: string; entries: Expected[] }[];
}

const profiles: Record<string, Profile> = parity.profiles;

const user = (flags: { is_gm: boolean; can_post_games: boolean }): Schemas["User"] => ({
  id: "1",
  name: "Alice",
  username: "alice",
  avatar: "/static/img/avatar.webp",
  not_player_as_of: null,
  is_admin: false,
  is_player: true,
  permissions: [],
  ...flags,
});

function flatten(entry: NavEntry, viewer: Schemas["User"] | null): Expected {
  switch (entry.kind) {
    case "title":
      return ["title", entry.label];
    case "separator":
      return ["separator"];
    case "link":
      return ["link", entry.label, entry.href, isAllowed(entry, viewer)];
  }
}

describe("menus match navigation.parity.json", () => {
  for (const [name, profile] of Object.entries(profiles)) {
    it(`for the ${name} profile`, () => {
      const viewer = profile.user ? user(profile.user) : null;
      const menus = buildMenus(viewer, profile.active_events ?? []).map((menu) => ({
        id: menu.id,
        label: menu.label,
        entries: menu.entries.map((entry) => flatten(entry, viewer)),
      }));
      expect(menus).toEqual(profile.menus);
    });
  }
});

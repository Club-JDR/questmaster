import { describe, expect, it } from "vitest";

import { HELP_TOUR_PAGES, mayOpenTour, startLink, TOUR_GROUPS, tourLink } from "./tourPages";

describe("tourLink", () => {
  it("starts the tour of a page that has one", () => {
    expect(tourLink("/admin/")).toBe("/admin/?visite=1");
    expect(tourLink("/annonce/")).toBe("/annonce/?visite=1");
    expect(tourLink("/admin/infractions/")).toBe("/admin/infractions/?visite=1");
    expect(tourLink("/admin/memberships/")).toBe("/admin/memberships/?visite=1");
    expect(tourLink("/admin/projets/")).toBe("/admin/projets/?visite=1");
    expect(tourLink("/admin/todo/")).toBe("/admin/todo/?visite=1");
    expect(tourLink("/admin/games/")).toBe("/admin/games/?visite=1");
    expect(tourLink("/admin/channels/")).toBe("/admin/channels/?visite=1");
    expect(tourLink("/admin/discord/")).toBe("/admin/discord/?visite=1");
  });

  it("keeps the link's own query", () => {
    expect(tourLink("/admin/?onglet=a")).toBe("/admin/?onglet=a&visite=1");
    expect(tourLink("/profil/?onglet=envies")).toBe("/profil/?onglet=envies&visite=1");
    expect(tourLink("/annonces/")).toBe("/annonces/?visite=1");
  });

  it("offers nothing for a page without a tour, nor for the dashboard", () => {
    expect(tourLink("/admin/charte/")).toBeNull();
    expect(tourLink("/")).toBeNull();
    expect(tourLink(null)).toBeNull();
    expect(tourLink("")).toBeNull();
  });
});

describe("the list of tours", () => {
  const listed = TOUR_GROUPS.flatMap((group) => group.tours.map((tour) => ({ tour, admin: Boolean(group.admin) })));
  const user = (over: Record<string, unknown> = {}) =>
    ({ id: "1", is_admin: false, is_gm: false, can_post_games: true, permissions: [], ...over }) as never;
  const shown = (reader: never | null) =>
    listed.filter(({ tour, admin }) => mayOpenTour(tour, admin, reader)).map(({ tour }) => tour.path);

  it("holds every page whose tour the help centre offers, and the dashboard's", () => {
    const pages = new Set(listed.map(({ tour }) => tour.path.split("?")[0]));
    for (const path of [...HELP_TOUR_PAGES, "/"]) expect(pages, path).toContain(path);
  });

  it("shows each reader the tours of the pages open to them", () => {
    expect(shown(null)).toEqual(["/", "/annonces/"]);
    expect(shown(user())).not.toContain("/annonce/");
    expect(shown(user({ is_gm: true }))).toContain("/annonce/");
    expect(shown(user({ is_gm: true, can_post_games: false }))).not.toContain("/annonce/");
    expect(shown(user({ is_gm: true }))).not.toContain("/admin/");
    // A delegate: the dashboard and their section only.
    const moderator = shown(user({ permissions: ["moderation.manage"] }));
    expect(moderator.filter((path) => path.startsWith("/admin/"))).toEqual(["/admin/", "/admin/infractions/"]);
    expect(shown(user({ is_admin: true })).filter((path) => path.startsWith("/admin/"))).toHaveLength(15);
  });

  it("starts a tour on its page, a profile's section kept", () => {
    expect(startLink({ label: "", summary: "", path: "/admin/todo/" })).toBe("/admin/todo/?visite=1");
    expect(startLink({ label: "", summary: "", path: "/profil/?onglet=envies" })).toBe("/profil/?onglet=envies&visite=1");
  });
});

import { describe, expect, it } from "vitest";

import { sharedGames, sharedRole } from "./sharedGames";

const owner = { id: "1", name: "Lou", own: true };
const person = (games: string[]) => ({ id: "2", name: "Sam", avatar: "", n: games.length, games });
const game = (slug: string, gm: { id: string; name: string } | null, type: "oneshot" | "campaign" = "oneshot") => ({
  slug,
  name: `Partie ${slug}`,
  type,
  gm,
  date: "2026-12-14T19:00:00+00:00",
});

describe("the games behind a network count", () => {
  it("says who held which role, from the owner's side", () => {
    const sam = person(["a"]);
    expect(sharedRole("gms", game("a", { id: "2", name: "Sam" }), sam, owner)).toBe("MJ : Sam · vous à sa table");
    expect(sharedRole("players", game("a", { id: "1", name: "Lou" }), sam, owner)).toBe("MJ : vous · Sam à la table");
    expect(sharedRole("players", game("a", { id: "3", name: "Max" }), sam, owner)).toBe("Même table · MJ : Max");
    expect(sharedRole("players", game("a", null), sam, owner)).toBe("Même table");
  });

  it("names the owner on someone else's profile", () => {
    const other = { ...owner, own: false };
    expect(sharedRole("players", game("a", { id: "1", name: "Lou" }), person(["a"]), other)).toBe(
      "MJ : Lou · Sam à la table",
    );
  });

  it("lists the person's games in their order, skipping any the network leaves out", () => {
    const games = new Map([
      ["a", game("a", { id: "1", name: "Lou" }, "campaign")],
      ["b", game("b", { id: "3", name: "Max" })],
    ]);
    const rows = sharedGames("players", person(["b", "gone", "a"]), games, owner);

    expect(rows.map((row) => row.slug)).toEqual(["b", "a"]);
    expect(rows[1]).toMatchObject({ name: "Partie a", type: "Campagne", typeClass: "color-campaign", date: "14/12/2026" });
  });
});

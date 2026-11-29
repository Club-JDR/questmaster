import { describe, expect, it } from "vitest";

import {
  DEFAULT_SORT,
  buildView,
  busiestMembers,
  focusOf,
  nextSort,
  radius,
  searchMembers,
  sortRows,
  tableRows,
  tiesOf,
  type ClubNetwork,
} from "./clubNetwork";

const member = (name: string, games: number) => ({ id: name.toLowerCase(), name, games });

// Ann ran 2 one-shots for Bob; Bob and Chloé shared a campaign table; Chloé and
// Dédé one game as players; Ann one game for Élie.
const network: ClubNetwork = {
  members: [member("Ann", 5), member("Bob", 4), member("Chloé", 3), member("Dédé", 1), member("Élie", 1)],
  links: [
    [0, 1, 2, 0, 0, 0],
    [1, 2, 0, 0, 1, 1],
    [2, 3, 0, 0, 1, 0],
    [0, 4, 1, 0, 0, 0],
  ],
};

describe("buildView", () => {
  it("draws every link, the GM's ties told apart", () => {
    const view = buildView(network);
    expect(view.nodes).toEqual([0, 1, 2, 3, 4]);
    expect(view.links).toEqual([
      { a: 0, b: 1, games: 2, gm: true },
      { a: 1, b: 2, games: 1, gm: false },
      { a: 2, b: 3, games: 1, gm: false },
      { a: 0, b: 4, games: 1, gm: true },
    ]);
  });

  it("leaves out a member with no link", () => {
    expect(buildView({ ...network, links: [[0, 1, 2, 0, 0, 0]] }).nodes).toEqual([0, 1]);
  });
});

describe("tiesOf", () => {
  it("gives a member's ties from their side, the strongest first", () => {
    expect(tiesOf(network, 1)).toEqual([
      { other: 0, ran: 0, ranBy: 2, mates: 0, games: 2, campaign: false },
      { other: 2, ran: 0, ranBy: 0, mates: 1, games: 1, campaign: true },
    ]);
  });

  it("orders equal ties by name", () => {
    expect(tiesOf(network, 0).map((tie) => tie.other)).toEqual([1, 4]);
    expect(tiesOf(network, 2).map((tie) => tie.other)).toEqual([1, 3]);
  });
});

describe("searchMembers", () => {
  it("puts the names it starts first, ignoring accents and case", () => {
    expect(searchMembers(network.members, "e", 8)).toEqual([4, 2, 3]);
    expect(searchMembers(network.members, "CHLOE", 8)).toEqual([2]);
  });

  it("stops at the limit and finds nothing for blanks", () => {
    expect(searchMembers(network.members, "e", 1)).toEqual([4]);
    expect(searchMembers(network.members, "  ", 8)).toEqual([]);
  });
});

describe("focusOf", () => {
  it("brings forward the focused member, their ties and those links", () => {
    const focus = focusOf(buildView(network), 2);
    expect([...focus.members].sort()).toEqual([1, 2, 3]);
    expect(focus.links).toEqual([1, 2]);
    expect([...focus.named].sort()).toEqual([1, 2, 3]);
  });
});

describe("busiestMembers", () => {
  it("names the 12 busiest members", () => {
    const many = {
      members: Array.from({ length: 30 }, (_, i) => member(`M${i}`, 30 - i)),
      links: Array.from({ length: 29 }, (_, i) => [0, i + 1, 1, 0, 0, 0]),
    };
    const named = busiestMembers(buildView(many), many.members);
    expect([...named].sort((x, y) => x - y)).toEqual([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]);
  });
});

describe("radius", () => {
  it("grows with the games, up to a cap", () => {
    expect(radius(1)).toBeLessThan(radius(10));
    expect(radius(10_000)).toBe(12);
  });
});

describe("sortRows", () => {
  const rows = tableRows(network);
  const names = (sort: Parameters<typeof sortRows>[1]) => sortRows(rows, sort).map((row) => row.member.name);

  it("puts the most connected first by default, equal ones by name", () => {
    expect(names(DEFAULT_SORT)).toEqual(["Ann", "Bob", "Chloé", "Dédé", "Élie"]);
    expect(names({ key: "ties", descending: false })).toEqual(["Dédé", "Élie", "Ann", "Bob", "Chloé"]);
  });

  it("sorts by games and by name, either way", () => {
    expect(names({ key: "games", descending: true })).toEqual(["Ann", "Bob", "Chloé", "Dédé", "Élie"]);
    expect(names({ key: "name", descending: true })).toEqual(["Élie", "Dédé", "Chloé", "Bob", "Ann"]);
  });

  it("leaves the rows as they were", () => {
    sortRows(rows, { key: "name", descending: true });
    expect(rows[0]!.member.name).toBe("Ann");
  });
});

describe("nextSort", () => {
  it("turns the same column round, starts another the natural way", () => {
    expect(nextSort(DEFAULT_SORT, "ties")).toEqual({ key: "ties", descending: false });
    expect(nextSort(DEFAULT_SORT, "name")).toEqual({ key: "name", descending: false });
    expect(nextSort({ key: "name", descending: false }, "games")).toEqual({ key: "games", descending: true });
  });
});

describe("tableRows", () => {
  it("counts every link and lists the closest three", () => {
    const rows = tableRows(network);
    expect(rows[0]).toMatchObject({ ties: 2, closest: [{ member: { name: "Bob" }, games: 2 }, { member: { name: "Élie" }, games: 1 }] });
    expect(rows.map((row) => row.ties)).toEqual([2, 2, 2, 1, 1]);
  });
});

describe("focusOf around a hub", () => {
  it("names only the hub's 30 strongest ties", () => {
    const hub = {
      members: Array.from({ length: 41 }, (_, i) => member(`M${i}`, 1)),
      // M40 shares 2 games with the hub, everyone else 1.
      links: Array.from({ length: 40 }, (_, i) => [0, i + 1, i === 39 ? 2 : 1, 0, 0, 0]),
    };
    const { members, named } = focusOf(buildView(hub), 0);
    expect(members.size).toBe(41);
    expect(named.size).toBe(31);
    expect(named.has(0) && named.has(40)).toBe(true);
  });
});

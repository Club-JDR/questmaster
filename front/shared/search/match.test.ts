import { describe, expect, it } from "vitest";

import { matchRank, rankMatches } from "./match";

const SYSTEMS = ["Appel de Cthulhu", "Donjons & Dragons", "Rêve de Dragon", "Dragon Age", "Cyberpunk RED"];
const find = (typed: string) => rankMatches(typed, SYSTEMS, (name) => name);

describe("rankMatches", () => {
  it("puts the names starting with the text first, then a word starting with it", () => {
    expect(find("drag")).toEqual(["Dragon Age", "Donjons & Dragons", "Rêve de Dragon"]);
  });

  it("ignores accents, case and word order", () => {
    expect(find("dragon REVE")).toEqual(["Rêve de Dragon"]);
  });

  it("finds by initials", () => {
    expect(find("adc")).toEqual(["Appel de Cthulhu"]);
    expect(find("D&D")).toEqual(["Donjons & Dragons"]);
  });

  it("forgives a typo or two", () => {
    expect(find("ctulhu")).toEqual(["Appel de Cthulhu"]);
    expect(find("cyberpnk")).toEqual(["Cyberpunk RED"]);
  });

  it("finds nothing for unrelated text", () => {
    expect(find("zzz")).toEqual([]);
  });

  it("matches everything when nothing is typed", () => {
    expect(matchRank("  ", "Dragon Age")).toBe(0);
  });
});

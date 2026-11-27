import { describe, expect, it } from "vitest";

import { parseQuery, type SearchSchema } from "@shared/search/query";

import {
  boundsParams,
  compactQuery,
  flagOf,
  flagParam,
  matchesFilters,
  PERIOD_FIELDS,
  periodParams,
  pickedOf,
  valueParam,
  yesNoField,
} from "./search";

const SCHEMA: SearchSchema = {
  text: "le nom",
  fields: [
    yesNoField("menu", "Dans le menu"),
    {
      key: "statut",
      description: "Statut",
      kind: "enum",
      values: [
        { value: "open", label: "ouverte" },
        { value: "closed", label: "complète" },
        { value: "draft", label: "brouillon" },
      ],
    },
    { key: "mj", description: "MJ", kind: "text" },
    { key: "seo", description: "Score", kind: "number" },
    ...PERIOD_FIELDS,
  ],
};
const parse = (query: string) => parseQuery(query, SCHEMA);

describe("yes/no filters", () => {
  it("read oui, non and their negation", () => {
    expect(flagOf(parse("menu:oui"), "menu")).toBe(true);
    expect(flagOf(parse("menu:sans"), "menu")).toBe(false);
    expect(flagOf(parse("-menu:oui"), "menu")).toBe(false);
    expect(flagOf(parse("nuit"), "menu")).toBeNull();
    expect(flagParam(parse("menu:non"), "menu")).toBe("false");
    expect(flagParam(parse(""), "menu")).toBeUndefined();
  });
});

describe("the API parameters", () => {
  it("keep the picked values, the others for an exclusion", () => {
    expect(pickedOf(parse("statut:ouverte,complète"), "statut")).toEqual(["open", "closed"]);
    expect(pickedOf(parse("-statut:brouillon"), "statut")).toEqual(["open", "closed"]);
    expect(pickedOf(parse(""), "statut")).toEqual([]);
    expect(valueParam(parse("mj:notsag"), "mj")).toBe("notsag");
  });

  it("merge number conditions into bounds, never below zero", () => {
    expect(boundsParams(parse("seo:>50 seo:<=80"), "seo", ["min_seo", "max_seo"])).toEqual({ min_seo: 51, max_seo: 80 });
    expect(boundsParams(parse("seo:<0"), "seo", ["min_seo", "max_seo"])).toEqual({ max_seo: 0 });
    expect(boundsParams(parse(""), "seo", ["min_seo", "max_seo"])).toEqual({});
  });

  it("send a day as from its first to its last minute, Paris time", () => {
    expect(periodParams(parse("après:2026-07-03 avant:2026-07-04"))).toEqual({
      start: "2026-07-02T22:00:00.000Z",
      end: "2026-07-04T21:59:59.000Z",
    });
    expect(periodParams(parse("après:2026-12-01T14:30"))).toEqual({ start: "2026-12-01T13:30:00.000Z" });
    expect(periodParams(parse("nuit"))).toEqual({});
  });

  it("leave out what was not asked for", () => {
    expect(compactQuery({ page: 1, search: undefined, status: [], type: ["oneshot"] })).toEqual({
      page: 1,
      type: ["oneshot"],
    });
  });
});

describe("a list loaded whole", () => {
  const ROW = { menu: true, status: "open", gm: "Notsag", seo: 72 };
  const VALUES = {
    menu: (row: typeof ROW) => row.menu,
    statut: (row: typeof ROW) => row.status,
    mj: (row: typeof ROW) => row.gm,
    seo: (row: typeof ROW) => row.seo,
  };
  const keeps = (query: string) => matchesFilters(parse(query), ROW, VALUES);

  it("keeps a row meeting every filter", () => {
    expect(keeps("")).toBe(true);
    expect(keeps("menu:oui statut:ouverte,complète mj:not seo:>=70")).toBe(true);
  });

  it("drops a row failing one", () => {
    expect(keeps("menu:non")).toBe(false);
    expect(keeps("-statut:ouverte")).toBe(false);
    expect(keeps("mj:alice")).toBe(false);
    expect(keeps("seo:<50")).toBe(false);
  });

  it("ignores a filter the row gives no value for", () => {
    expect(matchesFilters(parse("après:hier"), ROW, VALUES)).toBe(true);
  });
});

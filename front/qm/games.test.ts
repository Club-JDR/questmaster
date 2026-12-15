import { describe, expect, it } from "vitest";

import { parseQuery } from "@shared/search/query";

import {
  apiQuery,
  defaultFilters,
  EVERY_STATUS,
  filtersToQuery,
  filtersToQueryString,
  filtersToSearch,
  gameSearchSchema,
  parseFilters,
  sameQueryString,
  searchToFilters,
  STATUSES,
} from "./games";

describe("parseFilters", () => {
  it("reads the search form's query string", () => {
    const filters = parseFilters({ name: " dragon ", system: "3", vtt: "x", closed: "on", "16+": "on", page: "2" });
    expect(filters).toEqual({
      name: "dragon",
      system: 3,
      vtt: null,
      status: ["closed"],
      type: ["oneshot", "campaign"],
      restriction: ["16+"],
      gm: "",
      mine: [],
      fit: [],
      events: [],
      after: null,
      before: null,
      fromTime: null,
      toTime: null,
      weekdays: [],
      frequency: [],
      page: 2,
    });
  });

  it("reads the schedule filters, dropping malformed ones", () => {
    const filters = parseFilters({
      gm: " Ombre ",
      after: "2026-12-01",
      before: "demain",
      from: "19:00",
      day: "6,7,9",
      freq: "weekly,daily",
    });
    expect(filters).toMatchObject({
      gm: "Ombre",
      after: "2026-12-01",
      before: null,
      fromTime: "19:00",
      weekdays: [6, 7],
      frequency: ["weekly"],
    });
  });

  it("reads the viewer's roles and the events", () => {
    expect(parseFilters({ mine: "gm,player,spectator", event: "3,x,4" })).toMatchObject({
      mine: ["gm", "player"],
      events: [3, 4],
    });
  });

  it("lists the open games by default", () => {
    expect(defaultFilters().status).toEqual(["open"]);
  });
});

describe("filtersToQuery", () => {
  it("leaves out the groups at their defaults and page 1", () => {
    expect(filtersToQuery(defaultFilters())).toEqual({});
  });

  it("round-trips what the visitor changed", () => {
    const filters = { ...defaultFilters(), type: ["campaign" as const], vtt: 2, mine: ["gm" as const], events: [5], page: 3 };
    const query = filtersToQuery(filters);
    expect(query).toEqual({ vtt: "2", campaign: "on", mine: "gm", event: "5", page: "3" });
    expect(parseFilters(query)).toEqual(filters);
  });

  it("lists the open games of one's own unless other statuses are picked", () => {
    expect(parseFilters({ mine: "gm" }).status).toEqual(["open"]);
    expect(parseFilters({ mine: "gm", ...EVERY_STATUS }).status).toEqual([...STATUSES]);
    expect(filtersToQuery({ ...defaultFilters(), mine: ["gm"], status: [...STATUSES] })).toEqual({ mine: "gm", ...EVERY_STATUS });
  });

  it("treats an emptied group as its defaults", () => {
    expect(filtersToQuery({ ...defaultFilters(), restriction: [] })).toEqual({});
  });

  it("compares saved searches whatever the order", () => {
    const text = filtersToQueryString({ ...defaultFilters(), mine: ["player"], page: 4 });
    expect(text).toBe("mine=player");
    expect(sameQueryString("mine=gm&closed=on&page=2", "closed=on&mine=gm")).toBe(true);
    expect(sameQueryString("mine=gm", "mine=player")).toBe(false);
  });
});

describe("apiQuery", () => {
  it("sends the viewer's roles for a member only, and the events", () => {
    const filters = { ...defaultFilters(), name: "Nuit", mine: ["gm" as const], events: [7] };
    expect(apiQuery(filters, true)).toMatchObject({
      status: ["open"],
      name: "Nuit",
      mine: ["gm"],
      special_event_id: ["7"],
      page: undefined,
    });
    expect(apiQuery(filters, false).mine).toBeUndefined();
  });

  it("sends the schedule filters", () => {
    const filters = {
      ...defaultFilters(),
      after: "2026-12-04",
      fromTime: "19:00",
      weekdays: [6],
      frequency: ["weekly" as const],
    };
    expect(apiQuery(filters, false)).toMatchObject({
      after: "2026-12-04",
      from_time: "19:00",
      weekday: ["6"],
      frequency: ["weekly"],
    });
  });
});

describe("the search field", () => {
  const events = [{ id: 9, name: "Nuits d'Halloween", emoji: "🎃", color: null, active: true }];
  const schema = gameSearchSchema(
    { systems: [{ id: 3, name: "L'Appel de Cthulhu" } as never], vtts: [], gms: ["Ombrelune"], events },
    { drafts: true, member: true, gm: true },
  );
  const today = new Date(2026, 10, 27);
  const read = (query: string) => searchToFilters(parseQuery(query, schema, today));

  it("turns a query into the list's filters", () => {
    expect(read(`Masques -statut:ouverte type:campagne système:"l'appel de cthulhu" mj:ombre`)).toMatchObject({
      name: "Masques",
      status: ["closed", "archived", "draft"],
      type: ["campaign"],
      system: 3,
      gm: "ombre",
    });
  });

  it("lists the open games without statut:, every status when all are named", () => {
    expect(read("Masques").status).toEqual(["open"]);
    expect(read("statut:ouverte,complète,archivée,brouillon").status).toEqual([...STATUSES]);
  });

  it("reads the viewer's roles and the events", () => {
    expect(read(`moi:joueur,mj événement:"Nuits d'Halloween"`)).toMatchObject({ mine: ["player", "gm"], events: [9] });
    // « joueur·euse » reads, « joueur » or « joueuse » typed too.
    expect(read("moi:joueuse").mine).toEqual(["player"]);
    expect(filtersToSearch({ ...defaultFilters(), mine: ["player"] }, schema)).toContain("moi:joueur·euse");
  });

  it("reads selon: (members only) and shows it back", () => {
    const filters = read("selon:dispos,systèmes");
    expect(filters.fit).toEqual(["availability", "systems"]);
    expect(filtersToSearch(filters, schema)).toContain("selon:dispos,systèmes");
    expect(filtersToQuery(filters)).toMatchObject({ fit: "availability,systems" });
    expect(parseFilters({ fit: "vtts,moods" }).fit).toEqual(["vtts"]);
    expect(apiQuery(filters, true).fit).toEqual(["availability", "systems"]);
    expect(apiQuery(filters, false).fit).toBeUndefined();
    const anonymous = gameSearchSchema({ systems: [], vtts: [], gms: [] }, { drafts: false });
    expect(anonymous.fields.some((field) => field.key === "selon")).toBe(false);
  });

  it("offers moi:mj to GMs only, moi: to members only", () => {
    const keys = (viewer: Parameters<typeof gameSearchSchema>[1]) => {
      const moi = gameSearchSchema({ systems: [], vtts: [], gms: [] }, viewer).fields.find((f) => f.key === "moi");
      return moi?.values?.map((v) => v.value) ?? null;
    };
    expect(keys({ drafts: false })).toBeNull();
    expect(keys({ drafts: false, member: true })).toEqual(["player"]);
    expect(keys({ drafts: true, member: true, gm: true })).toEqual(["player", "gm"]);
  });

  it("reads days and times of day, weekdays and frequencies", () => {
    expect(read("après:+7j après:19h avant:23h30 jour:sam,dimanche fréquence:hebdo")).toMatchObject({
      after: "2026-12-04",
      fromTime: "19:00",
      before: null,
      toTime: "23:30",
      weekdays: [6, 7],
      frequency: ["weekly"],
    });
  });

  it("shows every filter that applies, the default open status included", () => {
    expect(filtersToSearch(defaultFilters(), schema)).toBe("statut:ouverte type:one-shot,campagne public:tout-public,16+,18+");
    const filters = parseFilters({
      open: "on",
      closed: "on",
      archived: "on",
      draft: "on",
      campaign: "on",
      system: "3",
      gm: "Ombre",
      mine: "gm",
      after: "2026-12-04",
      from: "19:30",
      day: "6",
      freq: "monthly",
    });
    expect(filtersToSearch(filters, schema)).toBe(
      `statut:ouverte,complète,archivée,brouillon type:campagne public:tout-public,16+,18+ moi:mj système:"L'Appel de Cthulhu" mj:Ombre après:2026-12-04 après:19h30 jour:samedi fréquence:mensuelle`,
    );
  });

  it("spells exclusions out", () => {
    const filters = parseFilters({ open: "on", closed: "on", archived: "on" });
    expect(filtersToSearch(filters, schema)).toBe("-statut:brouillon type:one-shot,campagne public:tout-public,16+,18+");
  });

  it("round-trips through the field", () => {
    const filters = parseFilters({ closed: "on", gm: "Kael", to: "22:00", day: "1,3", name: "Nuit", event: "9" });
    expect(read(filtersToSearch(filters, schema))).toEqual({ ...filters, page: 1 });
  });
});

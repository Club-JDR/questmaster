import { describe, expect, it } from "vitest";

import {
  apiQuery,
  defaultFilters,
  filtersToQuery,
  filtersToSearch,
  gameSearchSchema,
  isFiltered,
  parseFilters,
  searchToFilters,
} from "./games";
import { parseQuery } from "@shared/search/query";

describe("parseFilters", () => {
  it("reads the search form's query string", () => {
    const filters = parseFilters(
      { name: " dragon ", system: "3", vtt: "x", closed: "on", "16+": "on", page: "2" },
      "all",
    );
    expect(filters).toEqual({
      name: "dragon",
      system: 3,
      vtt: null,
      status: ["closed"],
      type: ["oneshot", "campaign"],
      restriction: ["16+"],
      gm: "",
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
    const filters = parseFilters(
      { gm: " Ombre ", after: "2026-12-01", before: "demain", from: "19:00", day: "6,7,9", freq: "weekly,daily" },
      "all",
    );
    expect(filters).toMatchObject({
      gm: "Ombre",
      after: "2026-12-01",
      before: null,
      fromTime: "19:00",
      weekdays: [6, 7],
      frequency: ["weekly"],
    });
  });

  it("gives each list its own defaults", () => {
    expect(defaultFilters("all").status).toEqual(["open"]);
    expect(defaultFilters("event").type).toEqual(["oneshot"]);
    expect(defaultFilters("gm").status).toEqual(["open", "closed", "archived", "draft"]);
    expect(defaultFilters("player").status).toEqual(["open", "closed", "archived", "draft"]);
  });
});

describe("filtersToQuery", () => {
  it("leaves out the groups at their defaults and page 1", () => {
    expect(filtersToQuery(defaultFilters("all"), "all")).toEqual({});
    expect(isFiltered(defaultFilters("event"), "event")).toBe(false);
  });

  it("round-trips what the visitor changed", () => {
    const filters = { ...defaultFilters("event"), type: ["campaign" as const], vtt: 2, page: 3 };
    const query = filtersToQuery(filters, "event");
    expect(query).toEqual({ vtt: "2", campaign: "on", page: "3" });
    expect(parseFilters(query, "event")).toEqual(filters);
    expect(isFiltered(filters, "event")).toBe(true);
  });

  it("treats an emptied group as its defaults", () => {
    expect(filtersToQuery({ ...defaultFilters("all"), restriction: [] }, "all")).toEqual({});
  });
});

describe("apiQuery", () => {
  it("scopes each list", () => {
    const filters = { ...defaultFilters("gm"), name: "Nuit" };
    expect(apiQuery(filters, { kind: "gm", userId: "42" })).toMatchObject({
      status: ["open", "closed", "archived", "draft"],
      name: "Nuit",
      gm_id: "42",
      player_id: undefined,
      page: undefined,
    });
    expect(apiQuery(defaultFilters("player"), { kind: "player", userId: "42" })).toMatchObject({
      player_id: "42",
      gm_id: undefined,
    });
    expect(
      apiQuery({ ...defaultFilters("event"), page: 2 }, { kind: "event", eventId: 7 }),
    ).toMatchObject({ special_event_id: 7, type: ["oneshot"], page: 2 });
  });
});

describe("the search field", () => {
  const schema = gameSearchSchema(
    { systems: [{ id: 3, name: "L'Appel de Cthulhu" } as never], vtts: [], gms: ["Ombrelune"] },
    false,
  );
  const today = new Date(2026, 10, 27);
  const read = (query: string) => searchToFilters(parseQuery(query, schema, today), "all");

  it("turns a query into the list's filters", () => {
    expect(read(`Masques -statut:ouverte type:campagne système:"l'appel de cthulhu" mj:ombre`)).toMatchObject({
      name: "Masques",
      status: ["closed", "archived"],
      type: ["campaign"],
      system: 3,
      gm: "ombre",
    });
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

  it("shows the URL's filters back as a query", () => {
    const filters = parseFilters(
      { campaign: "on", system: "3", gm: "Ombre", after: "2026-12-04", from: "19:30", day: "6", freq: "monthly" },
      "all",
    );
    expect(filtersToSearch(filters, "all", schema)).toBe(
      `type:campagne système:"L'Appel de Cthulhu" mj:Ombre après:2026-12-04 après:19h30 jour:samedi fréquence:mensuelle`,
    );
  });

  it("round-trips through the field", () => {
    const filters = parseFilters({ closed: "on", gm: "Kael", to: "22:00", day: "1,3", name: "Nuit" }, "all");
    expect(read(filtersToSearch(filters, "all", schema))).toEqual({ ...filters, page: 1 });
  });

  it("sends the schedule filters to the API", () => {
    const filters = { ...defaultFilters("all"), after: "2026-12-04", fromTime: "19:00", weekdays: [6], frequency: ["weekly" as const] };
    expect(apiQuery(filters, { kind: "all" })).toMatchObject({
      after: "2026-12-04",
      from_time: "19:00",
      weekday: ["6"],
      frequency: ["weekly"],
    });
  });
});

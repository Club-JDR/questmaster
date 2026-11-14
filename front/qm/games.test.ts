import { describe, expect, it } from "vitest";

import { apiQuery, defaultFilters, filtersToQuery, isFiltered, parseFilters } from "./games";

describe("parseFilters", () => {
  it("reads the Jinja search form's query string", () => {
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
      page: 2,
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

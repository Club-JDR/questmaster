import { describe, expect, it } from "vitest";

import {
  dateCourte,
  dateFr,
  isoDay,
  jourCourt,
  jourLong,
  moisCourt,
  numeroJour,
} from "../app/utils/format";

describe("site date formats (Europe/Paris)", () => {
  it("formats a long date", () => {
    expect(dateFr("2026-09-02T10:00:00+00:00")).toBe("2 septembre 2026");
    expect(dateFr(null)).toBe("");
  });

  it("uses the Paris calendar day, not the UTC one", () => {
    // 23:30 UTC on 31 December is already 1 January in Paris.
    expect(dateFr("2026-12-31T23:30:00Z")).toBe("1 janvier 2027");
    expect(isoDay("2026-12-31T23:30:00Z")).toBe("2027-01-01");
  });

  it("formats an agenda tile's weekday and time", () => {
    // Saturday 5 December 2026, 20:30 in Paris (UTC+1).
    expect(jourCourt("2026-12-05T19:30:00Z")).toBe("Sam. 20 h 30");
    expect(jourCourt("2026-12-04T20:00:00Z")).toBe("Ven. 21 h");
    // Summer time (UTC+2).
    expect(jourCourt("2026-07-05T18:05:00Z")).toBe("Dim. 20 h 05");
  });

  it("spells out an agenda tile's date for screen readers", () => {
    expect(jourLong("2026-12-05T19:30:00Z")).toBe("samedi 5 décembre à 20 h 30");
    expect(jourLong("2026-07-05T18:00:00Z")).toBe("dimanche 5 juillet à 20 h");
    expect(jourLong(null)).toBe("");
  });

  it("gives the tile's day and month", () => {
    expect(numeroJour("2026-11-05T12:00:00Z")).toBe("05");
    expect(moisCourt("2026-11-05T12:00:00Z")).toBe("nov.");
    expect(moisCourt("2026-02-05T12:00:00Z")).toBe("févr.");
    expect(numeroJour(undefined)).toBe("");
  });
});

describe("dateCourte", () => {
  it("gives the weekday, day, month and time in Paris", () => {
    expect(dateCourte("2026-12-05T19:30:00Z")).toBe("Sam. 5 déc. · 20 h 30");
    expect(dateCourte("2027-01-01T20:00:00Z")).toBe("Ven. 1 janv. · 21 h");
    expect(dateCourte(null)).toBe("");
  });
});

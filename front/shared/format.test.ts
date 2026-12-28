import { describe, expect, it } from "vitest";

import {
  formatAgo,
  formatCardDate,
  formatDate,
  formatLogTime,
  fromParisInput,
  hexColor,
  textColorOn,
  toParisInput,
} from "./format";

describe("formatCardDate", () => {
  it("shows the club's wall-clock time with a French day name", () => {
    // 19:30 UTC is 20:30 in Paris in winter (UTC+1), 21:30 in summer (UTC+2).
    expect(formatCardDate("2026-12-05T19:30:00+00:00")).toBe("sam. 05/12 · 20h30");
    expect(formatCardDate("2026-07-01T19:30:00+00:00")).toBe("mer. 01/07 · 21h30");
  });
});

describe("colours", () => {
  it("formats Discord colours as CSS", () => {
    expect(hexColor(0x6b4fa3)).toBe("#6b4fa3");
    expect(hexColor(0xff)).toBe("#0000ff");
    expect(hexColor(null)).toBeNull();
  });

  it("picks a readable text colour", () => {
    expect(textColorOn("#ffd700")).toBe("black");
    expect(textColorOn("#1a1033")).toBe("white");
  });
});

describe("Paris wall-clock times", () => {
  it("reads a typed time as Paris time, summer and winter", () => {
    expect(fromParisInput("2026-07-03T14:30")).toBe("2026-07-03T12:30:00.000Z");
    expect(fromParisInput("2026-12-05T21:30")).toBe("2026-12-05T20:30:00.000Z");
  });

  it("is the inverse of toParisInput, across the daylight-saving change", () => {
    for (const iso of ["2026-03-29T00:30:00.000Z", "2026-03-29T01:30:00.000Z", "2026-10-25T02:30:00.000Z"])
      expect(fromParisInput(toParisInput(iso))).toBe(iso);
  });

  it("refuses a malformed value", () => {
    expect(fromParisInput("hier")).toBeNull();
    expect(fromParisInput("")).toBeNull();
  });

  it("shows a log time to the second", () => {
    expect(formatLogTime("2026-12-05T20:30:07+00:00")).toBe("2026-12-05 21:30:07");
  });
});

describe("formatDate", () => {
  // 23:30 UTC on 31 December is already 1 January in Paris.
  const newYear = "2026-12-31T23:30:00+00:00";

  it("words an instant in the club's time zone, whatever the browser's", () => {
    expect(formatDate(newYear)).toBe("1 janvier 2027");
    expect(formatDate(newYear, "dayMonth")).toBe("1 janvier");
    expect(formatDate(newYear, "short")).toBe("1 janv. 2027");
    expect(formatDate(newYear, "numeric")).toBe("01/01/2027");
    expect(formatDate(newYear, "monthYear")).toBe("janvier 2027");
    expect(formatDate(newYear, "dayAndTime")).toBe("1 janvier à 00:30");
  });

  it("keeps a calendar date's own day", () => {
    expect(formatDate("2027-01-31")).toBe("31 janvier 2027");
  });
});

describe("formatAgo", () => {
  const now = new Date("2027-02-15T12:00:00Z");

  it("says how long ago in the largest whole unit", () => {
    expect(formatAgo("2027-02-15T08:00:00Z", now)).toBe("aujourd’hui");
    expect(formatAgo("2027-02-14T08:00:00Z", now)).toBe("hier");
    expect(formatAgo("2027-02-11T12:00:00Z", now)).toBe("il y a 4 jours");
    expect(formatAgo("2027-01-25T12:00:00Z", now)).toBe("il y a 3 semaines");
    expect(formatAgo("2026-12-01T12:00:00Z", now)).toBe("il y a 2 mois");
    expect(formatAgo("2024-12-01T12:00:00Z", now)).toBe("il y a 2 ans");
  });

  it("never reads a future instant as later", () => {
    expect(formatAgo("2027-02-16T12:00:00Z", now)).toBe("aujourd’hui");
  });
});

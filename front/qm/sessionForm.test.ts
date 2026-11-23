import { describe, expect, it } from "vitest";

import { formatDuration, parseDuration, previewSession, sessionValues, valuesFromSession } from "./sessionForm";

// Shared with the API's tests. A glob, not an import: the front's image has no tests/ to type-check it.
interface Durations {
  valid: Record<string, number>;
  invalid: string[];
}
const files = import.meta.glob<Durations>("../../tests/data/durations.json", { eager: true, import: "default" });
const durations = Object.values(files)[0]!;

const values = sessionValues("2031-12-05T20:30");

describe("parseDuration", () => {
  it.each(Object.entries(durations.valid))("reads %j", (raw, minutes) => {
    expect(parseDuration(raw)).toBe(minutes);
  });
  it.each(durations.invalid)("refuses %j", (raw) => {
    expect(parseDuration(raw)).toBeNull();
  });
});

it("formats what it parses", () => {
  expect([180, 150, 125].map(formatDuration)).toEqual(["3h", "2h30", "2h05"]);
});

describe("previewSession", () => {
  it("uses the default duration, sent only for an edited session", () => {
    expect(previewSession(values, 180, [], false)).toEqual({
      ok: true,
      summary: "vendredi 05/12/2031, 20:30 → 23:30 (3h)",
      body: { start: "2031-12-05T20:30" },
    });
    expect(previewSession(values, 150, [], true)).toMatchObject({
      body: { start: "2031-12-05T20:30", duration: "2h30" },
    });
  });

  it("takes an end time, the next day's when it is not after the start", () => {
    const preview = previewSession({ ...values, byEnd: true, end: "00:15" }, 180, [], false);
    expect(preview).toMatchObject({
      summary: "vendredi 05/12/2031, 20:30 → 00:15 le lendemain (3h45)",
      body: { start: "2031-12-05T20:30", end: "2031-12-06T00:15" },
    });
  });

  it("says why it cannot be saved", () => {
    const other = { start: "2031-12-05T21:00:00Z", end: "2031-12-05T23:00:00Z" };
    for (const wrong of [{ duration: "longue" }, { duration: "25h" }, { duration: "0h" }, { date: "" }]) {
      expect(previewSession({ ...values, ...wrong }, 180, [], false).ok).toBe(false);
    }
    expect(previewSession(values, 180, [other], false)).toMatchObject({
      message: "Cette session chevauche une autre session de la partie.",
    });
    expect(previewSession({ ...values, duration: "1h" }, 180, [other], false).ok).toBe(true);
  });

  it("starts an edit from the session's Paris time", () => {
    expect(valuesFromSession({ start: "2031-07-05T18:30:00Z" })).toMatchObject({
      date: "2031-07-05",
      start: "20:30",
    });
  });
});

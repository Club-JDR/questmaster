import { describe, expect, it } from "vitest";

import { ApiError } from "@shared/api/client";

import {
  actionError,
  archiveWarning,
  calendarLinks,
  emptySlots,
  experienceTier,
  nextSessionDefaults,
  firstReturnDay,
  seemsFinished,
  sessionBadge,
  playerStatsLines,
  sessionNudge,
  systemStatsLines,
} from "./gameDetails";

const session = (start: string, end = start) => ({ id: 1, start, end });

describe("systemStatsLines", () => {
  it("pluralises each count", () => {
    expect(systemStatsLines({ oneshots: 3, campaigns: 1, sessions: 12 })).toEqual([
      "3 OS",
      "1 campagne",
      "12 sessions jouées",
    ]);
    expect(systemStatsLines(undefined)).toEqual(["0 OS", "0 campagne", "0 session jouée"]);
  });
});

describe("experienceTier", () => {
  it("counts the sessions played on QM", () => {
    expect([0, 1, 9, 10, 42].map(experienceTier)).toEqual(["new", "some", "some", "regular", "regular"]);
  });
});

describe("playerStatsLines", () => {
  it("names the tier, the sessions on QM and the games, the zero counts left out", () => {
    expect(playerStatsLines({ oneshots: 2, campaigns: 1, sessions: 4 }, "D&D")).toEqual([
      "A déjà joué sur QM",
      "4 sessions de D&D",
      "1 campagne · 2 one-shots",
    ]);
    expect(playerStatsLines({ oneshots: 1, campaigns: 0, sessions: 1 }, "D&D")).toEqual([
      "A déjà joué sur QM",
      "1 session de D&D",
      "1 one-shot",
    ]);
    expect(playerStatsLines(undefined, "D&D")).toEqual([
      "Nouveau·elle sur ce système",
      "Pas encore de session de D&D sur QM",
    ]);
  });
});

describe("sessionNudge", () => {
  it("reminds an open-ended campaign once it has a session", () => {
    const game = { status: "open" as const, length: "10+ sessions", sessions: [session("x")] };
    expect(sessionNudge(game)).toBe("Pensez à planifier la prochaine session !");
    expect(sessionNudge({ ...game, sessions: [] })).toBeNull();
  });

  it("counts against a planned length", () => {
    const game = { status: "closed" as const, length: "3 sessions", sessions: [session("x")] };
    expect(sessionNudge(game)).toBe("1/3 sessions renseignées — pensez à planifier la suite !");
    expect(sessionNudge({ ...game, status: "archived" })).toBeNull();
    expect(sessionNudge({ ...game, paused_at: "2026-12-19T10:00:00Z" })).toBeNull();
    expect(sessionNudge({ ...game, length: "1 session" })).toBeNull();
  });
});

describe("firstReturnDay", () => {
  it("is tomorrow on the club's clock", () => {
    expect(firstReturnDay(new Date("2026-12-31T22:59:00Z"))).toBe("2027-01-01");
    expect(firstReturnDay(new Date("2026-12-31T23:00:00Z"))).toBe("2027-01-02");
  });
});

describe("seemsFinished", () => {
  const now = Date.parse("2026-12-01T12:00:00Z");
  const game = { status: "closed" as const, length: "1 session", sessions: [session("2026-11-30T20:00:00Z")] };

  it("once every planned session is over", () => {
    expect(seemsFinished(game, now)).toBe(true);
    expect(seemsFinished({ ...game, sessions: [] }, now)).toBe(false);
    expect(seemsFinished({ ...game, length: "3 sessions" }, now)).toBe(false);
    expect(seemsFinished({ ...game, length: "10+ sessions" }, now)).toBe(false);
    expect(seemsFinished({ ...game, sessions: [session("2026-12-30T20:00:00Z")] }, now)).toBe(false);
    expect(seemsFinished({ ...game, status: "archived" }, now)).toBe(false);
    expect(seemsFinished({ ...game, paused_at: "2026-12-19T10:00:00Z" }, now)).toBe(false);
  });
});

describe("archiveWarning", () => {
  it("warns on missing or extra sessions", () => {
    expect(archiveWarning("3 sessions", 1)).toContain("1/3");
    expect(archiveWarning("3 sessions", 4)).toBe("4 sessions renseignées pour 3 prévues.");
    expect(archiveWarning("3 sessions", 3)).toBeNull();
    expect(archiveWarning("20+ sessions", 2)).toContain("Seulement 2 sessions");
    expect(archiveWarning("1 session", 1)).toBeNull();
  });
});

describe("emptySlots", () => {
  const players = (n: number) => Array.from({ length: n }, (_, i) => ({ id: `${i}`, name: "", avatar: "" }));

  it("fills up to the party size", () => {
    expect(emptySlots({ party_size: 4, party_selection: false, status: "open", players: players(1) })).toBe(3);
    expect(emptySlots({ party_size: 4, party_selection: false, status: "open", players: players(5) })).toBe(0);
  });

  it("keeps a seat open while an open game picks its players", () => {
    expect(emptySlots({ party_size: 4, party_selection: true, status: "open", players: players(4) })).toBe(1);
    expect(emptySlots({ party_size: 4, party_selection: true, status: "closed", players: players(4) })).toBe(0);
  });
});

describe("sessionBadge", () => {
  const now = new Date("2026-12-01T12:00:00Z");

  it("labels past, near and later sessions", () => {
    expect(sessionBadge("2026-11-30T20:00:00Z", now)?.label).toBe("Passée");
    expect(sessionBadge("2026-12-01T20:00:00Z", now)?.label).toBe("Aujourd'hui");
    expect(sessionBadge("2026-12-02T12:00:00Z", now)?.label).toBe("Demain");
    expect(sessionBadge("2026-12-05T12:00:00Z", now)?.label).toBe("Dans 4j");
    expect(sessionBadge("2026-12-15T12:00:00Z", now)?.label).toBe("Dans 2 sem.");
    expect(sessionBadge("2027-02-01T12:00:00Z", now)).toBeNull();
  });
});

describe("nextSessionDefaults", () => {
  const now = new Date("2026-12-01T12:00:00Z");
  const base = {
    date: "2026-12-05T20:30:00Z",
    session_length: 4,
    frequency: null as "weekly" | "monthly" | null,
    sessions: [] as { id: number; start: string; end: string }[],
  };

  it("starts at the announced date while it is ahead", () => {
    // 20:30 UTC is 21:30 in Paris.
    expect(nextSessionDefaults(base, now)).toEqual({
      start: "2026-12-05T21:30",
      end: "2026-12-06T01:30",
    });
  });

  it("uses today at the announced time once it is past", () => {
    expect(nextSessionDefaults({ ...base, date: "2026-10-01T19:00:00Z" }, now).start).toBe(
      "2026-12-01T21:00",
    );
  });

  it("follows a regular campaign's rhythm, keeping the wall-clock time across DST", () => {
    const game = {
      ...base,
      frequency: "weekly" as const,
      // 21:00 in Paris, summer time.
      sessions: [session("2026-10-21T19:00:00Z"), session("2026-10-14T19:00:00Z")],
    };
    expect(nextSessionDefaults(game, now).start).toBe("2026-10-28T21:00");
    expect(nextSessionDefaults({ ...game, frequency: "monthly" }, now).start).toBe(
      "2026-11-21T21:00",
    );
  });
});

describe("calendarLinks", () => {
  const links = calendarLinks({
    title: "La Nuit, des Dés",
    description: "oneshot - Notsag",
    start: "2026-12-05T20:30:00+00:00",
    end: "2026-12-06T00:30:00+00:00",
    url: "https://qm.example/annonces/nuit/",
  });

  it("builds Google and Outlook links in UTC", () => {
    expect(links.google).toContain("dates=20261205T203000Z%2F20261206T003000Z");
    expect(links.outlook).toContain("startdt=2026-12-05T20%3A30%3A00.000Z");
  });

  it("builds an escaped .ics file", () => {
    const ics = decodeURIComponent(links.ics.split(",").slice(1).join(","));
    expect(ics).toContain("DTSTART:20261205T203000Z");
    expect(ics).toContain("SUMMARY:La Nuit\\, des Dés");
  });
});

describe("actionError", () => {
  it("words known codes, with per-action overrides", () => {
    const full = new ApiError(409, "GAME_FULL", "Game is full.");
    expect(actionError(full, "x")).toBe("La partie est complète.");
    expect(actionError(full, "x", { GAME_FULL: "Plus de place." })).toBe("Plus de place.");
    expect(actionError(new ApiError(400, "WHATEVER", ""), "Échec.")).toBe("Échec.");
    expect(actionError(new Error("network"), "Échec.")).toBe("Échec.");
  });
});

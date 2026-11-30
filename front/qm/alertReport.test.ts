import { describe, expect, it } from "vitest";

import { ALERT_TEMPLATES, alertBody, defaultSessionId, isUntouched, targetsFor, templatesFor } from "./alertReport";

const GM = { id: "1", name: "MJ", avatar: "" };
const ANNA = { id: "2", name: "Anna", avatar: "" };
const BOB = { id: "3", name: "Bob", avatar: "" };
const session = (id: number, start: string) => ({ id, start, end: start });
const TABLE = {
  gm: GM,
  players: [ANNA, BOB],
  sessions: [session(1, "2026-11-01T19:00:00Z"), session(2, "2026-11-15T19:00:00Z"), session(3, "2026-12-20T19:00:00Z")],
};
const byReason = (reason: string) => ALERT_TEMPLATES.find((t) => t.reason === reason)!;

describe("alertReport", () => {
  it("leaves the reporter out of the people concerned", () => {
    expect(targetsFor(byReason("behaviour"), TABLE, ANNA.id).map((p) => p.id)).toEqual(["1", "3"]);
    expect(targetsFor(byReason("absence"), TABLE, GM.id).map((p) => p.id)).toEqual(["2", "3"]);
    expect(targetsFor(byReason("listing"), TABLE, ANNA.id)).toEqual([]);
  });

  it("gives the GM no template about the GM, and none needing a player at an empty table", () => {
    const forGm = templatesFor("gm", TABLE, GM.id).map((t) => t.reason);
    expect(forGm).not.toContain("gm_issue");
    expect(forGm).not.toContain("cancelled");
    const alone = templatesFor("gm", { ...TABLE, players: [] }, GM.id).map((t) => t.reason);
    expect(alone).not.toContain("absence");
    expect(alone).toContain("other");
    expect(templatesFor("player", TABLE, ANNA.id).map((t) => t.reason)).toContain("gm_issue");
  });

  it("picks the last session started, else the next one", () => {
    expect(defaultSessionId(TABLE.sessions, new Date("2026-11-30T00:00:00Z"))).toBe(2);
    expect(defaultSessionId(TABLE.sessions, new Date("2026-01-01T00:00:00Z"))).toBe(1);
    expect(defaultSessionId([])).toBeNull();
  });

  it("lets a template replace only an empty or untouched message", () => {
    expect(isUntouched("  ")).toBe(true);
    expect(isUntouched(byReason("absence").text)).toBe(true);
    expect(isUntouched("Mes propres mots")).toBe(false);
  });

  it("sends the message trimmed and no empty person", () => {
    expect(alertBody({ reason: null, targetId: "", sessionId: null, message: " Souci " })).toEqual({
      message: "Souci",
      reason: null,
      target_id: null,
      session_id: null,
    });
  });
});

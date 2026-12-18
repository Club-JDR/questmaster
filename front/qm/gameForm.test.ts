import { describe, expect, it } from "vitest";

import {
  canMoveFirstSession,
  defaultGameDate,
  isPastDate,
  normalizeImgur,
  savedMessage,
  toPayload,
  upcomingFirstSession,
  valuesFromDefaults,
  valuesFromGame,
  type GameDetail,
  type GameFormDefaults,
} from "./gameForm";

const DEFAULTS: GameFormDefaults = {
  type: "campaign",
  system_id: 3,
  vtt_id: null,
  session_length: 4,
  party_size: 5,
  party_selection: true,
  xp: "beginners",
  characters: "pregen",
  ambience: ["serious"],
  description: "## Pitch",
  complement: "",
};

function game(overrides: Partial<GameDetail> = {}): GameDetail {
  return {
    id: 1,
    slug: "la-nuit",
    name: "La Nuit",
    type: "oneshot",
    status: "draft",
    length: "2 sessions",
    gm_id: "9",
    system_id: 3,
    vtt_id: 2,
    special_event_id: null,
    description: "Desc",
    restriction: "16+",
    restriction_tags: "gore",
    party_size: 4,
    party_selection: false,
    candidate_limit: null,
    open_to_viewers: true,
    date: "2031-07-01T18:30:00+00:00",
    frequency: "weekly",
    img: "https://i.imgur.com/a.webp",
    xp: "seasoned",
    characters: "self",
    session_length: 3.5,
    classification: { action: 2, horror: 1 },
    ambience: ["epic"],
    complement: "Notes",
    ...overrides,
  } as GameDetail;
}

describe("starting values", () => {
  it("starts a new game from the defaults, today at 20:30 Paris time", () => {
    const now = new Date("2026-11-15T23:30:00Z"); // already the 16th in Paris
    const values = valuesFromDefaults(DEFAULTS, now);
    expect(values).toMatchObject({
      name: "",
      kind: "campaign",
      system: "3",
      vtt: "",
      date: "2026-11-16T20:30",
      partySize: 5,
      partySelection: true,
      description: "## Pitch",
      restriction: "all",
      classification: { action: 0, investigation: 0, interaction: 0, horror: 0 },
    });
    expect(defaultGameDate(now)).toBe("2026-11-16T20:30");
  });

  it("edits a game with its own values, its date in Paris time", () => {
    const values = valuesFromGame(game());
    expect(values).toMatchObject({
      kind: "oneshot",
      vtt: "2",
      date: "2031-07-01T20:30",
      xp: "seasoned",
      restrictionTags: "gore",
      classification: { action: 2, investigation: 0, interaction: 0, horror: 1 },
      complement: "Notes",
    });
  });

  it("selects a special event's radio", () => {
    expect(valuesFromGame(game({ special_event_id: 7 })).kind).toBe("event-7");
  });
});

describe("toPayload", () => {
  it("sends the applicant limit only with the selection", () => {
    const values = { ...valuesFromGame(game({ party_selection: true, candidate_limit: 20 })) };
    expect(toPayload(values).candidate_limit).toBe(20);
    expect(toPayload({ ...values, candidateLimit: "" }).candidate_limit).toBeNull();
    expect(toPayload({ ...values, partySelection: false }).candidate_limit).toBeNull();
  });

  it("sends a special event as a one-shot with its id", () => {
    const body = toPayload({ ...valuesFromGame(game()), kind: "event-7" });
    expect(body.type).toBe("oneshot");
    expect(body.special_event_id).toBe(7);
  });

  it("sends ids as numbers and empty optional fields as null", () => {
    const values = { ...valuesFromDefaults(DEFAULTS), name: "  Nom  ", vtt: "", frequency: "", img: " " };
    const body = toPayload(values);
    expect(body).toMatchObject({
      name: "Nom",
      type: "campaign",
      special_event_id: null,
      system_id: 3,
      vtt_id: null,
      frequency: null,
      img: null,
      complement: null,
      restriction_tags: null,
    });
  });
});

describe("rules", () => {
  const now = new Date("2026-11-15T12:00:00Z"); // 13:00 in Paris

  it("tells a past start date, in Paris time", () => {
    expect(isPastDate("2026-11-15T12:30", now)).toBe(true);
    expect(isPastDate("2026-11-15T13:30", now)).toBe(false);
    expect(isPastDate("", now)).toBe(false);
  });

  it("rewrites an imgur page link only", () => {
    expect(normalizeImgur("https://imgur.com/AbC123")).toBe("https://i.imgur.com/AbC123.webp");
    expect(normalizeImgur("https://imgur.com/gallery")).toBe("https://imgur.com/gallery");
    expect(normalizeImgur("https://imgur.com/a/xyz")).toBe("https://imgur.com/a/xyz");
    expect(normalizeImgur("https://i.imgur.com/AbC123.png")).toBe("https://i.imgur.com/AbC123.png");
  });

  it("words what was saved like the views did", () => {
    expect(savedMessage("new", "draft", "X")).toBe("Annonce X enregistrée.");
    expect(savedMessage("clone", "open", "X")).toMatch(/^Annonce X postée\. Le salon Discord/);
    expect(savedMessage("edit", "draft", "X")).toBe("Annonce modifiée.");
    expect(savedMessage("edit", "open-silent", "X")).toMatch(/^Annonce modifiée et ouverte\./);
    expect(savedMessage("branch", "open-silent", "X")).toBe("One-shot « X » créé.");
  });
});

describe("the first session", () => {
  const now = new Date("2031-06-01T10:00:00Z");
  const at = (start: string) => ({ id: 1, game_id: 1, start, end: start }) as NonNullable<GameDetail["sessions"]>[number];
  const open = (...starts: string[]) => game({ status: "open", sessions: starts.map(at) });

  it("may move while it is to come, by default when at the announced date", () => {
    const later = "2031-08-01T18:30:00+00:00";
    expect(upcomingFirstSession(open(later, "2031-07-01T18:30:00+00:00"), now)).toEqual({
      start: "2031-07-01T20:30",
      aligned: true,
    });
    expect(upcomingFirstSession(open(later), now)?.aligned).toBe(false);
    expect(upcomingFirstSession(open(later, "2031-05-01T18:30:00+00:00"), now)).toBeNull();
    expect(upcomingFirstSession(open(), now)).toBeNull();
    expect(upcomingFirstSession(game({ status: "archived", sessions: [at(later)] }), now)).toBeNull();
  });

  it("is offered for another date, to come", () => {
    const session = { start: "2031-07-01T20:30", aligned: false };
    const offered = (date: string) => canMoveFirstSession(session, date, "2031-06-20T20:30", now);
    expect(offered("2031-07-08T20:30")).toBe(true);
    expect(offered("2031-06-20T20:30")).toBe(false);
    expect(offered("2031-07-01T20:30")).toBe(false);
    expect(offered("2031-05-01T20:30")).toBe(false);
    expect(offered("")).toBe(false);
    expect(canMoveFirstSession(null, "2031-07-08T20:30", "", now)).toBe(false);
  });
});

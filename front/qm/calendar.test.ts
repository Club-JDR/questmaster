import { describe, expect, it, vi } from "vitest";

import { fetchEntries, isMobile, layoutFor, toEntry } from "./calendar";

const apiGet = vi.fn();

vi.mock("@shared/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@shared/api/client")>()),
  apiGet: (...args: unknown[]) => apiGet(...args),
}));

const EVENT = {
  id: 12,
  title: "Les Masques",
  start: "2026-12-05T20:30:00",
  end: "2026-12-05T23:59:59",
  color: "#4c8edf",
  type: "campaign" as const,
  game_slug: "les-masques-notsag",
};

describe("calendar", () => {
  it("turns a session into an event linking to its game", () => {
    expect(toEntry(EVENT)).toEqual({
      id: "12",
      title: "Les Masques",
      start: EVENT.start,
      end: EVENT.end,
      color: "#4c8edf",
      className: "event-campaign",
      url: "/annonces/les-masques-notsag/",
    });
    expect(toEntry({ ...EVENT, type: "oneshot" }).className).toBe("event-oneshot");
  });

  it("asks the API for the visible range", async () => {
    apiGet.mockResolvedValue([EVENT]);
    const entries = await fetchEntries({ startStr: "2026-11-30", endStr: "2027-01-11" });
    expect(apiGet).toHaveBeenCalledWith(
      "/calendar/events/",
      {},
      { start: "2026-11-30", end: "2027-01-11" },
    );
    expect(entries).toHaveLength(1);
  });

  it("is a list on narrow screens", () => {
    expect(isMobile(500)).toBe(true);
    expect(layoutFor(true).initialView).toBe("listMonth");
    expect(layoutFor(false).headerToolbar.right).toBe("dayGridMonth,listMonth");
  });
});

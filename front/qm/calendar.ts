/** The club calendar's data and layout rules (rendering: `calendarView.ts`). */

import { apiGet, type Schemas } from "@shared/api/client";

export const MOBILE_MAX_WIDTH = 768;

/** Below this width the calendar is a list (a month grid does not fit). */
export const isMobile = (width: number) => width < MOBILE_MAX_WIDTH;

/** Toolbar and initial view for the screen width. */
export function layoutFor(mobile: boolean) {
  return {
    initialView: mobile ? "listMonth" : "dayGridMonth",
    headerToolbar: mobile
      ? { left: "prev,next", center: "title", right: "listMonth" }
      : { left: "prev,next today", center: "title", right: "dayGridMonth,listMonth" },
  };
}

/** A visible range, as FullCalendar gives it. */
export interface CalendarRange {
  startStr: string;
  endStr: string;
}

export interface CalendarEntry {
  id: string;
  title: string;
  start: string;
  end: string;
  color: string;
  className: string;
  url: string;
}

/** A session as a FullCalendar event, linking to its game's page. */
export function toEntry(event: Schemas["CalendarEvent"]): CalendarEntry {
  return {
    id: String(event.id),
    title: event.title,
    start: event.start,
    end: event.end,
    color: event.color,
    className: event.type === "oneshot" ? "event-oneshot" : "event-campaign",
    url: `/annonces/${encodeURIComponent(event.game_slug)}/`,
  };
}

/**
 * The sessions of a date range (FullCalendar's `events` source).
 *
 * @param range - The visible range, as FullCalendar gives it.
 * @returns The range's sessions as calendar entries.
 */
export async function fetchEntries(range: CalendarRange): Promise<CalendarEntry[]> {
  const events = await apiGet("/calendar/events/", {}, { start: range.startStr, end: range.endStr });
  return events.map(toEntry);
}

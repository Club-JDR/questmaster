/** The club calendar's FullCalendar instance, for the page and the embeddable widget. */
import { Calendar, type CalendarOptions } from "fullcalendar";
import dayGridPlugin from "fullcalendar/daygrid";
import listPlugin from "fullcalendar/list";
import frLocale from "fullcalendar/locales/fr";
import classicThemePlugin from "fullcalendar/themes/classic";

import "fullcalendar/skeleton.css";
import "fullcalendar/themes/classic/theme.css";
import "fullcalendar/themes/classic/palette.css";
import "../../assets/css/calendar-theme.css";

import type { Schemas } from "@shared/api/client";

import { isMobile, layoutFor, toEntry, type CalendarEntry, type CalendarRange } from "./calendar";

/**
 * The sessions of a range, as an anonymous visitor: an embedded page has no use
 * for the visitor's session, and must not renew it.
 *
 * @param range - The visible range, as FullCalendar gives it.
 * @returns The range's sessions as calendar entries.
 * @throws {Error} On a non-2xx answer.
 */
export async function fetchPublicEntries(range: CalendarRange): Promise<CalendarEntry[]> {
  const query = new URLSearchParams({ start: range.startStr, end: range.endStr });
  const response = await fetch(`/api/v1/calendar/events/?${query}`, { credentials: "omit" });
  if (!response.ok) throw new Error(`Calendar events: HTTP ${response.status}`);
  return ((await response.json()) as Schemas["CalendarEvent"][]).map(toEntry);
}

/**
 * Render the calendar: a month grid on wide screens, a list on narrow ones.
 *
 * @param element - Where to render it.
 * @param fetchRange - Loads a range's entries.
 * @param options - FullCalendar options to add.
 * @returns Removes the calendar.
 */
export function createCalendar(
  element: HTMLElement,
  fetchRange: (range: CalendarRange) => Promise<CalendarEntry[]>,
  options: CalendarOptions = {},
): () => void {
  let mobile = isMobile(window.innerWidth);
  const calendar = new Calendar(element, {
    plugins: [dayGridPlugin, listPlugin, classicThemePlugin],
    ...layoutFor(mobile),
    buttons: {
      today: { text: "Aujourd'hui" },
      dayGridMonth: { text: "Mois" },
      listMonth: { text: "Liste" },
    },
    locale: frLocale,
    timeZone: "local",
    contentHeight: "auto",
    events: (range, success, failure) => {
      fetchRange(range).then(success, failure);
    },
    ...options,
  });
  calendar.render();

  function onResize(): void {
    const now = isMobile(window.innerWidth);
    if (now === mobile) return;
    mobile = now;
    const layout = layoutFor(mobile);
    calendar.changeView(layout.initialView);
    calendar.setOption("headerToolbar", layout.headerToolbar);
  }
  window.addEventListener("resize", onResize);

  return () => {
    window.removeEventListener("resize", onResize);
    calendar.destroy();
  };
}

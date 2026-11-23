/**
 * The embeddable calendar (`/calendrier/widget/`, an iframe on other sites):
 * the club calendar without the app around it, always as an anonymous visitor.
 */
import "./widget.css";

import { createCalendar, fetchPublicEntries } from "../../calendarView";

const element = document.getElementById("month-games-calendar");
if (element) {
  createCalendar(element, fetchPublicEntries, {
    // Out of the embedding page's frame.
    eventClick: (info) => {
      info.jsEvent.preventDefault();
      if (info.event.url) window.open(info.event.url, "_blank", "noopener");
    },
  });
}

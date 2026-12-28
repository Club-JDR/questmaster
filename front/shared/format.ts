/**
 * Display helpers:
 * dates in Europe/Paris with French names, and Discord colours.
 */

const CLUB_TIME_ZONE = "Europe/Paris";

const shortDate = new Intl.DateTimeFormat("fr-FR", {
  timeZone: CLUB_TIME_ZONE,
  weekday: "short",
  day: "2-digit",
  month: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

/**
 * A game card's date: weekday, DD/MM, HHhMM.
 *
 * @param iso - An ISO 8601 instant (the API's dates are aware).
 * @returns E.g. "sam. 05/12 · 21h30", in the club's time zone.
 */
export function formatCardDate(iso: string): string {
  const parts = Object.fromEntries(
    shortDate.formatToParts(new Date(iso)).map((part) => [part.type, part.value]),
  );
  return `${parts.weekday} ${parts.day}/${parts.month} · ${parts.hour}h${parts.minute}`;
}

/** French dates in the club's time zone, by how much of the date they show. */
const dateFormats = {
  dayMonth: new Intl.DateTimeFormat("fr-FR", { timeZone: CLUB_TIME_ZONE, day: "numeric", month: "long" }),
  long: new Intl.DateTimeFormat("fr-FR", {
    timeZone: CLUB_TIME_ZONE,
    day: "numeric",
    month: "long",
    year: "numeric",
  }),
  short: new Intl.DateTimeFormat("fr-FR", {
    timeZone: CLUB_TIME_ZONE,
    day: "numeric",
    month: "short",
    year: "numeric",
  }),
  numeric: new Intl.DateTimeFormat("fr-FR", {
    timeZone: CLUB_TIME_ZONE,
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  }),
  monthYear: new Intl.DateTimeFormat("fr-FR", { timeZone: CLUB_TIME_ZONE, month: "long", year: "numeric" }),
  dayAndTime: new Intl.DateTimeFormat("fr-FR", {
    timeZone: CLUB_TIME_ZONE,
    day: "numeric",
    month: "long",
    hour: "2-digit",
    minute: "2-digit",
  }),
};

/** An instant, or a calendar date (`YYYY-MM-DD`, read at noon so no time zone moves its day). */
function toDate(value: string): Date {
  return new Date(/^\d{4}-\d{2}-\d{2}$/.test(value) ? `${value}T12:00:00Z` : value);
}

/**
 * A date as French words, in the club's time zone.
 *
 * @param value - An ISO 8601 instant or calendar date.
 * @param style - `dayMonth` « 24 décembre », `long` « 24 décembre 2027 », `short`
 *   « 24 déc. 2027 », `numeric` « 24/12/2027 », `monthYear` « décembre 2027 »,
 *   `dayAndTime` « 24 décembre à 18:00 ».
 * @returns The formatted date.
 */
export function formatDate(value: string, style: keyof typeof dateFormats = "long"): string {
  return dateFormats[style].format(toDate(value));
}

const relativeTime = new Intl.RelativeTimeFormat("fr-FR", { numeric: "auto" });
const DAY_MS = 86_400_000;

/**
 * How long ago an instant was, in the largest whole unit (days, weeks, months, years).
 *
 * @param iso - An ISO 8601 instant in the past.
 * @param now - The reference time (defaults to now).
 * @returns E.g. « hier », « il y a 3 semaines », « le mois dernier ».
 */
export function formatAgo(iso: string, now: Date = new Date()): string {
  const days = Math.max(0, Math.floor((now.getTime() - new Date(iso).getTime()) / DAY_MS));
  if (days < 7) return relativeTime.format(-days, "day");
  if (days < 30) return relativeTime.format(-Math.floor(days / 7), "week");
  if (days < 365) return relativeTime.format(-Math.floor(days / 30), "month");
  return relativeTime.format(-Math.floor(days / 365), "year");
}

/**
 * A Discord colour as CSS.
 *
 * @param color - 0xRRGGBB as an integer, or null.
 * @returns "#rrggbb", or null.
 */
export function hexColor(color: number | null | undefined): string | null {
  return color == null ? null : `#${color.toString(16).padStart(6, "0")}`;
}

/**
 * A colour input's value as a Discord colour (`hexColor`'s reverse).
 *
 * @param hex - "#rrggbb".
 * @returns 0xRRGGBB as an integer, or null when empty or malformed.
 */
export function parseHexColor(hex: string): number | null {
  return /^#[0-9a-f]{6}$/i.test(hex) ? Number.parseInt(hex.slice(1), 16) : null;
}

/**
 * Black or white text over a colour, by its brightness.
 *
 * @param hex - "#rrggbb".
 * @returns "black" on light colours, "white" on dark ones.
 */
export function textColorOn(hex: string): "black" | "white" {
  const value = Number.parseInt(hex.slice(1), 16);
  const [r, g, b] = [(value >> 16) & 255, (value >> 8) & 255, value & 255];
  return (r * 299 + g * 587 + b * 114) / 1000 > 128 ? "black" : "white";
}

const wallClock = new Intl.DateTimeFormat("fr-FR", {
  timeZone: CLUB_TIME_ZONE,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hourCycle: "h23",
});

const longDay = new Intl.DateTimeFormat("fr-FR", {
  timeZone: CLUB_TIME_ZONE,
  weekday: "long",
});

interface WallClock {
  year: string;
  month: string;
  day: string;
  hour: string;
  minute: string;
  second: string;
}

function parisParts(iso: string): WallClock {
  const parts: Record<string, string> = {};
  for (const part of wallClock.formatToParts(new Date(iso))) parts[part.type] = part.value;
  return {
    year: parts.year ?? "",
    month: parts.month ?? "",
    day: parts.day ?? "",
    hour: parts.hour ?? "",
    minute: parts.minute ?? "",
    second: parts.second ?? "",
  };
}

/**
 * An instant as the club's wall-clock time, for a `datetime-local` input and
 * the sessions API (offset-less values are Europe/Paris time).
 *
 * @param iso - An ISO 8601 instant.
 * @returns E.g. "2026-12-05T21:30".
 */
export function toParisInput(iso: string): string {
  const { year, month, day, hour, minute } = parisParts(iso);
  return `${year}-${month}-${day}T${hour}:${minute}`;
}

/**
 * The instant a club wall-clock time stands for (the inverse of
 * `toParisInput`), for an API that reads offset-less values as UTC.
 *
 * @param local - A `datetime-local` value in Europe/Paris, e.g. "2026-12-05T21:30".
 * @returns The ISO 8601 instant, e.g. "2026-12-05T20:30:00.000Z"; null when malformed.
 */
export function fromParisInput(local: string): string | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(local);
  if (!match) return null;
  const [year, month, day, hour, minute, second] = match.slice(1).map((part) => Number(part ?? 0));
  const wanted = Date.UTC(year!, month! - 1, day!, hour!, minute!, second!);
  // Paris is ahead of UTC: take the offset at the guess, then once more in case
  // the guess fell on the other side of a daylight-saving change.
  let instant = wanted;
  for (let pass = 0; pass < 2; pass++) {
    const shown = parisParts(new Date(instant).toISOString());
    const asUtc = Date.UTC(
      Number(shown.year),
      Number(shown.month) - 1,
      Number(shown.day),
      Number(shown.hour),
      Number(shown.minute),
      Number(shown.second),
    );
    instant += wanted - asUtc;
  }
  return new Date(instant).toISOString();
}

/**
 * A log record's time: YYYY-MM-DD HH:MM:SS.
 *
 * @param iso - An ISO 8601 instant.
 * @returns E.g. "2026-12-05 21:30:07", in the club's time zone.
 */
export function formatLogTime(iso: string): string {
  const { year, month, day, hour, minute, second } = parisParts(iso);
  return `${year}-${month}-${day} ${hour}:${minute}:${second}`;
}

/**
 * A session's day: weekday, DD/MM/YYYY.
 *
 * @param iso - An ISO 8601 instant.
 * @returns E.g. "samedi 05/12/2026".
 */
export function formatSessionDay(iso: string): string {
  const { year, month, day } = parisParts(iso);
  return `${longDay.format(new Date(iso))} ${day}/${month}/${year}`;
}

/**
 * A time of day in the club's time zone.
 *
 * @param iso - An ISO 8601 instant.
 * @returns E.g. "21:30".
 */
export function formatTime(iso: string): string {
  const { hour, minute } = parisParts(iso);
  return `${hour}:${minute}`;
}

/**
 * A short date and time: DD/MM HH:MM.
 *
 * @param iso - An ISO 8601 instant.
 * @returns E.g. "05/12 21:30".
 */
export function formatShortDateTime(iso: string): string {
  const { month, day, hour, minute } = parisParts(iso);
  return `${day}/${month} ${hour}:${minute}`;
}

/**
 * An instant the API sends without an offset because its column is naive UTC
 * (e.g. `not_player_as_of`, a Discord message's `sent_at`).
 *
 * @param stored - The value as the API sends it.
 * @returns An ISO 8601 instant (values carrying an offset are kept).
 */
export function fromNaiveUtc(stored: string): string {
  return /(Z|[+-]\d{2}:\d{2})$/.test(stored) ? stored : `${stored}Z`;
}

/**
 * Display helpers the Jinja templates get from filters (`qm/views/filters.py`):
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
 * A game card's date, like Jinja's `format_datetime('%a %d/%m · %Hh%M')`.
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

/**
 * A Discord colour as CSS (Jinja's `hex_color`).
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
 * Black or white text over a colour, by its brightness (Jinja's `text_color`).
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
 * A session's day, like Jinja's `format_datetime('%A %d/%m/%Y')`.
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
 * A short date and time, like Jinja's `format_datetime('%d/%m %H:%M')`.
 *
 * @param iso - An ISO 8601 instant.
 * @returns E.g. "05/12 21:30".
 */
export function formatShortDateTime(iso: string): string {
  const { month, day, hour, minute } = parisParts(iso);
  return `${day}/${month} ${hour}:${minute}`;
}

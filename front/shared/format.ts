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

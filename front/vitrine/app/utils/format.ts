/**
 * French dates for the public site:
 * always in the club's time zone, names independent of the runtime's locale
 * data (same lists as `core/utils/dates.py`).
 */

const CLUB_TIME_ZONE = "Europe/Paris";

const MOIS = [
  "janvier",
  "février",
  "mars",
  "avril",
  "mai",
  "juin",
  "juillet",
  "août",
  "septembre",
  "octobre",
  "novembre",
  "décembre",
] as const;
const MOIS_ABREGES = [
  "janv.",
  "févr.",
  "mars",
  "avr.",
  "mai",
  "juin",
  "juil.",
  "août",
  "sept.",
  "oct.",
  "nov.",
  "déc.",
] as const;
// Capitalised for the agenda tiles ("Sam. 20 h 30"), Sunday first like getUTCDay().
const JOURS_COURTS = ["Dim.", "Lun.", "Mar.", "Mer.", "Jeu.", "Ven.", "Sam."] as const;
const JOURS = ["dimanche", "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"] as const;

const parts = new Intl.DateTimeFormat("en-GB", {
  timeZone: CLUB_TIME_ZONE,
  year: "numeric",
  month: "numeric",
  day: "numeric",
  hour: "numeric",
  minute: "numeric",
  hourCycle: "h23",
});

interface ParisDate {
  year: number;
  month: number; // 1-12
  day: number;
  hour: number;
  minute: number;
  weekday: number; // 0 = Sunday
}

function paris(iso: string): ParisDate {
  const values: Record<string, number> = {};
  for (const part of parts.formatToParts(new Date(iso))) {
    if (part.type !== "literal") values[part.type] = Number(part.value);
  }
  const date = {
    year: values.year ?? 0,
    month: values.month ?? 1,
    day: values.day ?? 1,
    hour: values.hour ?? 0,
    minute: values.minute ?? 0,
  };
  return { ...date, weekday: new Date(Date.UTC(date.year, date.month - 1, date.day)).getUTCDay() };
}

/**
 * "2 septembre 2026" (`date_fr`).
 *
 * @param iso - An ISO 8601 instant, or null.
 * @returns The date in Paris, or "" for null.
 */
export function dateFr(iso: string | null | undefined): string {
  if (!iso) return "";
  const { day, month, year } = paris(iso);
  return `${day} ${MOIS[month - 1]} ${year}`;
}

/**
 * The calendar day in Paris, for a `<time datetime>` attribute.
 *
 * @param iso - An ISO 8601 instant, or null.
 * @returns E.g. "2026-09-02", or "" for null.
 */
export function isoDay(iso: string | null | undefined): string {
  if (!iso) return "";
  const { day, month, year } = paris(iso);
  return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

/**
 * Short weekday and time, "Sam. 20 h 30", "Ven. 21 h" (`jour_court`).
 *
 * @param iso - An ISO 8601 instant, or null.
 * @returns The day and time in Paris, or "" for null.
 */
export function jourCourt(iso: string | null | undefined): string {
  if (!iso) return "";
  const date = paris(iso);
  return `${JOURS_COURTS[date.weekday]} ${heure(date)}`;
}

/**
 * Short weekday, day, month and time, "Sam. 5 déc. · 20 h 30": a session's
 * date in a list without a day hexagon.
 *
 * @param iso - An ISO 8601 instant, or null.
 * @returns The date and time in Paris, or "" for null.
 */
export function dateCourte(iso: string | null | undefined): string {
  if (!iso) return "";
  const date = paris(iso);
  return `${JOURS_COURTS[date.weekday]} ${date.day} ${MOIS_ABREGES[date.month - 1]} · ${heure(date)}`;
}

/**
 * The full day and time, "samedi 5 décembre à 20 h 30": what a screen reader
 * says for an agenda tile, whose day and month hexagon is decorative.
 *
 * @param iso - An ISO 8601 instant, or null.
 * @returns The day and time in Paris, or "" for null.
 */
export function jourLong(iso: string | null | undefined): string {
  if (!iso) return "";
  const date = paris(iso);
  return `${JOURS[date.weekday]} ${date.day} ${MOIS[date.month - 1]} à ${heure(date)}`;
}

function heure({ hour, minute }: ParisDate): string {
  return minute === 0 ? `${hour} h` : `${hour} h ${String(minute).padStart(2, "0")}`;
}

/**
 * Two-digit day of the month, "05" (`numero_jour`).
 *
 * @param iso - An ISO 8601 instant, or null.
 * @returns The day in Paris, or "" for null.
 */
export function numeroJour(iso: string | null | undefined): string {
  if (!iso) return "";
  return String(paris(iso).day).padStart(2, "0");
}

/**
 * Abbreviated month, "nov." (`mois_court`).
 *
 * @param iso - An ISO 8601 instant, or null.
 * @returns The month in Paris, or "" for null.
 */
export function moisCourt(iso: string | null | undefined): string {
  if (!iso) return "";
  return MOIS_ABREGES[paris(iso).month - 1] ?? "";
}

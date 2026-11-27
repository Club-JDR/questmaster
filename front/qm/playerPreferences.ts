/**
 * A member's player preferences (`/users/me/player-preferences/`): what the
 * game list's « Mes envies » and « Dans mes dispos » (`?fit=`) read. The
 * systems are the member's player interests, the ones the system pages show.
 *
 * The availability is up to two time windows a weekday (Paris time): a
 * session fits one when it starts on that day from its start and ends by its
 * end; an end at or before the start runs past midnight. The end defaults to
 * midnight.
 */

import type { Schemas } from "@shared/api/client";

export type PlayerPreferences = Schemas["PlayerPreferences"];

export const WEEKDAYS = [
  [1, "Lundi"],
  [2, "Mardi"],
  [3, "Mercredi"],
  [4, "Jeudi"],
  [5, "Vendredi"],
  [6, "Samedi"],
  [7, "Dimanche"],
] as const;

/** At most this many windows a day (the API's limit). */
export const WINDOWS_PER_DAY = 2;

/** A window's end when none is given. */
export const MIDNIGHT = "00:00";

export interface Window {
  start: string;
  end: string;
}

/** The windows offered when one is added: the evening first, then the afternoon. */
export const NEW_WINDOWS: readonly Window[] = [
  { start: "20:00", end: MIDNIGHT },
  { start: "14:00", end: "18:00" },
];

/** What the form edits: the windows of each weekday (1 = Monday). */
export interface PlayerPreferenceValues {
  systemIds: number[];
  ambiences: string[];
  vttIds: number[];
  windows: Record<number, Window[]>;
}

function emptyWeek(): Record<number, Window[]> {
  return Object.fromEntries(WEEKDAYS.map(([day]) => [day, [] as Window[]]));
}

export function toValues(saved: PlayerPreferences): PlayerPreferenceValues {
  const windows = emptyWeek();
  for (const { weekday, start, end } of saved.availability) windows[weekday]?.push({ start, end });
  return {
    systemIds: [...saved.system_ids],
    ambiences: [...saved.ambiences],
    vttIds: [...saved.vtt_ids],
    windows,
  };
}

/** A window to add to a day: the first of `NEW_WINDOWS` it does not have yet. */
export function newWindow(day: readonly Window[]): Window {
  const fresh = NEW_WINDOWS.find((window) => !day.some((other) => other.start === window.start));
  return { ...(fresh ?? NEW_WINDOWS[0]!) };
}

/** Whether a window ends after midnight (its end before its start, midnight itself aside). */
export function pastMidnight(window: Window): boolean {
  return Boolean(window.start && window.end) && window.end !== MIDNIGHT && window.end <= window.start;
}

/** The days whose windows cannot be saved (no start, or the end equal to it; an empty end is midnight). */
export function invalidDays(values: PlayerPreferenceValues): string[] {
  return WEEKDAYS.filter(([day]) =>
    (values.windows[day] ?? []).some((window) => !window.start || window.start === (window.end || MIDNIGHT)),
  ).map(([, label]) => label);
}

/** A window as minutes from its day's midnight; an end at or before the start is the next day's. */
function minutes(window: Window): [number, number] {
  const read = (time: string) => Number(time.slice(0, 2)) * 60 + Number(time.slice(3, 5));
  const start = read(window.start);
  const end = read(window.end || MIDNIGHT);
  return [start, end > start ? end : end + 24 * 60];
}

/** Whether some windows of a day overlap (touching ends do not). */
export function overlapping(day: readonly Window[]): boolean {
  const spans = day.filter((window) => window.start).map(minutes);
  return spans.some(([start, end], index) =>
    spans.slice(index + 1).some(([otherStart, otherEnd]) => start < otherEnd && otherStart < end),
  );
}

/** The days whose windows overlap. */
export function overlappingDays(values: PlayerPreferenceValues): string[] {
  return WEEKDAYS.filter(([day]) => overlapping(values.windows[day] ?? [])).map(([, label]) => label);
}

/** The `PUT` body. */
export function toBody(values: PlayerPreferenceValues): Schemas["PlayerPreferencesInput"] {
  return {
    system_ids: [...values.systemIds],
    ambiences: [...values.ambiences] as PlayerPreferences["ambiences"],
    vtt_ids: [...values.vttIds],
    availability: WEEKDAYS.flatMap(([weekday]) =>
      (values.windows[weekday] ?? []).map(({ start, end }) => ({ weekday, start, end: end || MIDNIGHT })),
    ),
  };
}

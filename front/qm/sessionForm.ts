/**
 * The session form's rules: the typed duration (the slash commands' forms,
 * `core/utils/scheduling.py`), the live summary and the body sent.
 */

import type { Schemas } from "@shared/api/client";
import { formatSessionDay, formatTime, fromParisInput, toParisInput } from "@shared/format";

type Session = Schemas["GameSession"];

const MAX_MINUTES = 24 * 60;

/** What the form edits, Europe/Paris wall clock. */
export interface SessionValues {
  date: string;
  start: string;
  /** Typed duration; blank means the default one. */
  duration: string;
  end: string;
  /** Give the end's time rather than a duration. */
  byEnd: boolean;
}

export interface SessionBody {
  start: string;
  end?: string;
  duration?: string;
}

export type SessionPreview =
  | { ok: true; summary: string; body: SessionBody }
  | { ok: false; message: string };

export const INVALID_DATES =
  "Dates de session invalides : la fin doit suivre le début et la session ne peut excéder 24 heures.";
export const INVALID_DURATION = "Durée illisible : écrivez par exemple 3h ou 2h30.";
const CONFLICT = "Cette session chevauche une autre session de la partie.";

/**
 * A typed duration in minutes ("3h", "2h30", "2.5", "2,5"), the forms the API
 * accepts: both are tested on `tests/data/durations.json`.
 *
 * @returns The minutes, or null when it cannot be read.
 */
export function parseDuration(raw: string): number | null {
  const cleaned = raw.replace(/\s/g, "").toLowerCase().replaceAll(",", ".");
  const hm = /^(\d{1,2})h(\d{1,2})?$/.exec(cleaned);
  if (hm) return Number(hm[1]) * 60 + Number(hm[2] ?? 0);
  return /^\d{1,2}(\.\d+)?$/.test(cleaned) ? Number(cleaned) * 60 : null;
}

/** Minutes as a typed duration: "3h", "2h30". */
export function formatDuration(minutes: number): string {
  const total = Math.round(minutes);
  const rest = total % 60;
  return `${Math.floor(total / 60)}h${rest ? String(rest).padStart(2, "0") : ""}`;
}

/** How long a session lasts, in minutes. */
export function sessionMinutes(session: Pick<Session, "start" | "end">): number {
  return (Date.parse(session.end) - Date.parse(session.start)) / 60_000;
}

/** The form's values for a start (Europe/Paris "YYYY-MM-DDTHH:MM"). */
export function sessionValues(start: string): SessionValues {
  return { date: start.slice(0, 10), start: start.slice(11, 16), duration: "", end: "", byEnd: false };
}

/** The form's values for an existing session. */
export function valuesFromSession(session: Pick<Session, "start">): SessionValues {
  return sessionValues(toParisInput(session.start));
}

function dayAfter(date: string): string {
  const day = new Date(`${date}T12:00:00Z`);
  day.setUTCDate(day.getUTCDate() + 1);
  return day.toISOString().slice(0, 10);
}

type EndRead = { ok: true; endIso: string | null } | { ok: false; message: string };

/** The end given as a time: a time not after the start's is the next day's. */
function readEndTime(values: SessionValues, body: SessionBody): EndRead {
  if (!values.end) return { ok: false, message: "Indiquez une heure de fin." };
  const endDate = values.end <= values.start ? dayAfter(values.date) : values.date;
  body.end = `${endDate}T${values.end}`;
  return { ok: true, endIso: fromParisInput(body.end) };
}

/** The end given as a duration (typed, or the default one). */
function readEndDuration(
  values: SessionValues,
  startIso: string,
  defaultMinutes: number,
  sendDefault: boolean,
  body: SessionBody,
): EndRead {
  const typed = values.duration.trim();
  const minutes = typed ? parseDuration(typed) : defaultMinutes;
  if (minutes === null) return { ok: false, message: INVALID_DURATION };
  if (typed) body.duration = typed;
  else if (sendDefault) body.duration = formatDuration(minutes);
  return { ok: true, endIso: new Date(Date.parse(startIso) + minutes * 60_000).toISOString() };
}

/** Why a session from `startIso` to `endIso` cannot be saved, or null when it can. */
function rangeError(startIso: string, endIso: string, others: Pick<Session, "start" | "end">[]): string | null {
  const minutes = sessionMinutes({ start: startIso, end: endIso });
  if (minutes <= 0 || minutes > MAX_MINUTES) return INVALID_DATES;
  const overlaps = others.some(
    (other) =>
      Date.parse(startIso) < Date.parse(other.end) && Date.parse(other.start) < Date.parse(endIso),
  );
  return overlaps ? CONFLICT : null;
}

/**
 * Read the form: what would be saved, or why it cannot be.
 *
 * @param values - The typed values.
 * @param defaultMinutes - The duration when none is typed.
 * @param others - The game's other sessions.
 * @param sendDefault - Send the default duration (an edited session keeps its own;
 *     for a new one the API knows the game's).
 */
export function previewSession(
  values: SessionValues,
  defaultMinutes: number,
  others: Pick<Session, "start" | "end">[],
  sendDefault: boolean,
): SessionPreview {
  if (!values.date || !values.start) {
    return { ok: false, message: "Indiquez une date et une heure de début." };
  }
  const start = `${values.date}T${values.start}`;
  const startIso = fromParisInput(start);
  if (!startIso) return { ok: false, message: INVALID_DATES };
  const body: SessionBody = { start };
  const end = values.byEnd
    ? readEndTime(values, body)
    : readEndDuration(values, startIso, defaultMinutes, sendDefault, body);
  if (!end.ok) return end;
  const endIso = end.endIso;
  if (!endIso) return { ok: false, message: INVALID_DATES };
  const refusal = rangeError(startIso, endIso, others);
  if (refusal) return { ok: false, message: refusal };

  const minutes = sessionMinutes({ start: startIso, end: endIso });
  const nextDay = toParisInput(endIso).slice(0, 10) > values.date ? " le lendemain" : "";
  return {
    ok: true,
    body,
    summary: `${formatSessionDay(startIso)}, ${formatTime(startIso)} → ${formatTime(endIso)}${nextDay} (${formatDuration(minutes)})`,
  };
}

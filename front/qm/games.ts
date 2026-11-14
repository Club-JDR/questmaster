/**
 * The game lists' filters (`/annonces/`, an event's list, "Mes annonces",
 * "Mes parties"): read from the URL's query string, written back to it, and
 * turned into a `GET /games/` query.
 *
 * The query string keeps the Jinja search form's format (`?open=on&16%2B=on
 * &system=3&page=2`), so existing links and bookmarks still work. A group left
 * at its defaults is not written: the URL only carries what the visitor changed.
 */

import type { LocationQuery } from "vue-router";

import type { Query } from "@shared/api/client";

/** Which list a page shows (route `meta.gameList`). */
export type GameListKind = "all" | "event" | "gm" | "player";

export const STATUSES = ["open", "closed", "archived", "draft"] as const;
export const TYPES = ["oneshot", "campaign"] as const;
export const RESTRICTIONS = ["all", "16+", "18+"] as const;

export type Status = (typeof STATUSES)[number];
export type GameType = (typeof TYPES)[number];
export type Restriction = (typeof RESTRICTIONS)[number];

export interface GameFilters {
  name: string;
  system: number | null;
  vtt: number | null;
  status: Status[];
  type: GameType[];
  restriction: Restriction[];
  page: number;
}

/** What each list shows when the visitor picked nothing (the Jinja views' defaults). */
export function defaultFilters(kind: GameListKind): GameFilters {
  const mine = kind === "gm" || kind === "player";
  return {
    name: "",
    system: null,
    vtt: null,
    status: mine ? [...STATUSES] : ["open"],
    type: kind === "event" ? ["oneshot"] : [...TYPES],
    restriction: [...RESTRICTIONS],
    page: 1,
  };
}

function first(value: LocationQuery[string] | undefined): string | null {
  return (Array.isArray(value) ? value[0] : value) ?? null;
}

function positiveInt(value: LocationQuery[string] | undefined): number | null {
  const number = Number(first(value));
  return Number.isInteger(number) && number > 0 ? number : null;
}

function checked<T extends string>(
  query: LocationQuery,
  keys: readonly T[],
  fallback: T[],
): T[] {
  const picked = keys.filter((key) => Boolean(first(query[key])));
  return picked.length ? picked : fallback;
}

/** The filters a URL asks for (missing groups take the list's defaults). */
export function parseFilters(query: LocationQuery, kind: GameListKind): GameFilters {
  const defaults = defaultFilters(kind);
  return {
    name: first(query.name)?.trim() ?? "",
    system: positiveInt(query.system),
    vtt: positiveInt(query.vtt),
    status: checked(query, STATUSES, defaults.status),
    type: checked(query, TYPES, defaults.type),
    restriction: checked(query, RESTRICTIONS, defaults.restriction),
    page: positiveInt(query.page) ?? 1,
  };
}

function sameSet(a: readonly string[], b: readonly string[]): boolean {
  return a.length === b.length && a.every((value) => b.includes(value));
}

/** Whether any filter differs from the list's defaults (the "actif" badge). */
export function isFiltered(filters: GameFilters, kind: GameListKind): boolean {
  const defaults = defaultFilters(kind);
  return Boolean(
    filters.name ||
      filters.system ||
      filters.vtt ||
      !sameSet(filters.status, defaults.status) ||
      !sameSet(filters.type, defaults.type) ||
      !sameSet(filters.restriction, defaults.restriction),
  );
}

/** The URL query string for some filters (the opposite of `parseFilters`). */
export function filtersToQuery(filters: GameFilters, kind: GameListKind): Record<string, string> {
  const defaults = defaultFilters(kind);
  const query: Record<string, string> = {};
  if (filters.name) query.name = filters.name;
  if (filters.system) query.system = String(filters.system);
  if (filters.vtt) query.vtt = String(filters.vtt);
  const groups: [readonly string[], string[]][] = [
    [filters.status, defaults.status],
    [filters.type, defaults.type],
    [filters.restriction, defaults.restriction],
  ];
  for (const [picked, fallback] of groups) {
    // An empty group means "the defaults", like an unchecked Jinja form.
    if (picked.length && !sameSet(picked, fallback)) for (const key of picked) query[key] = "on";
  }
  if (filters.page > 1) query.page = String(filters.page);
  return query;
}

/** Who the list is scoped to, beyond the filters. */
export interface ListScope {
  kind: GameListKind;
  /** The logged-in user ("Mes annonces", "Mes parties"). */
  userId?: string;
  /** The event of an event's list. */
  eventId?: number;
}

/** The `GET /games/` query for a list and its filters. */
export function apiQuery(filters: GameFilters, scope: ListScope): Query {
  return {
    status: filters.status,
    type: filters.type,
    restriction: filters.restriction,
    name: filters.name || undefined,
    system_id: filters.system ?? undefined,
    vtt_id: filters.vtt ?? undefined,
    page: filters.page > 1 ? filters.page : undefined,
    gm_id: scope.kind === "gm" ? scope.userId : undefined,
    player_id: scope.kind === "player" ? scope.userId : undefined,
    special_event_id: scope.kind === "event" ? scope.eventId : undefined,
  };
}

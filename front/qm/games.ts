/**
 * The game lists' filters (`/annonces/`, an event's list, "Mes annonces",
 * "Mes parties"): read from the URL's query string, written back to it, and
 * turned into a `GET /games/` query.
 *
 * The query string keeps a plain HTML form's format (`?open=on&16%2B=on
 * &system=3&page=2`), so existing links and bookmarks still work. A group left
 * at its defaults is not written: the URL only carries what the visitor changed.
 */

import type { LocationQuery } from "vue-router";

import type { Query, Schemas } from "@shared/api/client";
import {
  clauseOf,
  clausesOf,
  formatQuery,
  type ParsedQuery,
  type SearchField,
  type SearchSchema,
  type SearchValue,
} from "@shared/search/query";

/** Which list a page shows (route `meta.gameList`). */
export type GameListKind = "all" | "event" | "gm" | "player";

export const STATUSES = ["open", "closed", "archived", "draft"] as const;
export const TYPES = ["oneshot", "campaign"] as const;
export const RESTRICTIONS = ["all", "16+", "18+"] as const;
export const FREQUENCIES = ["weekly", "bi-weekly", "monthly", "other"] as const;

export type Status = (typeof STATUSES)[number];
export type GameType = (typeof TYPES)[number];
export type Restriction = (typeof RESTRICTIONS)[number];
export type Frequency = (typeof FREQUENCIES)[number];

export interface GameFilters {
  name: string;
  system: number | null;
  vtt: number | null;
  status: Status[];
  type: GameType[];
  restriction: Restriction[];
  /** Part of the GM's name. */
  gm: string;
  /** First session from / until these days (`AAAA-MM-JJ`, Paris), times of day (`HH:MM`). */
  after: string | null;
  before: string | null;
  fromTime: string | null;
  toTime: string | null;
  /** ISO weekdays (1 = Monday). */
  weekdays: number[];
  frequency: Frequency[];
  page: number;
}

/** What each list shows when the visitor picked nothing. */
export function defaultFilters(kind: GameListKind): GameFilters {
  const mine = kind === "gm" || kind === "player";
  return {
    name: "",
    system: null,
    vtt: null,
    status: mine ? [...STATUSES] : ["open"],
    type: kind === "event" ? ["oneshot"] : [...TYPES],
    restriction: [...RESTRICTIONS],
    gm: "",
    after: null,
    before: null,
    fromTime: null,
    toTime: null,
    weekdays: [],
    frequency: [],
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

function matching(value: LocationQuery[string] | undefined, pattern: RegExp): string | null {
  const text = first(value);
  return text && pattern.test(text) ? text : null;
}

/** A comma-separated list of the URL, keeping the known values. */
function listOf<T extends string | number>(value: LocationQuery[string] | undefined, known: readonly T[]): T[] {
  return (first(value) ?? "")
    .split(",")
    .map((item) => known.find((candidate) => String(candidate) === item))
    .filter((item): item is T => item !== undefined);
}

const DAY = /^\d{4}-\d{2}-\d{2}$/;
const TIME = /^\d{2}:\d{2}$/;
const WEEKDAYS = [1, 2, 3, 4, 5, 6, 7] as const;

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
    gm: first(query.gm)?.trim() ?? "",
    after: matching(query.after, DAY),
    before: matching(query.before, DAY),
    fromTime: matching(query.from, TIME),
    toTime: matching(query.to, TIME),
    weekdays: listOf(query.day, WEEKDAYS),
    frequency: listOf(query.freq, FREQUENCIES),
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
      filters.gm ||
      filters.after ||
      filters.before ||
      filters.fromTime ||
      filters.toTime ||
      filters.weekdays.length ||
      filters.frequency.length ||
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
  if (filters.gm) query.gm = filters.gm;
  if (filters.after) query.after = filters.after;
  if (filters.before) query.before = filters.before;
  if (filters.fromTime) query.from = filters.fromTime;
  if (filters.toTime) query.to = filters.toTime;
  if (filters.weekdays.length) query.day = filters.weekdays.join(",");
  if (filters.frequency.length) query.freq = filters.frequency.join(",");
  const groups: [readonly string[], string[]][] = [
    [filters.status, defaults.status],
    [filters.type, defaults.type],
    [filters.restriction, defaults.restriction],
  ];
  for (const [picked, fallback] of groups) {
    // An empty group means "the defaults", like an unchecked HTML form.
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
    gm: filters.gm || undefined,
    after: filters.after ?? undefined,
    before: filters.before ?? undefined,
    from_time: filters.fromTime ?? undefined,
    to_time: filters.toTime ?? undefined,
    weekday: filters.weekdays.length ? filters.weekdays.map(String) : undefined,
    frequency: filters.frequency.length ? filters.frequency : undefined,
    page: filters.page > 1 ? filters.page : undefined,
    gm_id: scope.kind === "gm" ? scope.userId : undefined,
    player_id: scope.kind === "player" ? scope.userId : undefined,
    special_event_id: scope.kind === "event" ? scope.eventId : undefined,
  };
}

// ── The search field (SmartSearch.vue): the same filters, typed ──

const STATUS_VALUES: Record<Status, SearchValue> = {
  open: { value: "open", label: "ouverte", aliases: ["ouvertes", "open"] },
  closed: { value: "closed", label: "complète", aliases: ["complètes", "complet", "pleine", "closed"] },
  archived: { value: "archived", label: "archivée", aliases: ["archivées", "archive", "archived"] },
  draft: { value: "draft", label: "brouillon", aliases: ["brouillons", "draft"] },
};
const TYPE_VALUES: Record<GameType, SearchValue> = {
  oneshot: { value: "oneshot", label: "one-shot", aliases: ["oneshot", "one-shots", "os"] },
  campaign: { value: "campaign", label: "campagne", aliases: ["campagnes", "campaign"] },
};
const RESTRICTION_VALUES: Record<Restriction, SearchValue> = {
  all: { value: "all", label: "tout-public", aliases: ["tous", "all"] },
  "16+": { value: "16+", aliases: ["16"] },
  "18+": { value: "18+", aliases: ["18"] },
};

const WEEKDAY_VALUES: SearchValue[] = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"].map(
  (day, index) => ({ value: String(index + 1), label: day, aliases: [day.slice(0, 3)] }),
);
const FREQUENCY_VALUES: Record<Frequency, SearchValue> = {
  weekly: { value: "weekly", label: "hebdomadaire", aliases: ["hebdo", "semaine", "weekly"] },
  "bi-weekly": { value: "bi-weekly", label: "bimensuelle", aliases: ["quinzaine", "15j", "bi-weekly"] },
  monthly: { value: "monthly", label: "mensuelle", aliases: ["mensuel", "mois", "monthly"] },
  other: { value: "other", label: "autre", aliases: ["irreguliere", "other"] },
};

/** What the search field suggests beyond the fixed choices. */
export interface SearchChoices {
  systems: Schemas["System"][];
  vtts: Schemas["Vtt"][];
  /** GMs' names, most active first (suggestions only: any part of a name works). */
  gms: string[];
}

/** The lists' search fields; systems and VTTs as loaded (by name, sent as ids). */
export function gameSearchSchema({ systems, vtts, gms }: SearchChoices, showDrafts: boolean): SearchSchema {
  const named = (items: { id: number; name: string }[]) =>
    items.map((item) => ({ value: String(item.id), label: item.name }));
  return {
    text: "le nom de l'annonce",
    fields: [
      {
        key: "statut",
        aliases: ["etat", "status"],
        description: "Où en est l'annonce",
        kind: "enum",
        values: STATUSES.filter((status) => showDrafts || status !== "draft").map((s) => STATUS_VALUES[s]),
      },
      { key: "type", description: "One-shot ou campagne", kind: "enum", values: TYPES.map((t) => TYPE_VALUES[t]) },
      {
        key: "public",
        aliases: ["age", "restriction"],
        description: "Restriction d'âge",
        kind: "enum",
        values: RESTRICTIONS.map((r) => RESTRICTION_VALUES[r]),
      },
      {
        key: "système",
        aliases: ["systeme", "jeu", "system"],
        description: "Le système de jeu",
        kind: "enum",
        values: named(systems),
        multiple: false,
        negatable: false,
      },
      {
        key: "vtt",
        aliases: ["plateforme"],
        description: "Où se joue la partie",
        kind: "enum",
        values: named(vtts),
        multiple: false,
        negatable: false,
      },
      {
        key: "mj",
        aliases: ["gm", "meneur", "meneuse"],
        description: "Le ou la MJ (une partie du nom suffit)",
        kind: "text",
        values: gms.map((name) => ({ value: name })),
      },
      {
        key: "après",
        aliases: ["apres", "depuis", "des"],
        description: "À partir d'un jour (+7j : dans plus d'une semaine) ou d'une heure (19h)",
        kind: "date",
        times: true,
      },
      {
        key: "avant",
        aliases: ["jusqua"],
        description: "Jusqu'à un jour ou une heure",
        kind: "date",
        times: true,
      },
      {
        key: "jour",
        aliases: ["jours"],
        description: "Le jour de la semaine de la première session",
        kind: "enum",
        values: WEEKDAY_VALUES,
        negatable: false,
      },
      {
        key: "fréquence",
        aliases: ["frequence", "rythme", "recurrence"],
        description: "Le rythme des sessions",
        kind: "enum",
        values: FREQUENCIES.map((f) => FREQUENCY_VALUES[f]),
        negatable: false,
      },
    ],
  };
}

function fieldNamed(schema: SearchSchema, key: string): SearchField {
  return schema.fields.find((field) => field.key === key)!;
}

/** The query that shows some filters in the search field (groups at their defaults left out). */
export function filtersToSearch(filters: GameFilters, kind: GameListKind, schema: SearchSchema): string {
  const defaults = defaultFilters(kind);
  const group = (key: string, picked: string[], fallback: string[]): [SearchField, string[]] => [
    fieldNamed(schema, key),
    sameSet(picked, fallback) ? [] : picked,
  ];
  return formatQuery(
    [
      group("statut", filters.status, defaults.status),
      group("type", filters.type, defaults.type),
      group("public", filters.restriction, defaults.restriction),
      [fieldNamed(schema, "système"), filters.system ? [String(filters.system)] : []],
      [fieldNamed(schema, "vtt"), filters.vtt ? [String(filters.vtt)] : []],
      [fieldNamed(schema, "mj"), filters.gm ? [filters.gm] : []],
      [fieldNamed(schema, "après"), filters.after ? [filters.after] : []],
      [fieldNamed(schema, "après"), filters.fromTime ? [`T${filters.fromTime}`] : []],
      [fieldNamed(schema, "avant"), filters.before ? [filters.before] : []],
      [fieldNamed(schema, "avant"), filters.toTime ? [`T${filters.toTime}`] : []],
      [fieldNamed(schema, "jour"), filters.weekdays.map(String)],
      [fieldNamed(schema, "fréquence"), filters.frequency],
    ],
    filters.name,
  );
}

/** The filters a search asks for: unnamed groups take the list's defaults, `-clé:` the other values. */
export function searchToFilters(parsed: ParsedQuery, kind: GameListKind): GameFilters {
  const defaults = defaultFilters(kind);
  const group = <T extends string>(key: string, all: readonly T[], fallback: T[]): T[] => {
    const clause = clauseOf(parsed, key);
    if (!clause) return fallback;
    // The other values the field offers (no drafts for who may not see them).
    const offered = all.filter((value) => clause.field.values?.some((known) => known.value === value) ?? true);
    const picked = clause.negated ? offered.filter((value) => !clause.values.includes(value)) : (clause.values as T[]);
    return picked.length ? picked : fallback;
  };
  const id = (key: string) => {
    const value = clauseOf(parsed, key)?.values[0];
    return value ? Number(value) : null;
  };
  // `après:` / `avant:` take a day or a time of day (`THH:MM`), possibly both.
  const moments = (key: string) => clausesOf(parsed, key).map((clause) => clause.values[0]!);
  const day = (key: string) => moments(key).find((value) => !value.startsWith("T")) ?? null;
  const hour = (key: string) => moments(key).find((value) => value.startsWith("T"))?.slice(1) ?? null;
  return {
    name: parsed.text,
    system: id("système"),
    vtt: id("vtt"),
    status: group("statut", STATUSES, defaults.status),
    type: group("type", TYPES, defaults.type),
    restriction: group("public", RESTRICTIONS, defaults.restriction),
    gm: clauseOf(parsed, "mj")?.values[0] ?? "",
    after: day("après"),
    before: day("avant"),
    fromTime: hour("après"),
    toTime: hour("avant"),
    weekdays: (clauseOf(parsed, "jour")?.values ?? []).map(Number),
    frequency: (clauseOf(parsed, "fréquence")?.values ?? []) as Frequency[],
    page: 1,
  };
}

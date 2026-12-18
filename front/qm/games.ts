/**
 * The game list's filters (`/annonces/`): read from the URL's query string,
 * written back to it, and turned into a `GET /games/` query.
 *
 * The query string keeps a plain HTML form's format (`?open=on&16%2B=on
 * &system=3&page=2`), so existing links and bookmarks still work. A group left
 * at its URL default (open games, every type and public) is not written.
 *
 * The search field shows every filter that applies, spelt out: the status,
 * type and public of a bare `/annonces/` too (`statut:ouverte type:one-shot,
 * campagne public:tout-public,16+,18+`). A query without `statut:` lists the
 * open games; the other statuses are picked (drafts: one's own only, the API
 * sees to it). Without `type:` or `public:`, every one.
 */

import type { LocationQuery } from "vue-router";

import type { Query, Schemas } from "@shared/api/client";
import {
  clauseOf,
  clausesOf,
  enumClause,
  formatQuery,
  type ParsedQuery,
  type SearchField,
  type SearchSchema,
  type SearchValue,
} from "@shared/search/query";

export const STATUSES = ["open", "closed", "archived", "draft"] as const;
export const TYPES = ["oneshot", "campaign"] as const;
export const RESTRICTIONS = ["all", "16+", "18+"] as const;
export const FREQUENCIES = ["weekly", "bi-weekly", "monthly", "other"] as const;
/** The viewer's own games: as GM, as player (`?mine=`). */
export const MINE = ["player", "gm"] as const;
/** The viewer's player preferences the games must fit (`?fit=`, set in « Mes préférences »). */
export const FITS = ["systems", "ambiences", "vtts", "availability"] as const;

export type Status = (typeof STATUSES)[number];
/** Every status, in a URL (`?open=on&closed=on…`): a link to « toutes » one's games. */
export const EVERY_STATUS: Readonly<Record<Status, "on">> = { open: "on", closed: "on", archived: "on", draft: "on" };
export type GameType = (typeof TYPES)[number];
export type Restriction = (typeof RESTRICTIONS)[number];
export type Frequency = (typeof FREQUENCIES)[number];
export type Mine = (typeof MINE)[number];
export type Fit = (typeof FITS)[number];

export interface GameFilters {
  name: string;
  system: number | null;
  vtt: number | null;
  status: Status[];
  type: GameType[];
  restriction: Restriction[];
  /** Part of the GM's name. */
  gm: string;
  /** The viewer's games in these roles (either one); members only. */
  mine: Mine[];
  /** Games fitting these of the viewer's preferences (all of them); members only. */
  fit: Fit[];
  /** Games of any of these special events. */
  events: number[];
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

/** What `/annonces/` shows without a query string: the open games. */
export function defaultFilters(): GameFilters {
  return {
    name: "",
    system: null,
    vtt: null,
    status: ["open"],
    type: [...TYPES],
    restriction: [...RESTRICTIONS],
    gm: "",
    mine: [],
    fit: [],
    events: [],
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

function checked<T extends string>(query: LocationQuery, keys: readonly T[], fallback: T[]): T[] {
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

/** A comma-separated list of ids of the URL. */
function idsOf(value: LocationQuery[string] | undefined): number[] {
  return (first(value) ?? "")
    .split(",")
    .map(Number)
    .filter((id) => Number.isInteger(id) && id > 0);
}

const DAY = /^\d{4}-\d{2}-\d{2}$/;
const TIME = /^\d{2}:\d{2}$/;
const WEEKDAYS = [1, 2, 3, 4, 5, 6, 7] as const;

/** The filters a URL asks for (missing groups take the defaults). */
export function parseFilters(query: LocationQuery): GameFilters {
  const defaults = defaultFilters();
  return {
    name: first(query.name)?.trim() ?? "",
    system: positiveInt(query.system),
    vtt: positiveInt(query.vtt),
    status: checked(query, STATUSES, defaults.status),
    type: checked(query, TYPES, defaults.type),
    restriction: checked(query, RESTRICTIONS, defaults.restriction),
    gm: first(query.gm)?.trim() ?? "",
    mine: listOf(query.mine, MINE),
    fit: listOf(query.fit, FITS),
    events: idsOf(query.event),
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

/** The URL query string for some filters (the opposite of `parseFilters`). */
export function filtersToQuery(filters: GameFilters): Record<string, string> {
  const defaults = defaultFilters();
  const query: Record<string, string> = {};
  // A value, or a list written comma-separated; empty ones are left out.
  const values: [string, string | number | null | readonly (string | number)[]][] = [
    ["name", filters.name],
    ["system", filters.system],
    ["vtt", filters.vtt],
    ["gm", filters.gm],
    ["mine", filters.mine],
    ["fit", filters.fit],
    ["event", filters.events],
    ["after", filters.after],
    ["before", filters.before],
    ["from", filters.fromTime],
    ["to", filters.toTime],
    ["day", filters.weekdays],
    ["freq", filters.frequency],
  ];
  for (const [key, value] of values) {
    const text = Array.isArray(value) ? value.join(",") : String(value ?? "");
    if (text) query[key] = text;
  }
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

/** The URL query string of some filters, as text (a saved search's `query`), page left out. */
export function filtersToQueryString(filters: GameFilters): string {
  return new URLSearchParams(filtersToQuery({ ...filters, page: 1 })).toString();
}

/** The same filters, whatever the order of the query string's keys. */
export function sameQueryString(a: string, b: string): boolean {
  const sorted = (text: string) => {
    const params = new URLSearchParams(text);
    params.delete("page");
    params.sort();
    return params.toString();
  };
  return sorted(a) === sorted(b);
}

/**
 * The `GET /games/` query for some filters.
 *
 * @param filters - The list's filters.
 * @param member - Whether someone is logged in: `mine` and `fit` need it (dropped otherwise).
 * @returns The query.
 */
export function apiQuery(filters: GameFilters, member: boolean): Query {
  return {
    status: filters.status,
    type: filters.type,
    restriction: filters.restriction,
    name: filters.name || undefined,
    system_id: filters.system ?? undefined,
    vtt_id: filters.vtt ?? undefined,
    gm: filters.gm || undefined,
    mine: member && filters.mine.length ? filters.mine : undefined,
    fit: member && filters.fit.length ? filters.fit : undefined,
    special_event_id: filters.events.length ? filters.events.map(String) : undefined,
    after: filters.after ?? undefined,
    before: filters.before ?? undefined,
    from_time: filters.fromTime ?? undefined,
    to_time: filters.toTime ?? undefined,
    weekday: filters.weekdays.length ? filters.weekdays.map(String) : undefined,
    frequency: filters.frequency.length ? filters.frequency : undefined,
    page: filters.page > 1 ? filters.page : undefined,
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
const MINE_VALUES: Record<Mine, SearchValue> = {
  player: { value: "player", label: "joueur·euse", aliases: ["joueur", "joueuse", "joue", "player"] },
  gm: { value: "gm", label: "mj", aliases: ["meneur", "meneuse", "mene", "gm"] },
};

const FIT_VALUES: Record<Fit, SearchValue> = {
  systems: { value: "systems", label: "systèmes", aliases: ["systeme", "jeux", "systems"] },
  ambiences: { value: "ambiences", label: "ambiances", aliases: ["ambiance", "ambiences"] },
  vtts: { value: "vtts", label: "vtt", aliases: ["vtts", "plateformes"] },
  availability: {
    value: "availability",
    label: "dispos",
    aliases: ["dispo", "disponibilites", "disponibilite", "availability"],
  },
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
  /** Every special event, the finished ones too. */
  events?: Schemas["SpecialEvent"][];
}

/** Who searches: the fields and values they get. */
export interface SearchViewer {
  /** Drafts may be listed (a GM's own, an admin). */
  drafts: boolean;
  /** Logged in: `moi:joueur·euse`, `selon:`. */
  member?: boolean;
  /** A GM: `moi:mj`. */
  gm?: boolean;
}

/** The list's search fields; systems, VTTs and events as loaded (by name, sent as ids). */
export function gameSearchSchema(
  { systems, vtts, gms, events = [] }: SearchChoices,
  { drafts, member = false, gm = false }: SearchViewer,
): SearchSchema {
  const named = (items: { id: number; name: string }[]) =>
    items.map((item) => ({ value: String(item.id), label: item.name }));
  const mine = MINE.filter((role) => (role === "gm" ? gm : member));
  return {
    text: "le nom de l'annonce",
    fields: [
      {
        key: "statut",
        aliases: ["etat", "status"],
        description: "Où en est l'annonce (sans statut : les ouvertes)",
        kind: "enum",
        // Every status reads in full: without `statut:`, only the open games.
        everyValueFilters: true,
        values: STATUSES.filter((status) => drafts || status !== "draft").map((s) => STATUS_VALUES[s]),
      },
      // Type and public read in full too, every filter being spelt out.
      {
        key: "type",
        description: "One-shot ou campagne",
        kind: "enum",
        everyValueFilters: true,
        values: TYPES.map((t) => TYPE_VALUES[t]),
      },
      {
        key: "public",
        aliases: ["age", "restriction"],
        description: "Restriction d'âge",
        kind: "enum",
        everyValueFilters: true,
        values: RESTRICTIONS.map((r) => RESTRICTION_VALUES[r]),
      },
      ...(mine.length
        ? [
            {
              key: "moi",
              aliases: ["mes", "me"],
              description: "Mes parties : celles où je joue, celles que je mène",
              kind: "enum" as const,
              values: mine.map((role) => MINE_VALUES[role]),
              negatable: false,
              everyValueFilters: true,
            },
          ]
        : []),
      ...(member
        ? [
            {
              key: "selon",
              aliases: ["pourmoi", "compatible", "preferences"],
              description: "Selon mes préférences : mes systèmes, ambiances, VTT, dispos",
              kind: "enum" as const,
              values: FITS.map((fit) => FIT_VALUES[fit]),
              negatable: false,
              everyValueFilters: true,
            },
          ]
        : []),
      {
        key: "événement",
        aliases: ["evenement", "event"],
        description: "Un événement du club",
        kind: "enum",
        values: events.map((event) => ({
          value: String(event.id),
          label: event.name,
          hint: `${event.emoji ?? ""}${event.active ? " en cours" : " terminé"}`.trim(),
        })),
        negatable: false,
        everyValueFilters: true,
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

/** A ready-made search: the search bar's « Requêtes rapides », the header's quick search. */
export interface ReadySearch {
  /** Stable key (the quick search's item id). */
  id: string;
  label: string;
  /** Phosphor icon class. */
  icon: string;
  title: string;
  /** The filters it sets, the others at their defaults. */
  filters: Partial<GameFilters>;
}

/**
 * The ready-made searches a viewer gets: their games, whatever the status
 * (drafts are a GM's), their drafts, the open games fitting their preferences.
 *
 * @param viewer - Who searches.
 * @returns The searches, in the bar's order.
 */
export function readySearches({ member = false, gm = false }: SearchViewer): ReadySearch[] {
  const searches: ReadySearch[] = [];
  if (member) {
    const title = "Toutes les parties où je joue, quel que soit leur statut";
    searches.push({ id: "play", label: "Je joue", icon: "ph-user", title, filters: { mine: ["player"], status: ["open", "closed", "archived"] } });
  }
  if (gm) {
    searches.push(
      { id: "run", label: "Je mène", icon: "ph-crown", title: "Toutes les annonces que je mène, brouillons compris", filters: { mine: ["gm"], status: [...STATUSES] } },
      { id: "drafts", label: "Mes brouillons", icon: "ph-note-pencil", title: "Les brouillons de mes annonces", filters: { mine: ["gm"], status: ["draft"] } },
    );
  }
  if (member) {
    searches.push(
      {
        id: "wishes",
        label: "Mes envies",
        icon: "ph-heart",
        title: "Les annonces ouvertes selon mes préférences : mes systèmes, ambiances et VTT",
        filters: { fit: ["systems", "ambiences", "vtts"] },
      },
      {
        id: "free",
        label: "Dans mes dispos",
        icon: "ph-calendar-check",
        title: "Les annonces ouvertes dont les sessions tombent sur mes disponibilités, sans chevaucher mes autres parties",
        filters: { fit: ["availability"] },
      },
    );
  }
  return searches;
}

function fieldNamed(schema: SearchSchema, key: string): SearchField | undefined {
  return schema.fields.find((field) => field.key === key);
}

/** The query that shows some filters in the search field (every one that applies). */
export function filtersToSearch(filters: GameFilters, schema: SearchSchema): string {
  const parts: [SearchField, string[], boolean?][] = [];
  const add = (key: string, values: string[]) => {
    const field = fieldNamed(schema, key);
    if (field) parts.push([field, values]);
  };
  const choice = (key: string, picked: string[]) => {
    const field = fieldNamed(schema, key);
    if (field) parts.push(enumClause(field, picked));
  };
  choice("statut", filters.status);
  choice("type", filters.type);
  choice("public", filters.restriction);
  add("moi", filters.mine);
  add("selon", filters.fit);
  add("événement", filters.events.map(String));
  add("système", filters.system ? [String(filters.system)] : []);
  add("vtt", filters.vtt ? [String(filters.vtt)] : []);
  add("mj", filters.gm ? [filters.gm] : []);
  add("après", filters.after ? [filters.after] : []);
  add("après", filters.fromTime ? [`T${filters.fromTime}`] : []);
  add("avant", filters.before ? [filters.before] : []);
  add("avant", filters.toTime ? [`T${filters.toTime}`] : []);
  add("jour", filters.weekdays.map(String));
  add("fréquence", filters.frequency);
  return formatQuery(parts, filters.name);
}

/**
 * The filters a search asks for: a field left out keeps its default (the open
 * games, every type and public), `-clé:` the other values.
 */
export function searchToFilters(parsed: ParsedQuery): GameFilters {
  const defaults = defaultFilters();
  const group = <T extends string>(key: string, all: readonly T[], fallback: T[]): T[] => {
    const clauses = clausesOf(parsed, key);
    // The values the field offers (no drafts for who may not see them).
    const offered = all.filter((value) => clauses[0]?.field.values?.some((known) => known.value === value) ?? true);
    let kept = offered;
    for (const clause of clauses) {
      kept = kept.filter((value) => clause.values.includes(value) !== clause.negated);
    }
    if (!clauses.length || !kept.length) return fallback;
    return kept.length === offered.length ? [...all] : kept;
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
    mine: (clauseOf(parsed, "moi")?.values ?? []) as Mine[],
    fit: (clauseOf(parsed, "selon")?.values ?? []) as Fit[],
    events: (clauseOf(parsed, "événement")?.values ?? []).map(Number),
    after: day("après"),
    before: day("avant"),
    fromTime: hour("après"),
    toTime: hour("avant"),
    weekdays: (clauseOf(parsed, "jour")?.values ?? []).map(Number),
    frequency: (clauseOf(parsed, "fréquence")?.values ?? []) as Frequency[],
    page: 1,
  };
}

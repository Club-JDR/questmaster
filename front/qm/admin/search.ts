/**
 * Admin lists' search: the whole query (`texte clé:valeur…`) lives in `?q=`,
 * parsed against the list's fields. A list loaded whole filters its rows with
 * `matchesFilters`; a list paginated by the API turns the clauses into its
 * query parameters (`flagOf`, `pickedOf`, `boundsOf`).
 */

import { computed, type ComputedRef } from "vue";

import { fromParisInput } from "@shared/format";
import {
  boundsOf,
  clauseOf,
  clausesOf,
  fold,
  meetsNumbers,
  parseQuery,
  type ParsedQuery,
  type SearchField,
  type SearchSchema,
} from "@shared/search/query";

import { useListQuery, type ListQuery } from "./lists";

const YES = "yes";
const NO = "no";

/**
 * A yes/no filter (`menu:oui`, `-menu:oui` = `menu:non`).
 *
 * @param key - The key typed.
 * @param description - What it filters, shown in the suggestions and the help.
 * @param aliases - Other names of the key.
 * @returns The field.
 */
export function yesNoField(key: string, description: string, aliases: string[] = []): SearchField {
  return {
    key,
    aliases,
    description,
    kind: "enum",
    multiple: false,
    values: [
      { value: YES, label: "oui", aliases: ["avec", "vrai", "yes"] },
      { value: NO, label: "non", aliases: ["sans", "faux", "no"] },
    ],
  };
}

/** What a yes/no filter asks for (its negation counted), null when the query has none. */
export function flagOf(parsed: ParsedQuery, key: string): boolean | null {
  const clause = clauseOf(parsed, key);
  if (!clause) return null;
  return (clause.values[0] === YES) !== clause.negated;
}

/** A yes/no filter as an API query value (`"true"`, `"false"`), undefined when the query has none. */
export function flagParam(parsed: ParsedQuery, key: string): string | undefined {
  const flag = flagOf(parsed, key);
  return flag === null ? undefined : String(flag);
}

/** The first value of a filter, undefined when the query has none (a text, an id). */
export function valueParam(parsed: ParsedQuery, key: string): string | undefined {
  return clauseOf(parsed, key)?.values[0];
}

/**
 * A number filter's conditions (`seo:>50 seo:<=80`) as the API's bounds parameters.
 *
 * @param parsed - The parsed query.
 * @param key - The number field's key.
 * @param names - The API's lower and upper bound parameters.
 * @returns The bounds asked for (none without the filter).
 */
export function boundsParams(parsed: ParsedQuery, key: string, [low, high]: [string, string]): Record<string, number> {
  const { min, max } = boundsOf(clausesOf(parsed, key));
  return { ...(min !== undefined ? { [low]: Math.max(0, min) } : {}), ...(max !== undefined ? { [high]: Math.max(0, max) } : {}) };
}

/** The `après:` and `avant:` date fields (Paris days, or a moment `AAAA-MM-JJTHH:MM`). */
export const PERIOD_FIELDS: SearchField[] = [
  { key: "après", aliases: ["apres", "du", "depuis"], description: "À partir du (heure de Paris)", kind: "date" },
  { key: "avant", aliases: ["au", "jusqua"], description: "Jusqu'au (heure de Paris, jour compris)", kind: "date" },
];

/**
 * The `après:` / `avant:` filters as the API's instants (`start`, `end`): a day
 * alone runs from its first to its last minute, Paris time.
 *
 * @param parsed - The parsed query.
 * @returns The bounds asked for.
 */
export function periodParams(parsed: ParsedQuery): { start?: string; end?: string } {
  const instant = (key: string, edge: string) => {
    const value = valueParam(parsed, key);
    if (!value) return undefined;
    return fromParisInput(value.includes("T") ? value : value + edge) ?? undefined;
  };
  const start = instant("après", "T00:00");
  const end = instant("avant", "T23:59:59");
  return { ...(start ? { start } : {}), ...(end ? { end } : {}) };
}

/** An API query without its unset parameters (undefined, empty lists): only what was asked for. */
export function compactQuery<T extends Record<string, unknown>>(query: T): Partial<T> {
  return Object.fromEntries(
    Object.entries(query).filter(([, value]) => value !== undefined && !(Array.isArray(value) && !value.length)),
  ) as Partial<T>;
}

/** The values an enum filter keeps (`-clé:a` = all the others), empty when the query has none. */
export function pickedOf(parsed: ParsedQuery, key: string): string[] {
  const clause = clauseOf(parsed, key);
  if (!clause) return [];
  if (!clause.negated) return clause.values;
  return (clause.field.values ?? []).map((value) => value.value).filter((value) => !clause.values.includes(value));
}

/** What a row gives a filter: a value or several (enum), a flag (yes/no), a text or a number. */
export type RowValue = string | string[] | number | boolean | null | undefined;

/**
 * Whether a row meets every filter of a query (a list loaded whole; the free
 * text is the page's to match).
 *
 * @param parsed - The parsed query.
 * @param row - The row.
 * @param values - What the row gives each filter, by key; a filter without one is ignored.
 * @returns Whether the row is kept.
 */
export function matchesFilters<T>(parsed: ParsedQuery, row: T, values: Record<string, (row: T) => RowValue>): boolean {
  return parsed.clauses.every((clause) => {
    const read = values[clause.field.key];
    if (!read) return true;
    const actual = read(row);
    if (clause.field.kind === "number") return meetsNumbers([clause], typeof actual === "number" ? actual : null);
    if (clause.field.kind === "text") return typeof actual === "string" && fold(actual).includes(fold(clause.values[0]!));
    const have = valuesOf(actual);
    return clause.values.some((value) => have.includes(value)) !== clause.negated;
  });
}

function valuesOf(actual: RowValue): string[] {
  if (typeof actual === "boolean") return [actual ? YES : NO];
  if (Array.isArray(actual)) return actual;
  return actual == null ? [] : [String(actual)];
}

/** The list's query string, and its `?q=` read against its fields. */
export interface AdminSearch extends ListQuery {
  parsed: ComputedRef<ParsedQuery>;
}

/**
 * Read an admin list's search.
 *
 * @param schema - The list's fields (a getter: some values are loaded).
 * @returns `useListQuery`'s, and the parsed query.
 */
export function useAdminSearch(schema: () => SearchSchema): AdminSearch {
  const list = useListQuery();
  return { ...list, parsed: computed(() => parseQuery(list.search.value, schema())) };
}

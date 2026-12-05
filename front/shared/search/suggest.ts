/**
 * What the search field suggests where the caret is: the page's filters, then a
 * filter's values, then values matching a word typed on its own.
 */

import {
  fold,
  labelOf,
  parseQuery,
  quote,
  type ParsedQuery,
  type SearchField,
  type SearchSchema,
  type SearchValue,
  type Token,
} from "./query";

/** One suggestion: what it shows, and the text that replaces the token under the caret. */
export interface Suggestion {
  label: string;
  description: string;
  hint?: string;
  start: number;
  end: number;
  insert: string;
  /** A key was completed: suggest its values next. */
  continues: boolean;
}

export interface SuggestionGroup {
  title: string;
  options: Suggestion[];
}

const DATE_HINTS: [string, string][] = [
  ["aujourdhui", "aujourd'hui"],
  ["-7j", "il y a 7 jours"],
  ["+7j", "dans 7 jours"],
  ["2026-12-01", "une date AAAA-MM-JJ"],
];
const TIME_HINTS: [string, string][] = [
  ["19h", "une heure de la journée"],
  ["20h30", "une heure et des minutes"],
];
const NUMBER_HINTS: [string, string][] = [
  [">3", "plus de 3"],
  [">=3", "3 ou plus"],
  ["<3", "moins de 3"],
  ["3", "exactement 3"],
];
const MAX_VALUES = 8;

function tokenAt(parsed: ParsedQuery, caret: number): Token | undefined {
  return parsed.tokens.find((token) => token.start <= caret && caret <= token.end);
}

function keyOption(field: SearchField, start: number, end: number, negated = false): Suggestion {
  const insert = `${negated ? "-" : ""}${field.key}:`;
  return { label: insert, description: field.description, start, end, insert, continues: true };
}

/** Whether a value's label or one of its aliases contains the folded `wanted`. */
function valueMatches(value: SearchValue, wanted: string): boolean {
  return [labelOf(value), ...(value.aliases ?? [])].some((name) => fold(name).includes(wanted));
}

type At = Pick<Suggestion, "start" | "end" | "continues">;

function hintOptions(hints: [string, string][], wanted: string, prefix: string, at: At): Suggestion[] {
  return hints
    .filter(([word]) => !wanted || fold(word).startsWith(wanted))
    .map(([word, description]) => ({ ...at, label: word, description, insert: `${prefix}${word} ` }));
}

function valueOptions(token: Token, field: SearchField): Suggestion[] {
  const typed = token.value ?? "";
  const comma = typed.lastIndexOf(",");
  const head = typed.slice(0, comma + 1);
  const wanted = fold(typed.slice(comma + 1));
  const prefix = `${token.negated ? "-" : ""}${token.key}:${head}`;
  const at = { start: token.start, end: token.end, continues: false };
  if (field.kind === "date") return hintOptions([...DATE_HINTS, ...(field.times ? TIME_HINTS : [])], wanted, prefix, at);
  if (field.kind === "number") return hintOptions(NUMBER_HINTS, wanted, prefix, at);
  const chosen = new Set(head.split(",").filter(Boolean).map(fold));
  return (field.values ?? [])
    .filter((value) => !chosen.has(fold(labelOf(value))))
    .filter((value) => !wanted || valueMatches(value, wanted))
    .slice(0, MAX_VALUES)
    .map((value) => ({
      ...at,
      label: labelOf(value),
      description: "",
      hint: value.hint,
      insert: `${prefix}${quote(labelOf(value))} `,
    }));
}

/** The values of every field matching a word typed on its own, as `key:value`. */
function matchingValues(token: Token, schema: SearchSchema, word: string, negated: boolean): Suggestion[] {
  const fields = schema.fields.filter((field) => !negated || field.negatable !== false);
  return fields.flatMap((field) =>
    (field.values ?? [])
      .filter((value) => valueMatches(value, word))
      .map((value) => {
        const insert = `${negated ? "-" : ""}${field.key}:${quote(labelOf(value))} `;
        return {
          label: insert.trim(),
          description: field.description,
          hint: value.hint,
          start: token.start,
          end: token.end,
          insert,
          continues: false,
        };
      }),
  );
}

function wordOptions(token: Token, schema: SearchSchema): SuggestionGroup[] {
  const wanted = fold(token.value ?? "");
  const negated = wanted.startsWith("-");
  const word = negated ? wanted.slice(1) : wanted;
  const keys = schema.fields
    .filter((field) => [field.key, ...(field.aliases ?? [])].some((name) => fold(name).startsWith(word)))
    .filter((field) => !negated || (field.kind === "enum" && field.negatable !== false))
    .map((field) => keyOption(field, token.start, token.end, negated));
  const values = word.length >= 2 ? matchingValues(token, schema, word, negated) : [];
  const groups: SuggestionGroup[] = [];
  if (keys.length) groups.push({ title: "Filtres", options: keys });
  if (values.length) groups.push({ title: "Valeurs", options: values.slice(0, MAX_VALUES) });
  return groups;
}

/**
 * The suggestions for the caret's place in a query.
 *
 * @param input - The query as typed.
 * @param caret - The caret's offset.
 * @param schema - The page's fields.
 * @param today - The reference day of relative dates (tests).
 * @returns Groups of suggestions, possibly none.
 */
export function suggest(input: string, caret: number, schema: SearchSchema, today: Date = new Date()): SuggestionGroup[] {
  const parsed = parseQuery(input, schema, today);
  const token = tokenAt(parsed, caret);
  if (!token) {
    if (!schema.fields.length) return [];
    return [{ title: "Filtres", options: schema.fields.map((field) => keyOption(field, caret, caret)) }];
  }
  if (token.kind === "text") return wordOptions(token, schema);
  if (token.field) {
    const options = valueOptions(token, token.field);
    return options.length ? [{ title: token.field.key, options }] : [];
  }
  const fix = token.error?.fix;
  if (!fix) return [];
  return [
    {
      title: "Vouliez-vous dire",
      options: [{ label: fix, description: "", start: token.start, end: token.end, insert: fix, continues: false }],
    },
  ];
}

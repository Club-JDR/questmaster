/**
 * The search bars' query language: free text and `clé:valeur` filters, typed
 * in one field (`SmartSearch.vue`).
 *
 * - `mot "deux mots"`: free text (a page may not search text: `text: null`).
 * - `clé:valeur`, `clé:a,b`: a filter, one value or either of several.
 * - `-clé:valeur`: everything but that value.
 * - Keys and values ignore case and accents and accept aliases; a mistyped one
 *   gets a correction. Dates take `AAAA-MM-JJ` (optionally `THH:MM`),
 *   `aujourdhui`, `hier`, `demain` or `±Nj`; some date fields a time of day (`19h`).
 * - Numbers take `N`, `>N`, `>=N`, `<N` or `<=N` (`tentatives:>3`).
 * - A `text` field takes any value; its `values` are only suggestions.
 *
 * Each page declares its fields (a `SearchSchema`) and turns the parsed clauses
 * into the query string it already understands: the URL and the API don't change.
 */

/** A value a filter accepts. */
export interface SearchValue {
  /** What the page gets back (an API value, an id). */
  value: string;
  /** What the visitor types and sees (defaults to `value`). */
  label?: string;
  aliases?: string[];
  /** Shown beside the suggestion, e.g. a count. */
  hint?: string;
}

export type FieldKind = "enum" | "date" | "text" | "number";

/** A filter of a page: `key:value`. */
export interface SearchField {
  key: string;
  aliases?: string[];
  /** What the filter does, shown in the suggestions and the help. */
  description: string;
  kind: FieldKind;
  /** The accepted values (`enum`). */
  values?: SearchValue[];
  /** Whether `a,b` is accepted (`enum`; default true). */
  multiple?: boolean;
  /** Whether `-key:value` is accepted (`enum`; default true). */
  negatable?: boolean;
  /**
   * `enum`: every value still filters (`moi:joueur·euse,mj`: one's own games, in
   * either role); by default every value is the same as no filter.
   */
  everyValueFilters?: boolean;
  /** `date`: also a time of day (`19h`, `19h30`, `19:30`), as `THH:MM`. */
  times?: boolean;
}

export interface SearchSchema {
  fields: SearchField[];
  /** What the free text searches, or null when the page has no text search. */
  text: string | null;
}

/** A problem with part of the query, and how to fix it when there is a likely fix. */
export interface TokenError {
  message: string;
  /** The corrected token, ready to replace it. */
  fix?: string;
}

/** A piece of the query, with its place in the text (for highlighting and editing). */
export interface Token {
  start: number;
  end: number;
  raw: string;
  kind: "field" | "text";
  negated: boolean;
  /** Field tokens: the key as typed, and the raw value after `:`. */
  key?: string;
  value?: string;
  field?: SearchField;
  /** `key:` with nothing after it yet. */
  pending?: boolean;
  error?: TokenError;
}

/** A filter the query asks for, values in their canonical form (`SearchValue.value`, ISO dates, `>=N`). */
export interface Clause {
  field: SearchField;
  negated: boolean;
  values: string[];
}

export interface ParsedQuery {
  tokens: Token[];
  clauses: Clause[];
  /** The free text, words joined by a space. */
  text: string;
  errors: Token[];
}

const TOKEN = /(-?)(\p{L}[\p{L}\d_]*):("[^"]*"?|\S*)|(-?)("[^"]*"?)|(\S+)/gu;

/** Lower case, no accents, no apostrophes: how keys and values compare. */
export function fold(text: string): string {
  return text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .replace(/['’]/g, "");
}

/** A value as typed in a query: quoted when it holds a space. */
export function quote(value: string): string {
  return /\s/.test(value) ? `"${value}"` : value;
}

/** How a value reads in a query and the suggestions. */
export function labelOf(value: SearchValue): string {
  return value.label ?? value.value;
}

function distance(a: string, b: string): number {
  const row = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    let diagonal = row[0]!;
    row[0] = i;
    for (let j = 1; j <= b.length; j++) {
      const above = row[j]!;
      row[j] = Math.min(row[j]! + 1, row[j - 1]! + 1, diagonal + (a[i - 1] === b[j - 1] ? 0 : 1));
      diagonal = above;
    }
  }
  return row[b.length]!;
}

/**
 * The closest of some words, if close enough to be a typo (at most 2 edits).
 *
 * @param word - The mistyped word.
 * @param candidates - The words it may stand for.
 * @returns The closest candidate, or null.
 */
export function closest(word: string, candidates: string[]): string | null {
  let best: string | null = null;
  let score = 3;
  for (const candidate of candidates) {
    const d = distance(fold(word), fold(candidate));
    if (d < score) [best, score] = [candidate, d];
  }
  return best;
}

/** The field a key names (its key or an alias), if any. */
export function fieldOf(schema: SearchSchema, key: string): SearchField | undefined {
  const wanted = fold(key);
  return schema.fields.find((field) => [field.key, ...(field.aliases ?? [])].some((name) => fold(name) === wanted));
}

/** The value of an enum field a typed word names, if any. */
export function valueOf(field: SearchField, typed: string): SearchValue | undefined {
  const wanted = fold(typed);
  return field.values?.find((value) =>
    [value.value, labelOf(value), ...(value.aliases ?? [])].some((name) => fold(name) === wanted),
  );
}

const pad = (n: number) => String(n).padStart(2, "0");
const isoDay = (date: Date) => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;

/**
 * A date as typed in a query, as `AAAA-MM-JJ` or `AAAA-MM-JJTHH:MM`.
 *
 * @param typed - `2026-11-27`, `2026-11-27T14:30`, `aujourdhui`, `hier`, `demain`, `+7j`, `-7j`.
 * @param today - The reference day of the relative dates.
 * @returns The date, or null when it reads as none.
 */
export function parseDate(typed: string, today: Date = new Date()): string | null {
  const word = fold(typed);
  const shift = { aujourdhui: 0, hier: -1, demain: 1 }[word];
  const relative = /^([+-])(\d{1,3})j$/.exec(word);
  const sign = relative?.[1] === "+" ? 1 : -1;
  const days = shift ?? (relative ? Number(relative[2]) * sign : null);
  if (days !== null) {
    const date = new Date(today);
    date.setDate(date.getDate() + days);
    return isoDay(date);
  }
  const match = /^(\d{4})-(\d{2})-(\d{2})(t(\d{2}):(\d{2}))?$/.exec(word);
  if (!match) return null;
  const [, y, m, d, time, h, min] = match;
  const date = new Date(Number(y), Number(m) - 1, Number(d));
  if (date.getMonth() !== Number(m) - 1 || date.getDate() !== Number(d)) return null;
  if (time && (Number(h) > 23 || Number(min) > 59)) return null;
  return time ? `${y}-${m}-${d}T${h}:${min}` : `${y}-${m}-${d}`;
}

interface Checked {
  values: string[];
  error?: TokenError;
}

function checkEnum(field: SearchField, parts: string[], prefix: string): Checked {
  if (parts.length > 1 && field.multiple === false) {
    return { values: [], error: { message: `« ${field.key} » ne prend qu'une valeur`, fix: prefix + parts[0] } };
  }
  const values: string[] = [];
  for (const part of parts) {
    const found = valueOf(field, part);
    if (found) {
      values.push(found.value);
      continue;
    }
    const names = (field.values ?? []).flatMap((value) => [labelOf(value), ...(value.aliases ?? [])]);
    const guess = closest(part, names);
    const error: TokenError = { message: `valeur inconnue pour « ${field.key} »` };
    if (guess) {
      const label = labelOf(valueOf(field, guess)!);
      error.fix = prefix + parts.map((p) => quote(p === part ? label : p)).join(",");
    }
    return { values: [], error };
  }
  return { values };
}

/**
 * A time of day as typed in a query, as `HH:MM`.
 *
 * @param typed - `19h`, `19h30`, `19:30`.
 * @returns The time, or null when it reads as none.
 */
export function parseTime(typed: string): string | null {
  const match = /^(\d{1,2})[h:](\d{2})?$/.exec(fold(typed));
  if (!match || Number(match[1]) > 23 || Number(match[2] ?? 0) > 59) return null;
  return `${match[1]!.padStart(2, "0")}:${match[2] ?? "00"}`;
}

/** How a date or a time value reads in a query: `2026-12-01`, `19h`, `19h30`. */
export function dateLabel(value: string): string {
  if (!value.startsWith("T")) return value;
  const [hours, minutes] = value.slice(1).split(":");
  return `${Number(hours)}h${minutes === "00" ? "" : minutes}`;
}

function checkDate(field: SearchField, parts: string[], today: Date): Checked {
  const typed = parts.length === 1 ? parts[0]! : "";
  const date = typed ? parseDate(typed, today) : null;
  if (date) return { values: [date] };
  const time = field.times && typed ? parseTime(typed) : null;
  if (time) return { values: [`T${time}`] };
  const formats = field.times ? "AAAA-MM-JJ, aujourdhui, +7j ou une heure : 19h" : "AAAA-MM-JJ, aujourdhui, +7j…";
  return { values: [], error: { message: `date attendue (${formats})` } };
}

/**
 * A number condition as typed in a query, in its canonical form.
 *
 * @param typed - `3`, `>3`, `>=3`, `≥3`, `<3`, `<=3`, `≤3`.
 * @returns `3`, `>3`, `>=3`, `<3` or `<=3`; null when it reads as none.
 */
export function parseNumber(typed: string): string | null {
  const match = /^(>=|<=|>|<|=)?(\d{1,6})$/.exec(typed.replace("≥", ">=").replace("≤", "<="));
  if (!match) return null;
  const op = match[1] === "=" ? "" : (match[1] ?? "");
  return `${op}${Number(match[2])}`;
}

/** The inclusive bounds a number condition (`parseNumber`'s form) asks for. */
export function numberBounds(value: string): { min?: number; max?: number } {
  const match = /^(>=|<=|>|<)?(\d+)$/.exec(value);
  if (!match) return {};
  const n = Number(match[2]);
  if (match[1] === ">") return { min: n + 1 };
  if (match[1] === ">=") return { min: n };
  if (match[1] === "<") return { max: n - 1 };
  if (match[1] === "<=") return { max: n };
  return { min: n, max: n };
}

/**
 * Whether a number meets every condition of some clauses (`seo:>50 seo:<80`).
 *
 * @param clauses - The field's clauses.
 * @param n - The row's number, null when it has none (it then meets none).
 * @returns Whether it is kept (true without conditions).
 */
export function meetsNumbers(clauses: Clause[], n: number | null): boolean {
  if (!clauses.length) return true;
  if (n === null) return false;
  return clauses.every((clause) => {
    const { min, max } = numberBounds(clause.values[0]!);
    return (min === undefined || n >= min) && (max === undefined || n <= max);
  });
}

/** The inclusive bounds every condition of some clauses asks for, together. */
export function boundsOf(clauses: Clause[]): { min?: number; max?: number } {
  let min: number | undefined;
  let max: number | undefined;
  for (const clause of clauses) {
    const bounds = numberBounds(clause.values[0]!);
    if (bounds.min !== undefined) min = Math.max(min ?? bounds.min, bounds.min);
    if (bounds.max !== undefined) max = Math.min(max ?? bounds.max, bounds.max);
  }
  return { ...(min !== undefined ? { min } : {}), ...(max !== undefined ? { max } : {}) };
}

function checkNumber(parts: string[]): Checked {
  const value = parts.length === 1 ? parseNumber(parts[0]!) : null;
  return value ? { values: [value] } : { values: [], error: { message: "nombre attendu (3, >3, >=3, <3, <=3)" } };
}

function checkField(token: Token, field: SearchField, today: Date): Checked {
  const typed = token.value!;
  const parts = typed.split(",").filter(Boolean);
  if (token.negated && (field.kind !== "enum" || field.negatable === false)) {
    return { values: [], error: { message: `« ${field.key} » ne peut pas être exclu`, fix: token.raw.slice(1) } };
  }
  if (field.kind === "text") return { values: [typed] };
  if (field.kind === "enum") return checkEnum(field, parts, `${token.negated ? "-" : ""}${token.key}:`);
  if (field.kind === "number") return checkNumber(parts);
  return checkDate(field, parts, today);
}

function fieldToken(token: Token, schema: SearchSchema, today: Date): Clause | null {
  const field = fieldOf(schema, token.key!);
  if (!field) {
    const names = schema.fields.flatMap((f) => [f.key, ...(f.aliases ?? [])]);
    const guess = closest(token.key!, names);
    const target = guess ? fieldOf(schema, guess)!.key : null;
    token.error = {
      message: schema.fields.length ? `filtre inconnu « ${token.key} »` : "cette liste n'a pas de filtres",
      ...(target ? { fix: `${token.negated ? "-" : ""}${target}:${quote(token.value!)}` } : {}),
    };
    return null;
  }
  token.field = field;
  if (!token.value) {
    token.pending = true;
    return null;
  }
  const { values, error } = checkField(token, field, today);
  if (error) {
    token.error = error;
    return null;
  }
  return { field, negated: token.negated, values };
}

/**
 * Read a query against a page's fields.
 *
 * @param input - The query as typed.
 * @param schema - The page's fields and whether it searches text.
 * @param today - The reference day of relative dates (tests).
 * @returns Its tokens (for highlighting), the valid clauses, the free text and the errors.
 */
export function parseQuery(input: string, schema: SearchSchema, today: Date = new Date()): ParsedQuery {
  const tokens: Token[] = [];
  const clauses: Clause[] = [];
  const words: string[] = [];
  for (const match of input.matchAll(TOKEN)) {
    const base = { start: match.index, end: match.index + match[0].length, raw: match[0] };
    // Without filters, `https://…` or `10:30` is just text.
    if (match[2] !== undefined && schema.fields.length) {
      const token: Token = {
        ...base,
        kind: "field",
        negated: match[1] === "-",
        key: match[2],
        value: match[3]!.replace(/^"|"$/g, ""),
      };
      const clause = fieldToken(token, schema, today);
      if (clause) clauses.push(clause);
      tokens.push(token);
      continue;
    }
    const quoted = match[5] !== undefined;
    const word = quoted ? match[5]!.replace(/^"|"$/g, "") : (match[6] ?? match[0]);
    const token: Token = { ...base, kind: "text", negated: false, value: word };
    if (schema.text === null) token.error = { message: "cette liste ne cherche pas dans le texte : utilisez un filtre" };
    else if (word) words.push(word);
    tokens.push(token);
  }
  return { tokens, clauses, text: words.join(" "), errors: tokens.filter((token) => token.error) };
}

/** The clause of a field, if the query has one. */
export function clauseOf(parsed: ParsedQuery, key: string): Clause | undefined {
  return parsed.clauses.find((clause) => clause.field.key === key);
}

/** Every clause of a field (`après:+7j après:19h`). */
export function clausesOf(parsed: ParsedQuery, key: string): Clause[] {
  return parsed.clauses.filter((clause) => clause.field.key === key);
}

/**
 * How a choice among an enum's values reads: nothing when it is all of them
 * (unless `everyValueFilters`) or none, else the shorter of `clé:a,b` and
 * `-clé:c` (exclusions spelt out).
 *
 * @param field - An enum field.
 * @param selected - The values kept.
 * @returns A `formatQuery` part.
 */
export function enumClause(field: SearchField, selected: readonly string[]): [SearchField, string[], boolean] {
  const offered = (field.values ?? []).map((value) => value.value);
  const kept = offered.filter((value) => selected.includes(value));
  const left = offered.filter((value) => !kept.includes(value));
  if (!kept.length || (!left.length && !field.everyValueFilters)) return [field, [], false];
  return field.negatable !== false && left.length && left.length < kept.length ? [field, left, true] : [field, kept, false];
}

/** The values an enum field keeps after its clauses (all of them without one), or null when it has none. */
function selectionOf(parsed: ParsedQuery, field: SearchField): string[] | null {
  const clauses = parsed.clauses.filter((clause) => clause.field === field);
  if (!clauses.length) return null;
  let kept = (field.values ?? []).map((value) => value.value);
  for (const clause of clauses) {
    kept = kept.filter((value) => clause.values.includes(value) !== clause.negated);
  }
  return kept;
}

/** Replace a field's tokens by one clause (at the first one's place, else at the end). */
function rewriteField(query: string, parsed: ParsedQuery, field: SearchField, clause: string): string {
  const tokens = parsed.tokens.filter((token) => token.field === field && !token.error);
  let text = query;
  for (const [index, token] of [...tokens.entries()].reverse()) {
    text = text.slice(0, token.start) + (index === 0 ? clause : "") + text.slice(token.end);
  }
  if (!tokens.length && clause) text = `${text} ${clause}`;
  return text.replace(/\s+/g, " ").trim();
}

interface QuickClause {
  parsed: ParsedQuery;
  quick: Clause;
  /** An enum taking several values: the quick query adds or removes values. */
  set: boolean;
}

function quickClause(query: string, quick: string, schema: SearchSchema): QuickClause | null {
  const clause = parseQuery(quick, schema).clauses[0];
  if (!clause) return null;
  const set = clause.field.kind === "enum" && clause.field.multiple !== false;
  return { parsed: parseQuery(query, schema), quick: clause, set };
}

const sameValues = (a: string[], b: string[]) => a.length === b.length && a.every((value) => b.includes(value));

/**
 * Whether a quick query (one clause) is part of a query, as its button shows it.
 *
 * For an enum taking several values: `clé:a` when `a` is kept by a clause of
 * that field, `-clé:a` when the field reads as exclusions and `a` is one. Any
 * other clause: when the query has it as such.
 *
 * @param query - The applied query.
 * @param quick - The quick query, one clause.
 * @param schema - The page's fields.
 * @returns Whether its button is pressed.
 */
export function quickApplied(query: string, quick: string, schema: SearchSchema): boolean {
  const found = quickClause(query, quick, schema);
  if (!found) return false;
  const { parsed, quick: clause, set } = found;
  if (!set) {
    return parsed.clauses.some(
      (other) => other.field === clause.field && other.negated === clause.negated && sameValues(other.values, clause.values),
    );
  }
  const kept = selectionOf(parsed, clause.field);
  if (kept === null) return false;
  if (!clause.negated) return clause.values.every((value) => kept.includes(value));
  const [, , negated] = enumClause(clause.field, kept);
  return negated && clause.values.every((value) => !kept.includes(value));
}

/**
 * Whether two queries ask for the same thing, whatever the order of their
 * clauses and values, the case and accents of their text.
 *
 * @param a - A query.
 * @param b - Another one.
 * @param schema - The page's fields.
 * @returns Whether they are the same search.
 */
export function sameSearch(a: string, b: string, schema: SearchSchema): boolean {
  const byText = (a: string, b: string) => a.localeCompare(b);
  const key = (query: string) => {
    const parsed = parseQuery(query, schema);
    const clauses = parsed.clauses.map(
      (clause) => `${clause.negated ? "-" : ""}${clause.field.key}:${[...clause.values].sort(byText).join(",")}`,
    );
    return [fold(parsed.text), ...clauses.sort(byText)].join(" ");
  };
  return key(a) === key(b);
}

/**
 * Add a quick query (one clause) to a query, or take it out when it is there.
 *
 * An enum taking several values keeps one clause: `statut:ouverte` +
 * « Complètes » = `statut:ouverte,complète`; « Sauf brouillons » reads
 * `-statut:brouillon` (everything else), or drops brouillon from exclusions
 * already there. Any other clause is added as typed, or removed.
 *
 * @param query - The applied query.
 * @param quick - The quick query, one clause.
 * @param schema - The page's fields.
 * @returns The new query.
 */
export function toggleQuick(query: string, quick: string, schema: SearchSchema): string {
  const found = quickClause(query, quick, schema);
  if (!found) return query;
  if (!found.set) return toggleClause(query, quick, found, schema);
  const { parsed, quick: clause } = found;
  const next = nextSelection(clause, selectionOf(parsed, clause.field), quickApplied(query, quick, schema));
  return rewriteField(query, parsed, clause.field, formatQuery([enumClause(clause.field, next)]));
}

/** A clause that is not a set of values: taken out when there, else added (or replacing a one-value field's). */
function toggleClause(query: string, quick: string, { parsed, quick: clause }: QuickClause, schema: SearchSchema): string {
  const field = clause.field;
  const same = parsed.tokens.filter((token) => {
    if (token.field !== field || token.error) return false;
    const other = parseQuery(token.raw, schema).clauses[0];
    return other?.negated === clause.negated && sameValues(other.values, clause.values);
  });
  if (same.length) return rewriteField(query, { ...parsed, tokens: same }, field, "");
  return field.kind === "enum" ? rewriteField(query, parsed, field, quick) : `${query} ${quick}`.trim();
}

/** The values an enum keeps once a quick query is toggled (see `toggleQuick`). */
function nextSelection(clause: Clause, kept: string[] | null, pressed: boolean): string[] {
  const without = (values: string[]) => values.filter((value) => !clause.values.includes(value));
  if (!clause.negated) {
    if (pressed) return without(kept!);
    return kept === null ? clause.values : [...kept, ...clause.values];
  }
  if (pressed) return [...kept!, ...clause.values];
  const fromExclusions = kept !== null && enumClause(clause.field, kept)[2];
  return without(fromExclusions ? kept : (clause.field.values ?? []).map((value) => value.value));
}

/**
 * The query that gives some filters back (the URL's filters shown in the field).
 *
 * @param parts - Clauses as `[field, values, negated?]`, then the free text.
 * @returns The query, with labels for values.
 */
export function formatQuery(parts: [SearchField, string[], boolean?][], text = ""): string {
  const clauses = parts
    .filter(([, values]) => values.length)
    .map(([field, values, negated]) => {
      const labels = values.map((value) => {
        if (field.kind === "date") return dateLabel(value);
        if (field.kind === "number") return value;
        const known = field.values?.find((candidate) => candidate.value === value);
        return quote(known ? labelOf(known) : value);
      });
      return `${negated ? "-" : ""}${field.key}:${labels.join(",")}`;
    });
  // Free text that would read as a filter (`Alien: la Colonie`) goes in quotes.
  const words = text.trim().replaceAll('"', "");
  return [...clauses, /:/.test(words) ? `"${words}"` : words].filter(Boolean).join(" ");
}

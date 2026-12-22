<script setup lang="ts">
/**
 * A list's search: one field for free text and `clé:valeur` filters
 * (`../search/query.ts`), coloured as typed, with suggestions, corrections,
 * quick queries and the active filters as removable chips.
 *
 * WAI-ARIA combobox pattern: the input keeps focus, ↑/↓ move in the
 * suggestions, Tab or Enter on a chosen one completes it, Enter otherwise
 * searches, Escape closes. `/` anywhere on the page goes to the field.
 *
 * The page owns the applied query (`query`, read from its URL) and turns the
 * parsed clauses of `search` into its own query string.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";

import {
  fieldOf,
  labelOf,
  parseQuery,
  quickApplied,
  sameSearch,
  toggleQuick,
  valueOf,
  type ParsedQuery,
  type SearchSchema,
  type Token,
} from "../search/query";
import { suggest, type Suggestion } from "../search/suggest";

export interface QuickQuery {
  label: string;
  query: string;
  /** Why this one (e.g. "le système le plus joué ces 12 derniers mois"). */
  title?: string;
  /** Quick queries of another group are set apart. */
  group?: string;
  /**
   * The drop-down holding it (its button's label): the quick queries of a menu
   * gather where its first one is, the bar keeping only the most used ones.
   */
  menu?: string;
  /** Phosphor icon class, e.g. "ph-crown". */
  icon?: string;
  /** Inline colours (a special event's). */
  style?: Record<string, string>;
  /**
   * A ready-made search (any number of clauses): it replaces the search, even
   * with `quickToggles`, and is pressed while the search is the same.
   */
  replaces?: boolean;
  /** Why it cannot be clicked now (e.g. the default status, alone): shown as its tooltip. */
  locked?: string;
}

const props = defineProps<{
  /** The input's id (and the prefix of the other ids). */
  inputId: string;
  /** The accessible name of the field and the search landmark. */
  label: string;
  placeholder: string;
  schema: SearchSchema;
  /** The applied query (from the URL). */
  query: string;
  quick?: QuickQuery[];
  /**
   * Quick queries (one clause each) add to the search or come out of it,
   * pressed while applied (`toggleQuick`); otherwise each replaces the search.
   */
  quickToggles?: boolean;
}>();
const emit = defineEmits<{ search: [parsed: ParsedQuery, query: string] }>();

const listboxId = `${props.inputId}-list`;
const diagId = `${props.inputId}-diag`;
const helpId = `${props.inputId}-help`;
const optionId = (index: number) => `${listboxId}-opt-${index}`;

const input = ref<HTMLInputElement | null>(null);
const text = ref(props.query);
watch(
  () => props.query,
  (value) => (text.value = value),
);
const parsed = computed(() => parseQuery(text.value, props.schema));
const applied = computed(() => parseQuery(props.query, props.schema));

// ── Each filter its colour (accent text, checked on the opaque field and chips) ──
const TONES = [
  "text-primary",
  "text-campaign-accent",
  "text-oneshot-accent",
  "text-warning-accent",
  "text-info-accent",
] as const;
const optionTone = (option: Suggestion) => toneOf(option.label.replace(/^-/, "").split(":")[0]!);
function toneOf(key: string): string {
  const field = fieldOf(props.schema, key);
  const index = field ? props.schema.fields.indexOf(field) : -1;
  return index < 0 ? "" : TONES[index % TONES.length]!;
}

// ── Highlighting: a copy of the text behind the transparent input ──
interface Piece {
  text: string;
  cls: string;
}
function piecesOf(token: Token): Piece[] {
  const bad = token.error ? " search-bad" : "";
  if (token.kind === "text") return [{ text: token.raw, cls: bad.trim() }];
  const sign = token.negated ? 1 : 0;
  const key = token.raw.slice(sign, sign + token.key!.length + 1);
  return [
    ...(token.negated ? [{ text: "-", cls: "text-error-accent" + bad }] : []),
    { text: key, cls: (toneOf(token.key!) || "text-primary") + bad },
    { text: token.raw.slice(sign + key.length), cls: bad.trim() },
  ];
}
const pieces = computed<Piece[]>(() => {
  const out: Piece[] = [];
  let at = 0;
  for (const token of parsed.value.tokens) {
    out.push({ text: text.value.slice(at, token.start), cls: "" }, ...piecesOf(token));
    at = token.end;
  }
  out.push({ text: text.value.slice(at) + " ", cls: "" });
  return out;
});
const scroll = ref(0);
const syncScroll = () => (scroll.value = input.value?.scrollLeft ?? 0);

// ── Suggestions ──
const focused = ref(false);
const options = ref<Suggestion[]>([]);
const groups = ref<{ title: string; from: number; to: number }[]>([]);
const active = ref(-1);
const open = computed(() => focused.value && options.value.length > 0);

function refresh(): void {
  const caret = input.value?.selectionStart ?? text.value.length;
  const found = suggest(text.value, caret, props.schema);
  options.value = found.flatMap((group) => group.options);
  let from = 0;
  groups.value = found.map((group) => {
    const range = { title: group.title, from, to: from + group.options.length };
    from = range.to;
    return range;
  });
  active.value = -1;
}
function close(): void {
  options.value = [];
  groups.value = [];
  active.value = -1;
}
function move(step: number): void {
  if (!open.value) return refresh();
  const count = options.value.length;
  active.value = (active.value + step + count + (active.value < 0 && step < 0 ? 1 : 0)) % count;
  void nextTick(() => document.getElementById(optionId(active.value))?.scrollIntoView({ block: "nearest" }));
}
function replace(start: number, end: number, insert: string): void {
  const before = text.value.slice(0, start);
  const after = text.value.slice(end).replace(/^\s+/, "");
  const gap = before && !/\s$/.test(before) ? " " : "";
  const tail = after && !/\s$/.test(insert) ? " " : "";
  text.value = before + gap + insert + tail + after;
  const caret = (before + gap + insert).length;
  void nextTick(() => {
    input.value?.setSelectionRange(caret, caret);
    syncScroll();
    refresh();
  });
}
function accept(index: number): void {
  const option = options.value[index];
  if (option) replace(option.start, option.end, option.insert);
}

// ── Searching ──
const tried = ref(false);
/** Mistakes are pointed out once the visitor tried to search, not while typing. */
const shownErrors = computed(() => (tried.value ? parsed.value.errors : []));
function submit(): void {
  tried.value = true;
  if (parsed.value.errors.length) {
    input.value?.focus();
    return;
  }
  close();
  const query = text.value.trim().replace(/\s+/g, " ");
  emit("search", parsed.value, query);
}
function run(query: string): void {
  text.value = query;
  submit();
}
function fix(token: Token): void {
  text.value = text.value.slice(0, token.start) + token.error!.fix! + text.value.slice(token.end);
  if (!parseQuery(text.value, props.schema).errors.length) submit();
}
function reset(): void {
  run("");
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    move(event.key === "ArrowDown" ? 1 : -1);
  } else if (event.key === "Tab" && open.value && !event.shiftKey) {
    event.preventDefault();
    accept(Math.max(active.value, 0));
  } else if (event.key === "Enter") {
    event.preventDefault();
    if (open.value && active.value >= 0) accept(active.value);
    else submit();
  } else if (event.key === "Escape" && open.value) {
    event.preventDefault();
    close();
  }
}
function onInput(): void {
  tried.value = false;
  syncScroll();
  refresh();
}

// ── Active filters, from the applied query ──
interface Chip {
  key: string;
  /** The filter's name, coloured, then its values. */
  name: string;
  tone: string;
  label: string;
  tokens: Token[];
  /** The filter's field (none for the text). */
  field?: SearchSchema["fields"][number];
  negated: boolean;
}
const chips = computed<Chip[]>(() => {
  const tokens = applied.value.tokens.filter((token) => !token.error && !token.pending);
  const result: Chip[] = tokens
    .filter((token) => token.kind === "field")
    .map((token) => {
      const field = fieldOf(props.schema, token.key!)!;
      const values = token
        .value!.split(",")
        .filter(Boolean)
        .map((value) => {
          const known = valueOf(field, value);
          return known ? labelOf(known) : value;
        });
      const name = `${field.key}${token.negated ? " sauf" : ""}`;
      return {
        key: `${token.start}`,
        name,
        tone: toneOf(field.key),
        label: `${name} : ${values.join(" ou ")}`,
        tokens: [token],
        field,
        negated: token.negated,
      };
    });
  const words = tokens.filter((token) => token.kind === "text");
  if (words.length) {
    result.push({
      key: "text",
      name: "texte",
      tone: "",
      label: `texte : ${applied.value.text}`,
      tokens: words,
      negated: false,
    });
  }
  return result;
});
function removeChip(chip: Chip): void {
  let query = props.query;
  for (const token of [...chip.tokens].reverse()) query = query.slice(0, token.start) + query.slice(token.end);
  run(query.replace(/\s+/g, " ").trim());
}
/** Whether a chip's filter can be turned the other way (keep ↔ leave out). */
function invertible(chip: Chip): boolean {
  const field = chip.field;
  return field?.kind === "enum" && field.negatable !== false && field.multiple !== false;
}
function invertChip(chip: Chip): void {
  const token = chip.tokens[0]!;
  const raw = token.negated ? token.raw.slice(1) : `-${token.raw}`;
  run(`${props.query.slice(0, token.start)}${raw}${props.query.slice(token.end)}`);
}

// ── Quick queries: replace the search, or (`quickToggles`) add to it ──
interface QuickButton extends QuickQuery {
  pressed?: boolean;
  /** A new group starts here. */
  divider: boolean;
}
/** Whether a quick query replaces the search (else it is a filter, added or taken out). */
const replacing = (item: QuickQuery) => !props.quickToggles || Boolean(item.replaces);
function quickButtonsOf(items: QuickQuery[]): QuickButton[] {
  return items.map((item, index, all) => ({
    ...item,
    pressed: !props.quickToggles
      ? undefined
      : item.replaces
        ? sameSearch(props.query, item.query, props.schema)
        : quickApplied(props.query, item.query, props.schema),
    divider: index > 0 && item.group !== all[index - 1]!.group,
  }));
}
/** The ready-made searches (all quick queries without `quickToggles`). */
const quickButtons = computed(() => quickButtonsOf((props.quick ?? []).filter(replacing)));
/** With `quickToggles`, the filters added to the search. */
const filterButtons = computed(() => quickButtonsOf((props.quick ?? []).filter((item) => !replacing(item))));

/** The bar's entries: a quick query, or a drop-down of the quick queries of a menu. */
type QuickEntry =
  | { kind: "button"; item: QuickButton }
  | { kind: "menu"; id: string; label: string; items: QuickButton[]; pressed: number };
/** The entries of some quick queries; `first`: the number of drop-downs before them (their ids). */
function entriesOf(buttons: QuickButton[], first = 0): QuickEntry[] {
  const entries: QuickEntry[] = [];
  const menus = new Map<string, Extract<QuickEntry, { kind: "menu" }>>();
  for (const item of buttons) {
    if (!item.menu) {
      entries.push({ kind: "button", item });
      continue;
    }
    let menu = menus.get(item.menu);
    if (!menu) {
      menu = { kind: "menu", id: `${props.inputId}-menu-${first + menus.size}`, label: item.menu, items: [], pressed: 0 };
      menus.set(item.menu, menu);
      entries.push(menu);
    }
    menu.items.push(item);
    if (item.pressed) menu.pressed += 1;
  }
  return entries;
}
/** The bar's two groups, on one line: the ready-made searches, then the filters. */
const quickGroups = computed(() => {
  const searches = entriesOf(quickButtons.value);
  const menus = searches.filter((entry) => entry.kind === "menu").length;
  return [
    { label: "Requêtes rapides", name: "Requêtes rapides", entries: searches },
    { label: "Filtres", name: "Filtres rapides, à ajouter à la recherche", entries: entriesOf(filterButtons.value, menus) },
  ].filter((group) => group.entries.length);
});
const openMenu = ref<string | null>(null);
const menuButtons = ref<Record<string, HTMLButtonElement | null>>({});
function toggleMenu(label: string): void {
  openMenu.value = openMenu.value === label ? null : label;
}
function closeMenu(focus = false): void {
  const label = openMenu.value;
  openMenu.value = null;
  if (focus && label) menuButtons.value[label]?.focus();
}
/** Leaving a drop-down (focus or click elsewhere) closes it. */
function onMenuFocusOut(event: FocusEvent): void {
  const wrapper = event.currentTarget as HTMLElement;
  if (!wrapper.contains(event.relatedTarget as Node | null)) closeMenu();
}
function runQuick(item: QuickButton): void {
  if (item.locked) return;
  if (replacing(item)) run(item.pressed ? "" : item.query);
  else run(toggleQuick(props.query, item.query, props.schema));
}

// ── Help and the "/" shortcut ──
const helpOpen = ref(false);
function onShortcut(event: KeyboardEvent): void {
  const target = event.target as HTMLElement | null;
  if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
  if (target?.closest("input, textarea, select, [contenteditable]")) return;
  event.preventDefault();
  input.value?.focus();
}
onMounted(() => document.addEventListener("keydown", onShortcut));
onBeforeUnmount(() => document.removeEventListener("keydown", onShortcut));

const valuesOf = (key: string) => {
  const field = fieldOf(props.schema, key)!;
  if (field.kind === "date") return field.times ? "AAAA-MM-JJ, aujourdhui, +7j, 19h…" : "AAAA-MM-JJ, aujourdhui, -7j…";
  if (field.kind === "number") return "3, >3, >=3, <3, <=3";
  const labels = (field.values ?? []).map(labelOf);
  if (field.kind === "text" && !labels.length) return "texte";
  return labels.length > 6 ? `${labels.slice(0, 6).join(", ")}…` : labels.join(", ");
};
</script>

<template>
  <form role="search" :aria-label="label" class="glass-nav bg-base-100 rounded-box my-3 p-2 space-y-2" @submit.prevent="submit">
    <div class="flex gap-2 items-start">
      <div class="relative grow min-w-0">
        <div data-tour="search-field" class="input w-full flex items-center gap-2">
          <i class="ph ph-magnifying-glass text-base-content/70" aria-hidden="true"></i>
          <div class="search-editor">
            <div class="search-hl" aria-hidden="true">
              <span :style="{ transform: `translateX(${-scroll}px)` }"
                ><span v-for="(piece, index) in pieces" :key="index" :class="piece.cls">{{ piece.text }}</span></span
              >
            </div>
            <input
              :id="inputId"
              ref="input"
              v-model="text"
              type="text"
              role="combobox"
              :aria-label="label"
              :placeholder="placeholder"
              aria-autocomplete="list"
              :aria-expanded="open"
              :aria-controls="listboxId"
              :aria-activedescendant="open && active >= 0 ? optionId(active) : undefined"
              :aria-describedby="shownErrors.length ? diagId : undefined"
              :aria-invalid="shownErrors.length ? 'true' : undefined"
              autocomplete="off"
              spellcheck="false"
              @input="onInput"
              @keydown="onKeydown"
              @keyup="syncScroll"
              @scroll="syncScroll"
              @focus="
                focused = true;
                refresh();
              "
              @click="refresh"
              @blur="
                focused = false;
                close();
              "
            />
          </div>
          <button
            type="button"
            class="btn btn-ghost btn-xs btn-circle"
            :aria-expanded="helpOpen"
            :aria-controls="helpId"
            data-tour="search-help"
            aria-label="Aide sur la recherche"
            @click="helpOpen = !helpOpen"
          >
            <i class="ph ph-question" aria-hidden="true"></i>
          </button>
        </div>
        <ul
          :id="listboxId"
          role="listbox"
          aria-label="Suggestions"
          class="menu menu-sm bg-base-100 rounded-box shadow-lg border border-base-300 absolute z-30 mt-1 w-full max-h-80 overflow-y-auto flex-nowrap"
          :class="{ hidden: !open }"
        >
          <template v-for="group in groups" :key="group.title">
            <li class="menu-title" role="presentation">{{ group.title }}</li>
            <li
              v-for="index in group.to - group.from"
              :id="optionId(group.from + index - 1)"
              :key="group.from + index"
              role="option"
              :aria-selected="group.from + index - 1 === active"
            >
              <a
                class="grid grid-cols-[auto_1fr_auto] gap-3"
                :class="{ 'menu-active': group.from + index - 1 === active }"
                @mousedown.prevent="accept(group.from + index - 1)"
              >
                <!-- No accent on the active option: its background is the dark neutral. -->
                <span
                  class="font-mono"
                  :class="group.from + index - 1 === active ? '' : optionTone(options[group.from + index - 1]!)"
                  >{{
                  options[group.from + index - 1]!.label
                }}</span>
                <span class="truncate text-base-content/70">{{ options[group.from + index - 1]!.description }}</span>
                <span class="text-xs text-base-content/70 tabular-nums">{{ options[group.from + index - 1]!.hint }}</span>
              </a>
            </li>
          </template>
          <li role="presentation" class="text-xs text-base-content/70 px-3 pt-2 border-t border-base-300 mt-1">
            Tab : compléter · ↑ ↓ : choisir · Entrée : rechercher · Échap : fermer
          </li>
        </ul>
      </div>
      <!-- On a phone the buttons keep to the field's row (icons only): the suggestions open below. -->
      <button type="submit" class="btn btn-primary max-sm:btn-square">
        <i class="ph ph-magnifying-glass sm:hidden" aria-hidden="true"></i>
        <span class="max-sm:sr-only">Rechercher</span>
      </button>
      <button v-if="query" type="button" class="btn btn-ghost max-sm:btn-square" @click="reset">
        <i class="ph ph-x-circle sm:hidden" aria-hidden="true"></i>
        <span class="max-sm:sr-only">Réinitialiser</span>
      </button>
    </div>

    <div v-if="shownErrors.length" :id="diagId" role="alert" class="space-y-1">
      <p v-for="token in shownErrors" :key="token.start" class="flex flex-wrap items-center gap-2 text-sm">
        <i class="ph-fill ph-warning-circle text-error" aria-hidden="true"></i>
        <span><span class="font-mono font-bold">{{ token.raw }}</span> : {{ token.error!.message }}.</span>
        <button v-if="token.error!.fix" type="button" class="btn btn-xs btn-outline" @click="fix(token)">
          Corriger en <span class="font-mono">{{ token.error!.fix }}</span>
        </button>
      </p>
    </div>

    <div v-if="helpOpen" :id="helpId" class="bg-base-100 rounded-lg border border-base-300 p-3 text-sm space-y-2">
      <p class="font-bold">Comment chercher</p>
      <ul class="space-y-1">
        <li v-if="schema.text"><code>mot "deux mots"</code> : du texte, cherché dans {{ schema.text }}.</li>
        <li v-if="schema.fields.length"><code>clé:valeur</code> : un filtre ; <code>clé:a,b</code> : l'une ou l'autre.</li>
        <li v-if="schema.fields.some((f) => f.kind === 'enum' && f.negatable !== false)"><code>-clé:valeur</code> : tout sauf cette valeur.</li>
        <li>Majuscules et accents ignorés ; <kbd class="kbd kbd-xs">/</kbd> ramène au champ.</li>
      </ul>
      <table v-if="schema.fields.length" class="table table-xs">
        <caption class="sr-only">Les filtres de cette liste</caption>
        <thead>
          <tr><th scope="col">Clé</th><th scope="col">Filtre</th><th scope="col">Valeurs</th></tr>
        </thead>
        <tbody>
          <tr v-for="field in schema.fields" :key="field.key">
            <th scope="row" class="font-mono font-normal">
              {{ field.key }}<span v-if="field.aliases?.length" class="block text-base-content/70">{{ field.aliases.join(", ") }}</span>
            </th>
            <td>{{ field.description }}</td>
            <td>{{ valuesOf(field.key) }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="chips.length" class="flex flex-wrap items-center gap-1.5" aria-label="Filtres actifs" role="group">
      <span class="text-xs font-bold text-base-content/70">Filtres actifs</span>
      <span
        v-for="chip in chips"
        :key="chip.key"
        class="badge bg-base-100 gap-1 pe-0.5"
        :class="chip.negated ? 'border-dashed border-base-content/70' : 'border-base-300'"
      >
        <i v-if="chip.negated" class="ph ph-minus-circle" aria-hidden="true"></i>
        <span class="font-semibold" :class="chip.tone">{{ chip.name }}</span> : {{ chip.label.slice(chip.name.length + 3) }}
        <button
          v-if="invertible(chip)"
          type="button"
          class="btn btn-ghost btn-xs btn-circle"
          :aria-label="`${chip.negated ? 'Garder plutôt' : 'Exclure plutôt'} : ${chip.label}`"
          :title="chip.negated ? 'Garder plutôt' : 'Exclure plutôt'"
          @click="invertChip(chip)"
        >
          <i class="ph ph-arrows-left-right" aria-hidden="true"></i>
        </button>
        <button type="button" class="btn btn-ghost btn-xs btn-circle" :aria-label="`Retirer le filtre ${chip.label}`" @click="removeChip(chip)">
          <i class="ph ph-x" aria-hidden="true"></i>
        </button>
      </span>
    </div>

    <div data-tour="search-quick" v-if="quickGroups.length" class="flex flex-wrap items-center gap-x-3 gap-y-1.5">
      <div
        v-for="quickGroup in quickGroups"
        :key="quickGroup.label"
        class="flex flex-wrap items-center gap-1.5"
        role="group"
        :aria-label="quickGroup.name"
      >
        <span class="text-xs font-bold text-base-content/70">{{ quickGroup.label }}</span>
        <template v-for="entry in quickGroup.entries" :key="entry.kind === 'menu' ? `menu-${entry.label}` : entry.item.query">
          <template v-if="entry.kind === 'button'">
            <span v-if="entry.item.divider" class="w-px h-4 bg-base-content/30 mx-0.5" aria-hidden="true"></span>
            <button
              type="button"
              class="btn btn-xs"
              :class="[
                entry.item.style ? 'border-0' : entry.item.pressed ? 'btn-primary' : 'btn-outline',
                entry.item.style && entry.item.pressed ? 'ring-2 ring-offset-1 ring-base-content' : '',
                !entry.item.style && !entry.item.pressed && entry.item.query.startsWith('-') ? 'border-dashed' : '',
              ]"
              :style="entry.item.style"
              :title="entry.item.locked ?? entry.item.title ?? entry.item.query"
              :aria-pressed="entry.item.pressed"
              :aria-disabled="entry.item.locked ? 'true' : undefined"
              @click="runQuick(entry.item)"
            >
              <i v-if="entry.item.pressed" class="ph ph-check" aria-hidden="true"></i>
              <i v-else-if="entry.item.icon" class="ph" :class="entry.item.icon" aria-hidden="true"></i>
              {{ entry.item.label }}
            </button>
          </template>
          <div
            v-else
            class="relative"
            @focusout="onMenuFocusOut"
            @keydown.esc.stop.prevent="closeMenu(true)"
          >
            <button
              :ref="(el) => (menuButtons[entry.label] = el as HTMLButtonElement | null)"
              type="button"
              class="btn btn-xs gap-1"
              :class="entry.pressed ? 'btn-primary btn-soft' : 'btn-outline'"
              :aria-expanded="openMenu === entry.label"
              :aria-controls="entry.id"
              @click="toggleMenu(entry.label)"
            >
              {{ entry.label }}
              <span v-if="entry.pressed" class="badge badge-xs badge-primary">
                {{ entry.pressed }}<span class="sr-only"> appliquée{{ entry.pressed > 1 ? "s" : "" }}</span>
              </span>
              <i class="ph ph-caret-down" aria-hidden="true"></i>
            </button>
            <!-- Opaque and out of the flow: not `rounded-box` (the glass rule would make it a relative block). -->
            <div
              v-show="openMenu === entry.label"
              :id="entry.id"
              class="absolute z-30 mt-1 start-0 min-w-48 bg-base-100 border border-base-300 rounded-lg shadow-lg p-1.5 flex flex-col gap-1"
            >
              <template v-for="item in entry.items" :key="item.query">
                <hr v-if="item.divider && item !== entry.items[0]" class="border-base-300 my-0.5" aria-hidden="true" />
                <button
                  type="button"
                  class="btn btn-xs btn-ghost justify-start font-normal"
                  :class="{
                  'btn-active': item.pressed,
                  'border-dashed': !item.pressed && item.query.startsWith('-'),
                  'cursor-not-allowed': item.locked,
                }"
                  :title="item.locked ?? item.title ?? item.query"
                  :aria-pressed="item.pressed"
                  :aria-disabled="item.locked ? 'true' : undefined"
                  @click="runQuick(item)"
                >
                  <i v-if="item.pressed" class="ph ph-check" aria-hidden="true"></i>
                  <i v-else-if="item.icon" class="ph" :class="item.icon" aria-hidden="true"></i>
                  <span v-else class="w-3.5" aria-hidden="true"></span>
                  {{ item.label }}
                </button>
              </template>
            </div>
          </div>
        </template>
      </div>
    </div>
    <slot name="extra" />
  </form>
</template>

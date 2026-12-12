<script setup lang="ts">
/**
 * A select whose options are filtered as one types (`../search/match.ts`:
 * accents, case and word order ignored, initials, typos, best first): for long
 * lists such as the systems. The model is the chosen option's value,
 * "" when none; a parent setting it to "" empties the field.
 *
 * WAI-ARIA combobox pattern: `aria-expanded`, `aria-controls`,
 * `aria-activedescendant`, ↑/↓/Enter/Escape, the input keeps focus. Text that
 * names no option leaves the field invalid, so the form's own validation stops
 * on it.
 */
import { computed, nextTick, ref, watch } from "vue";

import { rankMatches } from "../search/match";
import { fold } from "../search/query";

export interface SearchableOption {
  value: string;
  label: string;
}

const props = defineProps<{
  /** The input's id (and the prefix of the listbox's ids). */
  inputId: string;
  options: SearchableOption[];
  required?: boolean;
  placeholder?: string;
  /** Shown when the text matches no option. */
  noMatch?: string;
  /** The validity message when the text names no option. */
  invalidMessage?: string;
}>();
const model = defineModel<string>({ required: true });

const listboxId = `${props.inputId}-list`;
const input = ref<HTMLInputElement | null>(null);
const term = ref("");
const open = ref(false);
const active = ref(-1);

const labelOf = (value: string) => props.options.find((option) => option.value === value)?.label ?? "";
const optionId = (index: number) => `${listboxId}-opt-${index}`;

// The chosen option's label shows the whole list; any other text filters it.
const matches = computed(() => {
  const typed = fold(term.value.trim());
  if (!typed || (model.value && term.value === labelOf(model.value))) return props.options;
  return rankMatches(term.value, props.options, (option) => option.label);
});

// The last value this field set itself (typing, a pick): its text is already right.
let emitted: string | null = null;
function emit(value: string): void {
  emitted = value;
  model.value = value;
}

watch(
  [model, () => props.options],
  () => {
    if (model.value === emitted) return;
    // Set from outside (a saved default, a loaded game, emptied once added): show its name.
    emitted = null;
    term.value = model.value ? labelOf(model.value) : "";
  },
  { immediate: true },
);

watch(
  [model, term, input],
  () => {
    const unnamed = term.value.trim() !== "" && !model.value;
    input.value?.setCustomValidity(unnamed ? (props.invalidMessage ?? "Choisissez une option dans la liste.") : "");
  },
  { immediate: true },
);

function show(): void {
  open.value = true;
  active.value = matches.value.findIndex((option) => option.value === model.value);
}

function close(): void {
  open.value = false;
  active.value = -1;
}

function onInput(): void {
  // Typing the exact name of an option picks it; anything else unpicks.
  const typed = fold(term.value.trim());
  emit(props.options.find((option) => fold(option.label) === typed)?.value ?? "");
  open.value = true;
  active.value = matches.value.length ? 0 : -1;
}

function select(index: number): void {
  const option = matches.value[index];
  if (!option) return;
  term.value = option.label;
  emit(option.value);
  close();
}

function move(step: number): void {
  const count = matches.value.length;
  if (!open.value) show();
  if (count === 0) return;
  active.value = active.value < 0 ? (step > 0 ? 0 : count - 1) : (active.value + step + count) % count;
  void nextTick(() => document.getElementById(optionId(active.value))?.scrollIntoView?.({ block: "nearest" }));
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    move(event.key === "ArrowDown" ? 1 : -1);
  } else if (event.key === "Enter" && open.value && active.value >= 0) {
    event.preventDefault();
    select(active.value);
  } else if (event.key === "Escape" && open.value) {
    event.stopPropagation(); // closes the list, not what holds the field
    close();
  }
}

function onBlur(): void {
  // Let a click on an option run first.
  setTimeout(close, 150);
}

defineExpose({ focus: () => input.value?.focus() });
</script>

<template>
  <div class="relative">
    <input
      :id="inputId"
      ref="input"
      v-model="term"
      type="text"
      class="input input-bordered w-full pr-9"
      :placeholder="placeholder"
      :required="required"
      role="combobox"
      :aria-expanded="open"
      aria-autocomplete="list"
      :aria-controls="listboxId"
      :aria-activedescendant="open && active >= 0 ? optionId(active) : undefined"
      autocomplete="off"
      @input="onInput"
      @keydown="onKeydown"
      @focus="show"
      @click="show"
      @blur="onBlur"
    />
    <i
      class="ph ph-caret-down absolute right-3 top-1/2 -translate-y-1/2 pointer-events-none text-base-content/70"
      aria-hidden="true"
    ></i>
    <div
      v-show="open"
      class="bg-base-100 rounded-box shadow-lg border border-base-300 absolute z-20 mt-1 w-full max-h-60 overflow-y-auto"
    >
      <ul :id="listboxId" role="listbox" class="menu menu-sm w-full flex-nowrap">
        <li
          v-for="(option, index) in matches"
          :id="optionId(index)"
          :key="option.value"
          role="option"
          :aria-selected="index === active"
        >
          <a
            :class="{ 'menu-active': index === active, 'font-semibold': option.value === model }"
            @mousedown.prevent="select(index)"
            >{{ option.label }}</a
          >
        </li>
      </ul>
      <p v-if="matches.length === 0" class="px-4 py-2 text-sm text-base-content/70">
        {{ noMatch ?? "Aucun résultat" }}
      </p>
    </div>
  </div>
</template>

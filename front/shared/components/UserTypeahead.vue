<script setup lang="ts">
/**
 * Find a member by name or Discord username (`GET /users/search/`), or accept
 * a raw Discord ID typed by hand. The Vue twin of `qm/static/js/user-typeahead.js`.
 *
 * WAI-ARIA combobox pattern: `aria-expanded`, `aria-controls`,
 * `aria-activedescendant`, ↑/↓/Enter/Escape, the input keeps focus.
 * The parent calls `resolve()` on submit to get the chosen id.
 */
import { onBeforeUnmount, ref } from "vue";

import { apiGet, type GetResponse } from "../api/client";
import UserAvatar from "@shared/components/UserAvatar.vue";

type Suggestion = GetResponse<"/users/search/">[number];

const props = defineProps<{
  /** The input's id (and the prefix of the listbox's ids). */
  inputId: string;
  label: string;
  placeholder?: string;
}>();

const DEBOUNCE_MS = 250;
const DISCORD_ID = /^\d{17,21}$/;
const listboxId = `${props.inputId}-list`;

const term = ref("");
const results = ref<Suggestion[]>([]);
const active = ref(-1);
const picked = ref<string | null>(null);
const error = ref("");
let timer: ReturnType<typeof setTimeout> | undefined;
let latest = 0;

const optionId = (index: number) => `${listboxId}-opt-${index}`;
const display = (user: Suggestion) => (user.username ? `${user.name} (${user.username})` : user.name);

function close(): void {
  results.value = [];
  active.value = -1;
}

async function search(value: string): Promise<void> {
  const call = ++latest;
  try {
    const users = await apiGet("/users/search/", {}, { q: value });
    if (call !== latest) return;
    results.value = users;
    active.value = -1;
  } catch {
    if (call === latest) close();
  }
}

function onInput(): void {
  // A new search invalidates the previous pick.
  picked.value = null;
  error.value = "";
  clearTimeout(timer);
  const value = term.value.trim();
  if (value.length < 2) {
    close();
    return;
  }
  timer = setTimeout(() => void search(value), DEBOUNCE_MS);
}

function select(index: number): void {
  const user = results.value[index];
  if (!user) return;
  picked.value = user.id;
  term.value = display(user);
  error.value = "";
  close();
}

function onKeydown(event: KeyboardEvent): void {
  const count = results.value.length;
  if (count === 0) {
    if (event.key === "ArrowDown" && term.value.trim().length >= 2) {
      event.preventDefault();
      void search(term.value.trim());
    }
    return;
  }
  if (event.key === "ArrowDown") {
    event.preventDefault();
    active.value = (active.value + 1) % count;
  } else if (event.key === "ArrowUp") {
    event.preventDefault();
    active.value = (active.value - 1 + count) % count;
  } else if (event.key === "Enter" && active.value >= 0) {
    event.preventDefault();
    select(active.value);
  } else if (event.key === "Escape") {
    event.stopPropagation(); // closes the suggestions, not what holds the field
    close();
  }
}

function onBlur(): void {
  // Let a click on an option run first.
  setTimeout(close, 150);
}

/**
 * The chosen member's id: a picked suggestion, else a raw Discord ID.
 *
 * @returns The id, or null (with an error shown) when nothing usable was entered.
 */
function resolve(): string | null {
  if (picked.value) return picked.value;
  const raw = term.value.trim().replace(/^@/, "");
  if (DISCORD_ID.test(raw)) return raw;
  error.value = "Choisissez une personne dans la liste ou saisissez un ID Discord.";
  return null;
}

/** Empty the field, for the next member. */
function clear(): void {
  latest += 1; // a search still running is dropped
  clearTimeout(timer);
  term.value = "";
  picked.value = null;
  error.value = "";
  close();
}

const input = ref<HTMLInputElement | null>(null);

onBeforeUnmount(() => clearTimeout(timer));
/** Whether nothing was typed nor picked (an optional field left empty). */
function isEmpty(): boolean {
  return !picked.value && !term.value.trim();
}

defineExpose({ resolve, clear, isEmpty, focus: () => input.value?.focus() });
</script>

<template>
  <div class="relative flex-1">
    <label :for="inputId" class="sr-only">{{ label }}</label>
    <input
      :id="inputId"
      ref="input"
      v-model="term"
      type="text"
      class="input input-bordered w-full"
      :placeholder="placeholder"
      role="combobox"
      :aria-expanded="results.length > 0"
      aria-autocomplete="list"
      :aria-controls="listboxId"
      :aria-activedescendant="active >= 0 ? optionId(active) : undefined"
      :aria-describedby="error ? `${inputId}-error` : undefined"
      autocomplete="off"
      @input="onInput"
      @keydown="onKeydown"
      @blur="onBlur"
    />
    <ul
      :id="listboxId"
      role="listbox"
      aria-label="Suggestions"
      class="menu menu-sm bg-base-100 rounded-box shadow-lg border border-base-300 absolute z-10 mt-1 w-full max-h-60 overflow-y-auto flex-nowrap"
      :class="{ hidden: results.length === 0 }"
    >
      <li
        v-for="(user, index) in results"
        :id="optionId(index)"
        :key="user.id"
        role="option"
        :aria-selected="index === active"
      >
        <a
          class="flex items-center gap-2"
          :class="{ 'menu-active': index === active }"
          @mousedown.prevent="select(index)"
        >
          <UserAvatar :user="user" size="sm" />
          <span class="truncate">{{ display(user) }}</span>
        </a>
      </li>
    </ul>
    <p v-if="error" :id="`${inputId}-error`" class="text-sm text-error-accent mt-1" role="alert">
      {{ error }}
    </p>
  </div>
</template>

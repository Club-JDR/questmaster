<script setup lang="ts">
/**
 * The header's quick search, its dialog (`PowerBar.vue` opens it, loading it
 * the first time): one types a game's name, a page, an admin section or the
 * game list's `clé:valeur` filters (`../powerbar.ts` says what it offers). A
 * word is looked up a moment after the typing stops (`GET /search/`).
 *
 * WAI-ARIA combobox in a modal dialog: the input keeps focus, ↑/↓ move in the
 * results, Enter opens one, Tab completes a filter, Escape closes.
 */
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { apiGet, type Schemas } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";
import { loginUrl, logout, useSession } from "@shared/composables/useSession";
import { frontConfig } from "@shared/config";
import { parseQuery } from "@shared/search/query";

import { closeDrafts } from "../gameDraft";
import { gameSearchSchema } from "../games";
import { paletteItems, type PaletteItem } from "../powerbar";
import { useSavedSearches } from "../savedSearches";
import { useSearchChoices } from "../searchChoices";
import { mayLeave } from "../unsaved";

const SEARCH_DELAY_MS = 200;
const LIST_ID = "powerbar-list";
const optionId = (index: number) => `${LIST_ID}-opt-${index}`;

const open = defineModel<boolean>("open", { required: true });

const route = useRoute();
const router = useRouter();
const { session } = useSession();
const config = frontConfig();
const saved = useSavedSearches();
// The list's choices (systems, events…): loaded when the search opens.
const choices = useSearchChoices(false);

const text = ref("");
const caret = ref(0);
const active = ref(0);
const input = ref<HTMLInputElement | null>(null);

const user = computed(() => session.user as Schemas["User"] | null);
const schema = computed(() => {
  const data = choices.data.value;
  return gameSearchSchema(
    { systems: data?.systems ?? [], vtts: data?.vtts ?? [], gms: data?.gms ?? [], events: data?.events ?? [] },
    {
      drafts: Boolean(user.value?.is_gm || user.value?.is_admin),
      member: user.value !== null,
      gm: Boolean(user.value?.is_gm),
    },
  );
});

// ── The word's hits, a moment after the typing stops (only the latest answer counts) ──
const hits = ref<Schemas["QuickSearch"] | null>(null);
const word = computed(() => {
  const parsed = parseQuery(text.value, schema.value);
  return parsed.clauses.length ? "" : parsed.text.trim();
});
let timer: ReturnType<typeof setTimeout> | undefined;
let asked = 0;
watch(word, (value) => {
  clearTimeout(timer);
  const call = ++asked;
  if (value.length < 2) {
    hits.value = null;
    return;
  }
  timer = setTimeout(async () => {
    try {
      const answer = await apiGet("/search/", {}, { q: value });
      if (call === asked) hits.value = answer;
    } catch {
      // The pages, filters and actions still show; only the names are missing.
      if (call === asked) hits.value = null;
    }
  }, SEARCH_DELAY_MS);
});
onBeforeUnmount(() => clearTimeout(timer));

const items = computed(() =>
  paletteItems(text.value, {
    user: user.value,
    schema: schema.value,
    events: choices.data.value?.events ?? [],
    saved: saved.items,
    hits: hits.value,
    caret: caret.value,
    siteUrl: config.siteUrl,
  }),
);
const groups = computed(() => {
  const result: { title: string; entries: { item: PaletteItem; index: number }[] }[] = [];
  items.value.forEach((item, index) => {
    const last = result.at(-1);
    if (last?.title === item.group) last.entries.push({ item, index });
    else result.push({ title: item.group, entries: [{ item, index }] });
  });
  return result;
});
watch(text, () => (active.value = 0));
watch(items, (list) => {
  if (active.value >= list.length) active.value = 0;
});

// Each opening starts afresh.
watch(
  open,
  (value) => {
    if (!value) return;
    text.value = "";
    caret.value = 0;
    active.value = 0;
    hits.value = null;
    if (choices.state.value !== "ready") void choices.load();
  },
  { immediate: true },
);

function syncCaret(): void {
  caret.value = input.value?.selectionStart ?? text.value.length;
}

async function choose(item: PaletteItem | undefined): Promise<void> {
  if (!item) return;
  const action = item.action;
  if (action.kind === "complete") {
    text.value = action.text;
    caret.value = action.caret;
    await nextTick();
    input.value?.focus();
    input.value?.setSelectionRange(action.caret, action.caret);
    return;
  }
  open.value = false;
  if (action.kind === "go") await router.push(action.to);
  else if (action.kind === "external") window.location.assign(action.href);
  else if (action.kind === "login") window.location.assign(loginUrl(route.fullPath));
  else if (await mayLeave()) {
    closeDrafts();
    await logout();
  }
}

function move(step: number): void {
  const count = items.value.length;
  if (!count) return;
  active.value = (active.value + step + count) % count;
  void nextTick(() => document.getElementById(optionId(active.value))?.scrollIntoView({ block: "nearest" }));
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    move(event.key === "ArrowDown" ? 1 : -1);
  } else if (event.key === "Enter") {
    event.preventDefault();
    void choose(items.value[active.value]);
  } else if (event.key === "Tab" && !event.shiftKey && items.value[active.value]?.action.kind === "complete") {
    event.preventDefault();
    void choose(items.value[active.value]);
  }
}
</script>

<template>
  <ModalDialog v-model:open="open" title="Rechercher" icon="ph-magnifying-glass" wide>
    <div class="mt-3">
      <input
        ref="input"
        v-model="text"
        type="text"
        role="combobox"
        class="input w-full"
        aria-label="Une annonce, une page, ou des filtres des annonces"
        placeholder="Une annonce, une page, ou un filtre : type:campagne…"
        autocomplete="off"
        spellcheck="false"
        aria-autocomplete="list"
        aria-expanded="true"
        :aria-controls="LIST_ID"
        :aria-activedescendant="items.length ? optionId(active) : undefined"
        @input="syncCaret"
        @click="syncCaret"
        @keyup="syncCaret"
        @keydown="onKeydown"
      />
      <ul :id="LIST_ID" role="listbox" aria-label="Résultats" class="mt-2 max-h-[60vh] overflow-y-auto">
        <li v-for="(group, groupIndex) in groups" :key="group.title" role="presentation">
          <div
            :id="`powerbar-group-${groupIndex}`"
            class="px-2 pt-3 pb-1 text-xs font-bold uppercase tracking-wide text-base-content/70"
          >
            {{ group.title }}
          </div>
          <ul role="group" :aria-labelledby="`powerbar-group-${groupIndex}`">
            <li
              v-for="{ item, index } in group.entries"
              :id="optionId(index)"
              :key="item.id"
              role="option"
              :aria-selected="index === active"
              class="grid grid-cols-[2rem_1fr_auto] items-center gap-3 px-2 py-1.5 rounded-box cursor-pointer"
              :class="index === active ? 'bg-base-200 shadow-[inset_3px_0_0_var(--color-primary)]' : ''"
              @mousedown.prevent
              @mousemove="active = index"
              @click="choose(item)"
            >
              <span
                class="w-8 h-8 rounded-field grid place-items-center text-lg bg-base-200"
                :style="item.colors"
                aria-hidden="true"
              >
                <template v-if="item.emoji">{{ item.emoji }}</template>
                <i v-else class="ph" :class="item.icon"></i>
              </span>
              <span class="min-w-0">
                <span class="block font-bold truncate">{{ item.label }}</span>
                <span v-if="item.sub" class="block text-xs text-base-content/70 truncate">{{ item.sub }}</span>
              </span>
              <span v-if="item.hint" class="text-xs text-base-content/70 max-sm:hidden">{{ item.hint }}</span>
            </li>
          </ul>
        </li>
      </ul>
      <p v-if="!items.length" class="p-4 text-center text-base-content/70">Rien trouvé.</p>
      <p role="status" class="sr-only">{{ items.length }} résultat{{ items.length > 1 ? "s" : "" }}</p>
      <p class="text-xs text-base-content/70 mt-2 pt-2 border-t border-base-300 max-sm:hidden" aria-hidden="true">
        ↑ ↓ choisir · Entrée ouvrir · Tab compléter un filtre · Échap fermer
      </p>
    </div>
  </ModalDialog>
</template>

<script setup lang="ts">
/**
 * "Mes recherches", under the game list's search (members): each saved search
 * is a link to the list with its filters (marked when it is the one shown),
 * deletable; the current search can be saved under a name, its query offered.
 * A search opened from one's profile to change its filters gets an
 * « Mettre à jour » with the list's current filters.
 */
import { computed, nextTick, ref } from "vue";
import { RouterLink } from "vue-router";

import { ApiError } from "@shared/api/client";
import { useAction } from "@shared/composables/useAction";

import { sameQueryString } from "../../games";
import {
  deleteSearch,
  editSearch,
  saveSearch,
  searchHref,
  updateSearch,
  useSavedSearches,
} from "../../savedSearches";

const NAME_MAX = 60;

const props = defineProps<{
  /** The list's URL query string now (what saving stores). */
  query: string;
  /** The search as typed: the name offered. */
  search: string;
}>();

const saved = useSavedSearches();
const action = useAction();
const naming = ref(false);
const name = ref("");
const error = ref("");
const nameInput = ref<HTMLInputElement | null>(null);
const saveButton = ref<HTMLButtonElement | null>(null);

const current = computed(() => saved.items.find((item) => sameQueryString(item.query, props.query)));
const editing = computed(() => saved.items.find((item) => item.id === saved.editing) ?? null);
const done = ref("");

async function updateEditing(): Promise<void> {
  const item = editing.value;
  if (!item) return;
  const ok = await action.run(
    () => updateSearch(item.id, { query: props.query }),
    () => {
      error.value = `« ${item.name} » n'a pas pu être mise à jour. Réessayez dans un instant.`;
    },
  );
  if (ok) {
    editSearch(null);
    done.value = `« ${item.name} » est mise à jour.`;
  }
}

async function startSaving(): Promise<void> {
  name.value = (props.search || "Toutes les annonces").slice(0, NAME_MAX);
  error.value = "";
  naming.value = true;
  await nextTick();
  nameInput.value?.select();
}

async function stopSaving(): Promise<void> {
  naming.value = false;
  await nextTick();
  saveButton.value?.focus();
}

function wording(failure: unknown): string {
  if (failure instanceof ApiError && failure.code === "SAVED_SEARCHES_FULL") {
    return "Vous avez déjà 20 recherches enregistrées : supprimez-en une d'abord.";
  }
  if (failure instanceof ApiError && failure.details.field === "name") {
    return `Donnez-lui un nom de ${NAME_MAX} caractères au plus.`;
  }
  return "La recherche n'a pas pu être enregistrée. Réessayez dans un instant.";
}

async function confirm(): Promise<void> {
  const ok = await action.run(
    () => saveSearch(name.value.trim(), props.query),
    (failure) => {
      error.value = wording(failure);
    },
  );
  if (ok) naming.value = false;
}

async function remove(id: string, label: string): Promise<void> {
  await action.run(
    () => deleteSearch(id),
    () => {
      error.value = `« ${label} » n'a pas pu être supprimée. Réessayez dans un instant.`;
    },
  );
}
</script>

<template>
  <div
    v-if="editing"
    class="alert alert-info alert-soft text-sm py-2 flex flex-wrap gap-2"
    role="region"
    aria-label="Modification d'une recherche enregistrée"
  >
    <i class="ph ph-pencil-simple" aria-hidden="true"></i>
    <span>Ajustez les filtres de « {{ editing.name }} », puis mettez-la à jour.</span>
    <button
      type="button"
      class="btn btn-xs btn-primary"
      :disabled="action.busy.value || sameQueryString(editing.query, query)"
      @click="updateEditing"
    >
      Mettre à jour « {{ editing.name }} »
    </button>
    <button type="button" class="btn btn-xs btn-ghost" @click="editSearch(null)">Annuler</button>
  </div>
  <p role="status" class="text-sm text-success-accent empty:hidden">{{ done }}</p>
  <div data-tour="search-saved" class="flex flex-wrap items-center gap-1.5" role="group" aria-label="Mes recherches enregistrées">
    <span class="text-xs font-bold text-base-content/70">Mes recherches</span>
    <!-- Apart, not a `join`: joined, the two would overlap (WCAG 2.5.8, 24 px targets). -->
    <span v-for="item in saved.items" :key="item.id" class="inline-flex items-center gap-0.5">
      <RouterLink
        :to="searchHref(item.query)"
        class="btn btn-xs btn-soft btn-secondary"
        :class="{ 'btn-active': current?.id === item.id }"
        :aria-current="current?.id === item.id ? 'true' : undefined"
      >
        <i class="ph-fill ph-bookmark-simple" aria-hidden="true"></i>{{ item.name }}
      </RouterLink>
      <button
        type="button"
        class="btn btn-xs btn-square btn-ghost"
        :disabled="action.busy.value"
        :aria-label="`Supprimer la recherche ${item.name}`"
        @click="remove(item.id, item.name)"
      >
        <i class="ph ph-x" aria-hidden="true"></i>
      </button>
    </span>
    <span v-if="!saved.items.length && !naming" class="text-xs text-base-content/70">Aucune pour l'instant.</span>
    <button
      v-if="!current && !naming"
      ref="saveButton"
      type="button"
      class="btn btn-xs btn-ghost"
      @click="startSaving"
    >
      <i class="ph ph-bookmark-simple" aria-hidden="true"></i> Enregistrer cette recherche
    </button>
    <span v-if="naming" class="flex flex-wrap items-center gap-1.5">
      <label for="saved-search-name" class="sr-only">Nom de la recherche</label>
      <input
        id="saved-search-name"
        ref="nameInput"
        v-model="name"
        class="input input-xs w-60"
        :maxlength="NAME_MAX"
        @keydown.enter.prevent="confirm"
        @keydown.esc.prevent="stopSaving"
      />
      <button
        type="button"
        class="btn btn-xs btn-primary"
        :disabled="action.busy.value || !name.trim()"
        @click="confirm"
      >
        Enregistrer
      </button>
      <button type="button" class="btn btn-xs btn-ghost" @click="stopSaving">Annuler</button>
    </span>
    <span v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</span>
  </div>
</template>

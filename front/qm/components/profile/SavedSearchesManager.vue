<script setup lang="ts">
/**
 * « Mes recherches » on one's own profile: every saved search of the game list,
 * its filters spelt out as in the search field. Open it, rename it, move it,
 * delete it, or change its filters: that opens the list, whose bar then offers
 * to update it.
 */
import { computed, nextTick, ref } from "vue";
import { RouterLink, useRouter } from "vue-router";

import { ApiError } from "@shared/api/client";
import { useAction } from "@shared/composables/useAction";
import { useSession } from "@shared/composables/useSession";

import { filtersToSearch, gameSearchSchema, parseFilters } from "../../games";
import {
  deleteSearch,
  editSearch,
  moveSearch,
  searchHref,
  updateSearch,
  useSavedSearches,
  type SavedSearch,
} from "../../savedSearches";
import { useSearchChoices } from "../../searchChoices";

const NAME_MAX = 60;

const router = useRouter();
const { session } = useSession();
const saved = useSavedSearches();
const choices = useSearchChoices();
const action = useAction();
const error = ref("");
const done = ref("");

const schema = computed(() => {
  const data = choices.data.value;
  return gameSearchSchema(
    { systems: data?.systems ?? [], vtts: data?.vtts ?? [], gms: [], events: data?.events ?? [] },
    {
      drafts: Boolean(session.user?.is_gm || session.user?.is_admin),
      member: true,
      gm: Boolean(session.user?.is_gm),
    },
  );
});

/** A search's filters as the search field writes them. */
function spelt(item: SavedSearch): string {
  const query = Object.fromEntries(new URLSearchParams(item.query));
  return filtersToSearch(parseFilters(query), schema.value) || "Toutes les annonces";
}

// ── Renaming, in place ──
const renaming = ref<string | null>(null);
const newName = ref("");
const nameInput = ref<HTMLInputElement[]>([]);

async function startRenaming(item: SavedSearch): Promise<void> {
  renaming.value = item.id;
  newName.value = item.name;
  error.value = "";
  await nextTick();
  nameInput.value[0]?.select();
}

async function rename(item: SavedSearch): Promise<void> {
  const name = newName.value.trim();
  const ok = await action.run(
    () => updateSearch(item.id, { name }),
    (failure) => {
      error.value =
        failure instanceof ApiError && failure.details.field === "name"
          ? `Donnez-lui un nom de ${NAME_MAX} caractères au plus.`
          : `« ${item.name} » n'a pas pu être renommée. Réessayez dans un instant.`;
    },
  );
  if (ok) {
    renaming.value = null;
    done.value = `Recherche renommée en « ${name} ».`;
  }
}

async function move(item: SavedSearch, step: -1 | 1): Promise<void> {
  await action.run(
    () => moveSearch(item.id, step),
    () => {
      error.value = "L'ordre n'a pas pu être changé. Réessayez dans un instant.";
    },
  );
}

async function remove(item: SavedSearch): Promise<void> {
  const ok = await action.run(
    () => deleteSearch(item.id),
    () => {
      error.value = `« ${item.name} » n'a pas pu être supprimée. Réessayez dans un instant.`;
    },
  );
  if (ok) done.value = `« ${item.name} » est supprimée.`;
}

function changeFilters(item: SavedSearch): void {
  editSearch(item.id);
  void router.push(searchHref(item.query));
}
</script>

<template>
  <section class="card bg-base-100" aria-labelledby="saved-searches-title">
    <div class="card-body p-4 space-y-3">
      <div>
        <h2 id="saved-searches-title" class="card-title text-xl font-black">
          <i class="ph ph-bookmark-simple" aria-hidden="true"></i> Mes recherches
        </h2>
        <p class="text-sm text-base-content/70">
          Vos recherches enregistrées de la liste des annonces, dans l'ordre où la liste et la recherche rapide
          les proposent. Pour en ajouter une, filtrez la liste puis « Enregistrer cette recherche ».
        </p>
      </div>

      <ul v-if="!saved.loaded" class="space-y-3" aria-hidden="true">
        <li v-for="index in 3" :key="index" class="space-y-2">
          <div class="skeleton h-5 w-48"></div>
          <div class="skeleton h-4 w-full"></div>
        </li>
      </ul>
      <p v-else-if="!saved.items.length" class="text-sm text-base-content/70">
        Aucune recherche enregistrée.
        <RouterLink to="/annonces/" class="link">Aller à la liste des annonces</RouterLink>
      </p>
      <ol v-else class="divide-y divide-base-300">
        <li
          v-for="(item, index) in saved.items"
          :key="item.id"
          class="py-2 flex flex-wrap items-center gap-x-3 gap-y-1"
        >
          <div class="flex-1 min-w-48">
            <form v-if="renaming === item.id" class="flex flex-wrap items-center gap-1.5" @submit.prevent="rename(item)">
              <label :for="`rename-${item.id}`" class="sr-only">Nouveau nom de « {{ item.name }} »</label>
              <input
                :id="`rename-${item.id}`"
                ref="nameInput"
                v-model="newName"
                class="input input-sm w-60"
                :maxlength="NAME_MAX"
                @keydown.esc.prevent="renaming = null"
              />
              <button type="submit" class="btn btn-sm btn-primary" :disabled="action.busy.value || !newName.trim()">
                Renommer
              </button>
              <button type="button" class="btn btn-sm btn-ghost" @click="renaming = null">Annuler</button>
            </form>
            <RouterLink v-else :to="searchHref(item.query)" class="link link-hover font-semibold">
              {{ item.name }}
            </RouterLink>
            <p class="text-xs text-base-content/70 font-mono break-words">{{ spelt(item) }}</p>
          </div>
          <div v-if="renaming !== item.id" class="flex flex-wrap items-center gap-1">
            <button
              type="button"
              class="btn btn-sm btn-ghost btn-square"
              :disabled="action.busy.value || index === 0"
              :aria-label="`Monter ${item.name}`"
              title="Monter"
              @click="move(item, -1)"
            >
              <i class="ph ph-arrow-up" aria-hidden="true"></i>
            </button>
            <button
              type="button"
              class="btn btn-sm btn-ghost btn-square"
              :disabled="action.busy.value || index === saved.items.length - 1"
              :aria-label="`Descendre ${item.name}`"
              title="Descendre"
              @click="move(item, 1)"
            >
              <i class="ph ph-arrow-down" aria-hidden="true"></i>
            </button>
            <button
              type="button"
              class="btn btn-sm btn-ghost"
              :aria-label="`Renommer ${item.name}`"
              @click="startRenaming(item)"
            >
              <i class="ph ph-pencil-simple" aria-hidden="true"></i> Renommer
            </button>
            <button
              type="button"
              class="btn btn-sm btn-ghost"
              :aria-label="`Modifier les filtres de ${item.name}`"
              @click="changeFilters(item)"
            >
              <i class="ph ph-funnel" aria-hidden="true"></i> Filtres
            </button>
            <button
              type="button"
              class="btn btn-sm btn-ghost btn-square"
              :disabled="action.busy.value"
              :aria-label="`Supprimer ${item.name}`"
              title="Supprimer"
              @click="remove(item)"
            >
              <i class="ph ph-trash" aria-hidden="true"></i>
            </button>
          </div>
        </li>
      </ol>

      <p role="status" class="text-sm text-success-accent empty:hidden">{{ done }}</p>
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
    </div>
  </section>
</template>

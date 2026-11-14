<script setup lang="ts">
/**
 * The game lists' advanced search (`searchbar.j2`): name, system, VTT, then
 * type / status / public toggles. Submitting emits the filters; the page puts
 * them in the URL, which drives the list.
 */
import { reactive, watch } from "vue";

import type { Schemas } from "@shared/api/client";

import {
  isFiltered,
  type GameFilters,
  type GameListKind,
  type GameType,
  type Restriction,
  type Status,
} from "../../games";

const props = defineProps<{
  kind: GameListKind;
  filters: GameFilters;
  systems: Schemas["System"][];
  vtts: Schemas["Vtt"][];
  /** GMs and admins may list drafts. */
  showDrafts: boolean;
}>();
const emit = defineEmits<{ search: [filters: GameFilters] }>();

function copy(filters: GameFilters): GameFilters {
  return {
    ...filters,
    status: [...filters.status],
    type: [...filters.type],
    restriction: [...filters.restriction],
  };
}

const form = reactive<GameFilters>(copy(props.filters));
watch(
  () => props.filters,
  (filters) => Object.assign(form, copy(filters)),
);

interface Toggle<T> {
  value: T;
  label: string;
  checked: string;
}

const types: Toggle<GameType>[] = [
  { value: "oneshot", label: "One-shots", checked: "has-[:checked]:color-oneshot" },
  { value: "campaign", label: "Campagnes", checked: "has-[:checked]:color-campaign" },
];
const statuses: Toggle<Status>[] = [
  { value: "open", label: "Ouvertes", checked: "has-[:checked]:btn-primary" },
  { value: "closed", label: "Complètes", checked: "has-[:checked]:btn-primary" },
  { value: "archived", label: "Archivées", checked: "has-[:checked]:btn-primary" },
  { value: "draft", label: "Brouillons", checked: "has-[:checked]:btn-primary" },
];
const restrictions: Toggle<Restriction>[] = [
  { value: "all", label: "Tout public", checked: "has-[:checked]:color-oneshot" },
  { value: "16+", label: "16+", checked: "has-[:checked]:color-16plus" },
  { value: "18+", label: "18+", checked: "has-[:checked]:color-18plus" },
];

// The checkbox is visually hidden: its label shows the keyboard focus.
const TOGGLE =
  "join-item btn btn-sm has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-primary";

function submit(): void {
  emit("search", { ...form, name: form.name.trim(), page: 1 });
}
</script>

<template>
  <details class="bg-base-100 rounded-box my-3 shadow-sm" :open="isFiltered(filters, kind)">
    <summary class="btn btn-sm btn-outline m-2 cursor-pointer">
      <i class="ph ph-funnel" aria-hidden="true"></i> Recherche avancée
      <span v-if="isFiltered(filters, kind)" class="badge badge-primary badge-sm">actif</span>
    </summary>
    <div class="p-4 pt-2">
      <form role="search" aria-label="Rechercher des annonces" @submit.prevent="submit">
        <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-3">
          <label class="input input-bordered flex items-center gap-2">
            <i class="ph ph-magnifying-glass text-base-content/70" aria-hidden="true"></i>
            <input
              v-model="form.name"
              type="text"
              class="grow"
              placeholder="Nom de l'annonce"
              aria-label="Nom de l'annonce"
              name="name"
            />
          </label>
          <select v-model="form.system" class="select select-bordered" aria-label="Système">
            <option :value="null">Système</option>
            <option v-for="system in systems" :key="system.id" :value="system.id">
              {{ system.name }}
            </option>
          </select>
          <select v-model="form.vtt" class="select select-bordered" aria-label="VTT">
            <option :value="null">VTT</option>
            <option v-for="vtt in vtts" :key="vtt.id" :value="vtt.id">{{ vtt.name }}</option>
          </select>
        </div>

        <div class="flex flex-wrap gap-3 items-center">
          <div class="join" role="group" aria-label="Type">
            <label v-for="toggle in types" :key="toggle.value" :class="[TOGGLE, toggle.checked]">
              <input v-model="form.type" type="checkbox" :value="toggle.value" class="sr-only" />
              {{ toggle.label }}
            </label>
          </div>
          <div class="join" role="group" aria-label="Statut">
            <template v-for="toggle in statuses" :key="toggle.value">
              <label
                v-if="toggle.value !== 'draft' || showDrafts"
                :class="[TOGGLE, toggle.checked]"
              >
                <input
                  v-model="form.status"
                  type="checkbox"
                  :value="toggle.value"
                  class="sr-only"
                />
                {{ toggle.label }}
              </label>
            </template>
          </div>
          <div class="join" role="group" aria-label="Public">
            <label
              v-for="toggle in restrictions"
              :key="toggle.value"
              :class="[TOGGLE, toggle.checked]"
            >
              <input
                v-model="form.restriction"
                type="checkbox"
                :value="toggle.value"
                class="sr-only"
              />
              {{ toggle.label }}
            </label>
          </div>
          <button class="btn btn-sm btn-primary" type="submit">
            <i class="ph ph-magnifying-glass" aria-hidden="true"></i> Rechercher
          </button>
        </div>
      </form>
    </div>
  </details>
</template>

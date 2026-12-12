<script setup lang="ts">
/**
 * What a member likes to play: systems, ambiences, VTTs and availability. The
 * game list's « Mes envies » (systems, ambiences, VTTs) and « Dans mes dispos »
 * read them; the systems are also the member's player interests on the system
 * pages.
 */
import { computed, ref, watch } from "vue";

import { apiSend, type Schemas } from "@shared/api/client";
import SearchableSelect from "@shared/components/SearchableSelect.vue";
import { useAction } from "@shared/composables/useAction";

import { actionError } from "../../gameDetails";
import {
  invalidDays,
  overlappingDays,
  toBody,
  toValues,
  type PlayerPreferenceValues,
  type PlayerPreferences,
} from "../../playerPreferences";
import { useUnsavedGuard } from "../../unsaved";
import AmbienceToggles from "../forms/AmbienceToggles.vue";
import AvailabilityWindows from "./AvailabilityWindows.vue";

const props = defineProps<{
  saved: PlayerPreferences;
  systems: Schemas["System"][];
  vtts: Schemas["Vtt"][];
}>();

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const SAVED = "Envies de jeu mises à jour.";
const SAVE_FAILED = "Une erreur est survenue pendant l'enregistrement de vos envies de jeu.";

const values = ref<PlayerPreferenceValues>(toValues(props.saved));
const { saved: markSaved } = useUnsavedGuard(() => values.value);
watch(
  () => props.saved,
  (saved) => {
    values.value = toValues(saved);
    markSaved();
  },
  { immediate: true },
);

const systemName = computed(() => new Map(props.systems.map((system) => [system.id, system.name])));
const chosenSystems = computed(() =>
  values.value.systemIds
    .map((id) => ({ id, name: systemName.value.get(id) ?? `#${id}` }))
    .sort((a, b) => a.name.localeCompare(b.name, "fr")),
);
const otherSystems = computed(() =>
  props.systems
    .filter((system) => !values.value.systemIds.includes(system.id))
    .map((system) => ({ value: String(system.id), label: system.name })),
);
const systemToAdd = ref("");

// Picked (or its exact name typed): added, and the field empties for the next one.
watch(systemToAdd, (picked) => {
  const id = Number(picked);
  if (!id) return;
  if (!values.value.systemIds.includes(id)) values.value.systemIds.push(id);
  systemToAdd.value = "";
});

function removeSystem(id: number): void {
  values.value.systemIds = values.value.systemIds.filter((other) => other !== id);
}

const { busy, run } = useAction();
const status = ref<{ ok: boolean; message: string } | null>(null);

async function save(): Promise<void> {
  const invalid = invalidDays(values.value);
  if (invalid.length) {
    status.value = {
      ok: false,
      message: `Créneau à corriger (${invalid.join(", ")}) : donnez-lui un début et une fin différents.`,
    };
    return;
  }
  const overlaps = overlappingDays(values.value);
  if (overlaps.length) {
    status.value = {
      ok: false,
      message: `Des créneaux se chevauchent (${overlaps.join(", ")}) : décalez-les ou fusionnez-les.`,
    };
    return;
  }
  await run(
    async () => {
      status.value = null;
      const saved = await apiSend("put", "/users/me/player-preferences/", {}, toBody(values.value));
      values.value = toValues(saved);
      markSaved();
      status.value = { ok: true, message: SAVED };
    },
    (failure) => {
      status.value = { ok: false, message: actionError(failure, SAVE_FAILED) };
    },
  );
}
</script>

<template>
  <form class="space-y-4" aria-labelledby="player-prefs-title" @submit.prevent="save">
    <div class="card bg-base-100">
      <div class="card-body p-4 space-y-4">
        <div>
          <h2 id="player-prefs-title" class="sr-only">
            <i class="ph ph-heart" aria-hidden="true"></i> Mes envies de joueur·euse
          </h2>
          <p class="text-sm text-base-content/70">
            Sur la liste des annonces, « Mes envies » retient les parties de vos systèmes, ambiances et VTT,
            « Dans mes dispos » celles qui tombent sur vos disponibilités. Une rubrique laissée vide ne filtre
            rien.
          </p>
        </div>

        <fieldset class="space-y-2">
          <legend :class="LABEL">Systèmes</legend>
          <p class="text-xs text-base-content/70">
            Ils apparaissent aussi sur la page de chaque système, parmi les joueur·euses intéressé·es : de quoi
            donner des idées aux MJ.
          </p>
          <ul v-if="chosenSystems.length" class="flex flex-wrap gap-1.5" aria-label="Mes systèmes">
            <li v-for="system in chosenSystems" :key="system.id">
              <button
                type="button"
                class="badge badge-lg gap-1 bg-base-200 border-base-300 hover:bg-base-300"
                :aria-label="`Retirer ${system.name}`"
                @click="removeSystem(system.id)"
              >
                {{ system.name }} <i class="ph ph-x" aria-hidden="true"></i>
              </button>
            </li>
          </ul>
          <div class="flex flex-col gap-1 max-w-sm">
            <label for="player_pref_system" class="text-sm text-base-content/70">Ajouter un système</label>
            <SearchableSelect
              v-model="systemToAdd"
              input-id="player_pref_system"
              :options="otherSystems"
              placeholder="Rechercher un système…"
              no-match="Aucun système à ce nom"
              invalid-message="Choisissez un système dans la liste, ou videz le champ."
            />
          </div>
        </fieldset>

        <AmbienceToggles v-model="values.ambiences" inline />

        <fieldset v-if="vtts.length">
          <legend :class="LABEL">VTT</legend>
          <div class="flex flex-wrap gap-4">
            <label v-for="vtt in vtts" :key="vtt.id" class="flex items-center gap-2 cursor-pointer select-none">
              <input v-model="values.vttIds" type="checkbox" class="checkbox checkbox-primary checkbox-sm" :value="vtt.id" />
              <span class="text-sm">{{ vtt.name }}</span>
            </label>
          </div>
        </fieldset>

        <fieldset>
          <legend :class="LABEL">Disponibilités</legend>
          <p class="text-xs text-base-content/70 mb-1">
            Avec « Dans mes dispos », une annonce n'est retenue que si chacune de ses sessions à venir commence
            et finit dans un de vos créneaux, sans chevaucher vos autres parties. Une fin avant le début passe
            minuit (ex. de 21:00 à 01:00) ; par défaut, un créneau finit à minuit. Sans créneau, seul le
            chevauchement compte.
          </p>
          <AvailabilityWindows v-model="values.windows" />
        </fieldset>

        <div aria-live="polite">
          <div v-if="status" class="alert text-sm" :class="status.ok ? 'alert-success' : 'alert-error'">
            <i class="ph" :class="status.ok ? 'ph-check-circle' : 'ph-x-circle'" aria-hidden="true"></i>
            <span>{{ status.message }}</span>
          </div>
        </div>

        <button type="submit" class="btn btn-primary btn-block gap-2" :disabled="busy">
          <i class="ph ph-floppy-disk" aria-hidden="true"></i> Enregistrer mes envies de jeu
        </button>
      </div>
    </div>
  </form>
</template>

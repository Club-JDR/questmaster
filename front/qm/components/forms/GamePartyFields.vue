<script setup lang="ts">
/** Seats, selection, spectators, experience and characters. */
import { ref } from "vue";

import { CHARACTER_OPTIONS, XP_OPTIONS, type GameFormValues } from "../../gameForm";

const values = defineModel<GameFormValues>({ required: true });

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";

/** What a "-"/"+" click changed, for screen readers (the focus stays on the button). */
const announced = ref("");

function stepParty(delta: number): void {
  const seats = Math.min(99, Math.max(1, (values.value.partySize || 1) + delta));
  values.value.partySize = seats;
  announced.value = `${seats} joueur·euse${seats > 1 ? "s" : ""}`;
}

/** From no limit, "+" proposes five applicants per seat; "-" at the number of seats removes the limit. */
function nextLimit(delta: number): number | "" {
  const seats = values.value.partySize || 1;
  const limit = values.value.candidateLimit;
  if (limit === "") return delta > 0 ? Math.min(99, seats * 5) : "";
  const next = limit + delta;
  return delta < 0 && next < seats ? "" : Math.min(99, Math.max(seats, next));
}

function stepLimit(delta: number): void {
  const limit = nextLimit(delta);
  values.value.candidateLimit = limit;
  announced.value =
    limit === "" ? "Sans limite de candidatures" : `${limit} candidature${limit > 1 ? "s" : ""} maximum`;
}
</script>

<template>
  <div>
    <p class="sr-only" aria-live="polite">{{ announced }}</p>
    <div class="flex flex-col items-center gap-1">
      <div class="flex items-center gap-1">
        <button type="button" class="btn btn-circle btn-sm btn-ghost" aria-label="Retirer un joueur" @click="stepParty(-1)">
          <i class="ph ph-minus" aria-hidden="true"></i>
        </button>
        <label class="sr-only" for="party_size_input">Nombre de joueurs</label>
        <input
          id="party_size_input"
          v-model.number="values.partySize"
          type="number"
          step="1"
          min="1"
          max="99"
          name="party_size"
          class="w-14 text-center text-3xl font-black text-primary bg-transparent border-none [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
          required
        />
        <button type="button" class="btn btn-circle btn-sm btn-ghost" aria-label="Ajouter un joueur" @click="stepParty(1)">
          <i class="ph ph-plus" aria-hidden="true"></i>
        </button>
      </div>
      <div class="text-sm font-semibold text-base-content/70" aria-hidden="true">Joueur·euses</div>
    </div>

    <div class="flex flex-col items-center gap-2">
      <label class="flex items-center justify-center gap-2 cursor-pointer select-none">
        <input id="party_selection" v-model="values.partySelection" type="checkbox" name="party_selection" class="toggle toggle-primary toggle-sm" />
        <span class="text-sm text-base-content/70">Sur sélection</span>
      </label>
      <div v-if="values.partySelection" class="flex flex-col items-center gap-0.5 w-full rounded-box bg-error/10 px-2 py-1.5">
        <div class="flex items-center gap-1">
          <button type="button" class="btn btn-circle btn-sm btn-ghost" aria-label="Baisser le maximum de candidatures" @click="stepLimit(-1)">
            <i class="ph ph-minus" aria-hidden="true"></i>
          </button>
          <input
            id="candidate_limit"
            v-model.number="values.candidateLimit"
            type="number"
            step="1"
            :min="values.partySize || 1"
            max="99"
            name="candidate_limit"
            placeholder="∞"
            class="w-12 text-center text-xl font-black text-error-accent placeholder:text-error-accent placeholder:opacity-100 bg-transparent border-none [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
            aria-describedby="candidate_limit_hint"
          />
          <button type="button" class="btn btn-circle btn-sm btn-ghost" aria-label="Augmenter le maximum de candidatures" @click="stepLimit(1)">
            <i class="ph ph-plus" aria-hidden="true"></i>
          </button>
        </div>
        <label for="candidate_limit" class="text-sm font-semibold text-error-accent">Candidatures max. (facultatif)</label>
        <p id="candidate_limit_hint" class="text-xs text-base-content/70 text-center">
          Les inscriptions se ferment une fois ce nombre atteint.
        </p>
      </div>
      <label class="flex items-center justify-center gap-2 cursor-pointer select-none">
        <input id="open_to_viewers" v-model="values.openToViewers" type="checkbox" name="open_to_viewers" class="toggle toggle-primary toggle-sm" />
        <span class="text-sm text-base-content/70">Ouverte aux spectateur·ices</span>
      </label>
    </div>

    <div class="flex flex-col gap-1">
      <label for="game_xp" :class="LABEL">Expérience</label>
      <select id="game_xp" v-model="values.xp" name="xp" class="select select-bordered select-sm w-full">
        <option v-for="[value, label] in XP_OPTIONS" :key="value" :value="value">{{ label }}</option>
      </select>
    </div>

    <div class="flex flex-col gap-1">
      <label for="game_characters" :class="LABEL">Personnages</label>
      <select id="game_characters" v-model="values.characters" name="characters" class="select select-bordered select-sm w-full">
        <option v-for="[value, label] in CHARACTER_OPTIONS" :key="value" :value="value">{{ label }}</option>
      </select>
    </div>
  </div>
</template>

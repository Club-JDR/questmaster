<script setup lang="ts">
/** Seats, selection, spectators, experience and characters. */
import { CHARACTER_OPTIONS, XP_OPTIONS, type GameFormValues } from "../../gameForm";

const values = defineModel<GameFormValues>({ required: true });

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";

function stepParty(delta: number): void {
  values.value.partySize = Math.min(99, Math.max(1, (values.value.partySize || 1) + delta));
}
</script>

<template>
  <div>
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

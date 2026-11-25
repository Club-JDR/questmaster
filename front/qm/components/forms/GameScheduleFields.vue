<script setup lang="ts">
/** Date, number and length of the sessions, frequency. */
import { formatCardDate, fromParisInput } from "@shared/format";

import { FREQUENCY_OPTIONS, LENGTH_OPTIONS, type GameFormValues } from "../../gameForm";

const values = defineModel<GameFormValues>({ required: true });
/** Move the first session to the new date too. */
const moveSession = defineModel<boolean>("moveSession", { default: false });
defineProps<{
  /** The first session's start (Europe/Paris wall clock), when the new date may take it along. */
  movableSession?: string | null;
}>();

const readable = (local: string) => formatCardDate(fromParisInput(local) ?? local);

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
</script>

<template>
  <div>
    <div class="flex flex-col gap-1">
      <label for="game_date" :class="LABEL">Date</label>
      <input id="game_date" v-model="values.date" type="datetime-local" name="date" class="input input-bordered w-full" required />
      <div role="status">
        <label v-if="movableSession" class="flex items-start gap-2 mt-1 text-sm cursor-pointer">
          <input id="move_first_session" v-model="moveSession" type="checkbox" class="checkbox checkbox-primary checkbox-sm mt-0.5" />
          <span>Déplacer aussi la première session, prévue {{ readable(movableSession) }}. Le salon Discord sera prévenu.</span>
        </label>
      </div>
    </div>

    <fieldset class="flex flex-col gap-1">
      <legend :class="LABEL">Durée</legend>
      <div class="space-y-1">
        <label class="sr-only" for="game_length">Nombre de sessions</label>
        <select id="game_length" v-model="values.length" name="length" class="select select-bordered select-sm w-full" required>
          <option v-for="[value, label] in LENGTH_OPTIONS" :key="value" :value="value">{{ label }}</option>
        </select>
        <div class="flex gap-2 items-center">
          <span class="text-sm text-base-content/70" aria-hidden="true">session(s) de</span>
          <label class="sr-only" for="session_length_input">Durée par session en heures</label>
          <input
            id="session_length_input"
            v-model.number="values.sessionLength"
            type="number"
            step="0.5"
            min="0.5"
            max="24"
            name="session_length"
            class="input input-bordered input-sm w-20"
            required
          />
          <span class="text-sm text-base-content/70" aria-hidden="true">h</span>
        </div>
      </div>
    </fieldset>

    <div class="flex flex-col gap-1">
      <label for="game_frequency" :class="LABEL">
        Fréquence <span class="font-normal text-xs text-base-content/70">(optionnel)</span>
      </label>
      <select id="game_frequency" v-model="values.frequency" name="frequency" class="select select-bordered w-full">
        <option value=""></option>
        <option v-for="[value, label] in FREQUENCY_OPTIONS" :key="value" :value="value">{{ label }}</option>
      </select>
    </div>

    <div class="hidden lg:block"></div>
  </div>
</template>

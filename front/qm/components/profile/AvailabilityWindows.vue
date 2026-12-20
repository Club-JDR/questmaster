<script setup lang="ts">
/**
 * The member's availability: for each weekday, up to two windows « de … à … »
 * (Paris time). An end before the start runs past midnight (« lendemain »); the
 * end defaults to midnight, and an emptied one goes back to it. Two windows of
 * a day that overlap are flagged (the form refuses to save them).
 */
import { nextTick } from "vue";

import {
  MIDNIGHT,
  WEEKDAYS,
  WINDOWS_PER_DAY,
  newWindow,
  overlapping,
  pastMidnight,
  type Window,
} from "../../playerPreferences";

const model = defineModel<Record<number, Window[]>>({ required: true });

function inputId(day: number, index: number, edge: "start" | "end"): string {
  return `avail-${day}-${index}-${edge}`;
}

async function add(day: number): Promise<void> {
  const windows = model.value[day] ?? [];
  if (windows.length >= WINDOWS_PER_DAY) return;
  model.value[day] = [...windows, newWindow(windows)];
  await nextTick();
  document.getElementById(inputId(day, windows.length, "start"))?.focus();
}

async function remove(day: number, index: number): Promise<void> {
  model.value[day] = (model.value[day] ?? []).filter((_window, other) => other !== index);
  await nextTick();
  document.getElementById(`avail-${day}-add`)?.focus();
}
</script>

<template>
  <ul class="divide-y divide-base-300">
    <!-- The group is inside the item: a role on the li would take its listitem role away. -->
    <li v-for="[day, label] in WEEKDAYS" :key="day" class="py-2">
      <div class="flex flex-wrap items-center gap-x-4 gap-y-2" role="group" :aria-label="label">
        <span class="w-20 font-semibold text-sm">{{ label }}</span>
        <span v-if="!(model[day] ?? []).length" class="text-sm text-base-content/70">Pas disponible</span>
        <div
          v-for="(window, index) in model[day] ?? []"
          :key="index"
          class="flex flex-wrap items-center gap-1.5 text-sm"
        >
          <label :for="inputId(day, index, 'start')">de</label>
          <input
            :id="inputId(day, index, 'start')"
            v-model="window.start"
            :aria-invalid="overlapping(model[day] ?? []) || undefined"
            :aria-describedby="overlapping(model[day] ?? []) ? `avail-${day}-overlap` : undefined"
            type="time"
            step="900"
            required
            class="input input-sm w-28"
            :aria-label="`${label}, créneau ${index + 1} : à partir de`"
          />
          <label :for="inputId(day, index, 'end')">à</label>
          <input
            :id="inputId(day, index, 'end')"
            v-model="window.end"
            :aria-invalid="overlapping(model[day] ?? []) || undefined"
            :aria-describedby="overlapping(model[day] ?? []) ? `avail-${day}-overlap` : undefined"
            type="time"
            step="900"
            required
            class="input input-sm w-28"
            :aria-label="`${label}, créneau ${index + 1} : jusqu'à`"
            @blur="window.end ||= MIDNIGHT"
          />
          <span v-if="pastMidnight(window)" class="badge badge-sm bg-base-200 border-base-300">lendemain</span>
          <button
            type="button"
            class="btn btn-sm btn-ghost btn-square"
            :aria-label="`Retirer le créneau ${index + 1} du ${label.toLowerCase()}`"
            title="Retirer ce créneau"
            @click="remove(day, index)"
          >
            <i class="ph ph-x" aria-hidden="true"></i>
          </button>
        </div>
        <button
          v-if="(model[day] ?? []).length < WINDOWS_PER_DAY"
          :id="`avail-${day}-add`"
          type="button"
          class="btn btn-sm btn-ghost gap-1"
          :aria-label="`Ajouter un créneau le ${label.toLowerCase()}`"
          @click="add(day)"
        >
          <i class="ph ph-plus" aria-hidden="true"></i> Créneau
        </button>
        <p
          v-if="overlapping(model[day] ?? [])"
          :id="`avail-${day}-overlap`"
          class="basis-full text-sm text-error-accent flex items-center gap-1"
        >
          <i class="ph ph-warning" aria-hidden="true"></i> Ces deux créneaux se chevauchent.
        </p>
      </div>
    </li>
  </ul>
</template>

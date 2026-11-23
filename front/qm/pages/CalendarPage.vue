<script setup lang="ts">
/**
 * The club calendar (`/calendrier/`, public): every session, a month grid on
 * wide screens and a list on narrow ones. Each session links to its game.
 */
import { onBeforeUnmount, onMounted, ref } from "vue";

import { fetchEntries, type CalendarRange } from "../calendar";
import { createCalendar } from "../calendarView";

const element = ref<HTMLElement | null>(null);
const failed = ref(false);
let remove: (() => void) | null = null;

async function load(range: CalendarRange) {
  try {
    const entries = await fetchEntries(range);
    failed.value = false;
    return entries;
  } catch (error) {
    failed.value = true;
    throw error;
  }
}

onMounted(() => {
  if (element.value) remove = createCalendar(element.value, load);
});
onBeforeUnmount(() => remove?.());
</script>

<template>
  <h1 class="text-center font-black text-2xl my-4">
    <i class="ph ph-calendar" aria-hidden="true"></i> Le Calendrier du Club
  </h1>
  <div v-if="failed" role="alert" class="alert alert-error mb-4">
    <i class="ph ph-x-circle text-lg" aria-hidden="true"></i>
    <span>Impossible de charger les sessions. Réessayez dans un instant.</span>
  </div>
  <div class="p-4">
    <div ref="element" class="w-full"></div>
  </div>
</template>

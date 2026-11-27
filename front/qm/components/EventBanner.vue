<script setup lang="ts">
/**
 * The running special events, one band each under the header, in the event's
 * colour, linking to its games. A band closed stays closed in this browser.
 */
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";

import { eventColors } from "../eventColors";
import { useSpecialEvents } from "../searchChoices";

const STORAGE_KEY = "qm_event_banners_closed";

function readClosed(): number[] {
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "[]");
    return Array.isArray(stored) ? stored.filter((id): id is number => typeof id === "number") : [];
  } catch {
    return [];
  }
}

const closed = ref(readClosed());
const { active } = useSpecialEvents();
const shown = computed(() => active.value.filter((event) => !closed.value.includes(event.id)));

function close(id: number): void {
  closed.value = [...closed.value, id];
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(closed.value));
  } catch {
    // Storage blocked: closed for this page load only.
  }
}
</script>

<template>
  <section
    v-for="event in shown"
    :key="event.id"
    :aria-label="`Événement en cours : ${event.name}`"
    class="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 px-4 py-1.5 text-sm"
    :style="eventColors(event.color)"
  >
    <span>
      <span v-if="event.emoji" aria-hidden="true">{{ event.emoji }} </span>
      <strong>{{ event.name }}</strong> : l'événement est en cours.
    </span>
    <RouterLink
      :to="`/annonces/?event=${event.id}`"
      class="font-bold text-inherit underline underline-offset-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-current"
      >Voir ses annonces</RouterLink
    >
    <button
      type="button"
      class="btn btn-ghost btn-xs btn-circle text-inherit focus-visible:outline-current"
      :aria-label="`Masquer le bandeau ${event.name}`"
      @click="close(event.id)"
    >
      <i class="ph ph-x" aria-hidden="true"></i>
    </button>
  </section>
</template>

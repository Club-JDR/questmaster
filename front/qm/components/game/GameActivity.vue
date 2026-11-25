<script setup lang="ts">
/** The game's activity log, newest first (its GM and the admins only). */
import type { GetResponse } from "@shared/api/client";
import LoadStatus from "@shared/components/LoadStatus.vue";
import type { LoadState } from "@shared/composables/useResource";
import { formatShortDateTime } from "@shared/format";

import { EVENT_ACTIONS } from "../../gameDetails";

type GameEvent = GetResponse<"/games/{slug}/events/">[number];

defineProps<{ events: GameEvent[] | null; state: LoadState }>();

const OTHER = { icon: "ph-dot-outline", classes: "text-base-content/70" };

function action(event: GameEvent) {
  return EVENT_ACTIONS[event.action] ?? { label: event.action, ...OTHER };
}
</script>

<template>
  <section id="event-list" class="card bg-base-100 shadow-md" aria-labelledby="activity-heading">
    <div class="card-body p-4">
      <h2
        id="activity-heading"
        class="card-title text-sm font-bold uppercase tracking-wider text-base-content/70"
      >
        <i class="ph ph-notebook" aria-hidden="true"></i> Activité
      </h2>
      <LoadStatus
        v-if="state === 'loading'"
        state="loading"
        loading="Chargement de l'activité…"
        skeleton="lines"
      />
      <p v-else-if="state !== 'ready'" role="alert" class="text-sm text-error-accent">
        Impossible de charger l'activité.
      </p>
      <!-- Focusable: a keyboard user can scroll it (WCAG 2.1.1). -->
      <div
        v-else-if="events?.length"
        class="max-h-[20rem] overflow-y-auto"
        tabindex="0"
        role="region"
        aria-labelledby="activity-heading"
      >
        <ul class="timeline timeline-vertical timeline-compact">
          <li v-for="(event, index) in events" :key="event.id">
            <hr v-if="index > 0" />
            <div class="timeline-start text-xs text-base-content/70 whitespace-nowrap">
              {{ formatShortDateTime(event.timestamp) }}
            </div>
            <div class="timeline-middle">
              <i class="ph" :class="[action(event).icon, action(event).classes]" aria-hidden="true"></i>
            </div>
            <div class="timeline-end timeline-box border-base-200 py-2 px-3">
              <div class="font-semibold text-sm">{{ action(event).label }}</div>
              <p v-if="event.description" class="text-xs text-base-content/70 mt-0.5">
                {{ event.description }}
              </p>
              <p v-if="event.user" class="text-xs text-base-content/70 mt-0.5">
                {{ ["register", "unregister"].includes(event.action) ? "joueur·euse :" : "par" }}
                {{ event.user.name }}
              </p>
            </div>
            <hr v-if="index < events.length - 1" />
          </li>
        </ul>
      </div>
      <div v-else class="text-center py-10">
        <i class="ph ph-notebook text-2xl stat-icon" aria-hidden="true"></i>
        <p class="mt-2 text-base-content/70">Aucune activité enregistrée</p>
      </div>
    </div>
  </section>
</template>

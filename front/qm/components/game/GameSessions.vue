<script setup lang="ts">
/**
 * The game's sessions, latest first, numbered from the first; each can go to
 * an agenda, and the GM edits or cancels them here. A running campaign whose
 * GM may have forgotten the next session gets a reminder.
 */
import { computed } from "vue";

import type { Schemas } from "@shared/api/client";
import { formatSessionDay, formatTime } from "@shared/format";

import { sessionBadge, sessionNudge, type GamePage } from "../../gameDetails";
import CalendarMenu from "./CalendarMenu.vue";

type Session = Schemas["GameSession"];

const props = defineProps<{ game: GamePage; canManage: boolean; busy: boolean }>();
const emit = defineEmits<{
  add: [];
  edit: [session: Session, number: number];
  remove: [session: Session, number: number];
}>();

const rows = computed(() => {
  const count = props.game.sessions.length;
  return props.game.sessions
    .map((session, index) => {
      const hours = (new Date(session.end).getTime() - new Date(session.start).getTime()) / 3.6e6;
      return {
        session,
        number: index + 1,
        day: formatSessionDay(session.start),
        hours: `${formatTime(session.start)} — ${formatTime(session.end)}`,
        duration: Number.isInteger(hours) ? `${hours}` : hours.toFixed(1),
        badge: sessionBadge(session.start),
        calendar: {
          title: `${props.game.name} par ${props.game.gm.name} #${index + 1}`,
          description: `${props.game.type} - ${props.game.gm.name}`,
          start: session.start,
          end: session.end,
          url: `${window.location.origin}/annonces/${props.game.slug}/`,
        },
        last: index === count - 1,
      };
    })
    .reverse();
});

const nudge = computed(() => (props.canManage ? sessionNudge(props.game) : null));
</script>

<template>
  <section class="card bg-base-100 shadow-md" aria-labelledby="sessions-heading">
    <div class="card-body p-4">
      <h2
        id="sessions-heading"
        class="card-title text-sm font-bold uppercase tracking-wider text-base-content/70"
      >
        <i class="ph ph-calendar-dots" aria-hidden="true"></i> Sessions
      </h2>
      <!-- Focusable: a keyboard user can scroll it (WCAG 2.1.1). -->
      <ol
        v-if="rows.length"
        id="sessions-list"
        class="max-h-[20rem] overflow-y-auto space-y-2"
        tabindex="0"
        aria-labelledby="sessions-heading"
      >
        <li
          v-for="row in rows"
          :key="row.session.id"
          class="session-row flex items-center gap-3 rounded-lg px-3 py-2.5 border border-base-200"
        >
          <div
            class="text-lg font-black text-primary w-8 h-8 flex items-center justify-center rounded-full bg-primary/10 shrink-0"
          >
            <span class="sr-only">Session </span>{{ row.number }}
          </div>
          <div class="min-w-0">
            <div class="font-semibold leading-tight">{{ row.day }}</div>
            <div class="text-xs text-base-content/70">
              <i class="ph ph-clock" aria-hidden="true"></i>
              {{ row.hours }}
              <span class="ml-1">({{ row.duration }}h)</span>
            </div>
          </div>
          <div class="ml-auto shrink-0">
            <span v-if="row.badge" class="badge badge-sm" :class="row.badge.classes">{{
              row.badge.label
            }}</span>
          </div>
          <div class="flex items-center gap-1 shrink-0">
            <CalendarMenu
              data-tour="game-calendar"
              :entry="row.calendar"
              :label="`Ajouter la session ${row.number} à mon agenda`"
            />
            <template v-if="canManage">
              <button
                type="button"
                class="btn btn-xs btn-square"
                :aria-label="`Éditer la session ${row.number}`"
                :disabled="busy"
                @click="emit('edit', row.session, row.number)"
              >
                <i class="ph ph-pencil-simple text-sm" aria-hidden="true"></i>
              </button>
              <button
                type="button"
                class="btn btn-xs btn-square text-error-accent"
                :aria-label="`Supprimer la session ${row.number}`"
                :disabled="busy"
                @click="emit('remove', row.session, row.number)"
              >
                <i class="ph ph-trash text-sm" aria-hidden="true"></i>
              </button>
            </template>
          </div>
        </li>
      </ol>
      <div v-else class="text-center py-10">
        <i class="ph ph-calendar-x text-2xl stat-icon" aria-hidden="true"></i>
        <p class="mt-2 text-base-content/70">Aucune session planifiée</p>
      </div>

      <div v-if="nudge" class="alert alert-warning text-sm mt-2">
        <i class="ph ph-calendar-plus" aria-hidden="true"></i>
        <span>{{ nudge }}</span>
        <button type="button" class="btn btn-sm btn-warning gap-1" :disabled="busy" @click="emit('add')">
          <i class="ph ph-plus" aria-hidden="true"></i> Ajouter
        </button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.session-row:hover {
  background-color: var(--color-base-200);
}
</style>

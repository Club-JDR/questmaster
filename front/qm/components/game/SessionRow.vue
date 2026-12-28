<script setup lang="ts">
/** One session: its dates, "add to my agenda", and for the GM edit and cancel (confirmed in the row). */
import { computed, nextTick, ref, watch } from "vue";

import type { Schemas } from "@shared/api/client";
import { formatSessionDay, formatTime } from "@shared/format";

import { sessionBadge, type CalendarEntry } from "../../gameDetails";
import { formatDuration, sessionMinutes } from "../../sessionForm";
import CalendarMenu from "./CalendarMenu.vue";

const props = defineProps<{
  session: Schemas["GameSession"];
  number: number;
  calendar: CalendarEntry;
  canManage: boolean;
  /** Asking whether to cancel it. */
  asking: boolean;
  /** The game has a Discord channel, where changes are announced. */
  announced: boolean;
  busy: boolean;
  locked: boolean;
  error: string;
}>();
const emit = defineEmits<{ edit: []; ask: []; keep: []; remove: [] }>();

const badge = computed(() => sessionBadge(props.session.start));
const keepButton = ref<HTMLButtonElement | null>(null);
const editButton = ref<HTMLButtonElement | null>(null);
const removeButton = ref<HTMLButtonElement | null>(null);

watch(
  () => props.asking,
  async (asking) => {
    if (!asking) return;
    await nextTick();
    keepButton.value?.focus();
  },
);

async function keep(): Promise<void> {
  emit("keep");
  await nextTick();
  removeButton.value?.focus();
}

defineExpose({ focusEdit: () => editButton.value?.focus() });
</script>

<template>
  <div class="session-row rounded-lg px-3 py-2.5 border border-base-200">
    <div class="flex flex-wrap items-center gap-3">
      <div
        class="text-lg font-black text-primary w-8 h-8 flex items-center justify-center rounded-full bg-primary/10 shrink-0"
      >
        <span class="sr-only">Session </span>{{ number }}
      </div>
      <div class="min-w-0">
        <div class="font-semibold leading-tight">{{ formatSessionDay(session.start) }}</div>
        <div class="text-xs text-base-content/70">
          <i class="ph ph-clock" aria-hidden="true"></i>
          {{ formatTime(session.start) }} — {{ formatTime(session.end) }}
          <span class="ml-1">({{ formatDuration(sessionMinutes(session)) }})</span>
        </div>
      </div>
      <span v-if="badge" class="badge badge-sm ml-auto shrink-0" :class="badge.classes">{{ badge.label }}</span>
      <div class="flex items-center gap-1 shrink-0" :class="{ 'ml-auto': !badge }">
        <CalendarMenu
          data-tour="game-calendar"
          :entry="calendar"
          :label="`Ajouter la session ${number} à mon agenda`"
        />
        <template v-if="canManage">
          <button
            ref="editButton"
            type="button"
            class="btn btn-xs btn-ghost btn-square"
            :title="`Éditer la session ${number}`"
            :aria-label="`Éditer la session ${number}`"
            :disabled="locked"
            @click="emit('edit')"
          >
            <i class="ph ph-pencil-simple" aria-hidden="true"></i>
          </button>
          <button
            ref="removeButton"
            type="button"
            class="btn btn-xs btn-ghost btn-square text-error-accent"
            :title="`Supprimer la session ${number}`"
            :aria-label="`Supprimer la session ${number}`"
            :aria-expanded="asking"
            :disabled="locked"
            @click="emit('ask')"
          >
            <i class="ph ph-trash" aria-hidden="true"></i>
          </button>
        </template>
      </div>
    </div>
    <div
      v-if="asking"
      role="group"
      :aria-label="`Annuler la session ${number}`"
      class="mt-3 pt-3 border-t border-base-300 space-y-2 text-sm"
      @keydown.esc.stop="keep"
    >
      <p>
        Annuler cette session ?
        <template v-if="announced">Les joueur·euses seront prévenu·es sur Discord.</template>
      </p>
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
      <div class="flex gap-2">
        <button type="button" class="btn btn-error btn-sm flex-1" :disabled="busy" @click="emit('remove')">
          Supprimer
        </button>
        <button ref="keepButton" type="button" class="btn btn-sm btn-ghost flex-1" :disabled="busy" @click="keep">
          Garder
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.session-row:hover {
  background-color: var(--color-base-200);
}
</style>

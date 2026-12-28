<script setup lang="ts">
/**
 * Schedule or reschedule a session in the sessions card: a date, a start, and a
 * duration typed as in the slash commands (or an end time), with a live summary.
 */
import { computed, nextTick, onMounted, ref, useId, watch } from "vue";

import type { Schemas } from "@shared/api/client";

import { formatDuration, previewSession, type SessionBody, type SessionValues } from "../../sessionForm";

const props = defineProps<{
  label: string;
  initial: SessionValues;
  /** The duration when none is typed, and whose it is ("durée de la partie"). */
  defaultMinutes: number;
  defaultLabel: string;
  /** Send that duration (an edited session keeps its own). */
  sendDefault?: boolean;
  others: Pick<Schemas["GameSession"], "start" | "end">[];
  submitLabel: string;
  closeLabel: string;
  /** The game has a Discord channel, where changes are announced. */
  announced: boolean;
  busy: boolean;
  error: string;
}>();
const emit = defineEmits<{ save: [body: SessionBody]; close: [] }>();

const id = useId();
const values = ref<SessionValues>({ ...props.initial });
watch(
  () => props.initial,
  (initial) => (values.value = { ...initial }),
);

const preview = computed(() =>
  previewSession(values.value, props.defaultMinutes, props.others, props.sendDefault),
);

const dateField = ref<HTMLInputElement | null>(null);
const endField = ref<HTMLInputElement | null>(null);
const durationField = ref<HTMLInputElement | null>(null);

function focus(): void {
  dateField.value?.focus();
}
onMounted(focus);
defineExpose({ focus });

async function swap(): Promise<void> {
  values.value.byEnd = !values.value.byEnd;
  await nextTick();
  (values.value.byEnd ? endField.value : durationField.value)?.focus();
}

function submit(): void {
  if (props.busy) return;
  if (preview.value.ok) emit("save", preview.value.body);
  else focus();
}
</script>

<template>
  <form
    class="rounded-box border border-base-300 p-3 space-y-3 text-sm"
    :aria-label="label"
    novalidate
    @submit.prevent="submit"
    @keydown.esc.stop="emit('close')"
  >
    <div class="flex flex-wrap gap-3">
      <label class="flex-[2_1_9rem] min-w-0 space-y-1">
        <span class="font-semibold">Date</span>
        <input
          ref="dateField"
          v-model="values.date"
          type="date"
          class="input input-bordered input-sm w-full"
          :aria-describedby="`${id}-summary`"
          required
        />
      </label>
      <label class="flex-[1_1_6rem] min-w-0 space-y-1">
        <span class="font-semibold">Début</span>
        <input
          v-model="values.start"
          type="time"
          class="input input-bordered input-sm w-full"
          :aria-describedby="`${id}-summary`"
          required
        />
      </label>
      <label v-if="values.byEnd" class="flex-[1_1_6rem] min-w-0 space-y-1">
        <span class="font-semibold">Fin</span>
        <input
          ref="endField"
          v-model="values.end"
          type="time"
          class="input input-bordered input-sm w-full"
          :aria-describedby="`${id}-summary`"
          required
        />
      </label>
      <label v-else class="flex-[1_1_8rem] min-w-0 space-y-1">
        <span class="font-semibold">Durée</span>
        <input
          ref="durationField"
          v-model="values.duration"
          type="text"
          class="input input-bordered input-sm w-full"
          autocomplete="off"
          :placeholder="formatDuration(defaultMinutes)"
          :aria-describedby="`${id}-hint ${id}-summary`"
        />
      </label>
    </div>
    <p v-if="!values.byEnd" :id="`${id}-hint`" class="text-sm text-base-content/70 mt-1">
      Durée : ex. 3h ou 2h30 ; vide, {{ formatDuration(defaultMinutes) }} ({{ defaultLabel }}).
    </p>
    <button type="button" class="link text-xs min-h-6" @click="swap">
      {{ values.byEnd ? "Indiquer une durée" : "Indiquer une heure de fin" }}
    </button>
    <p :id="`${id}-summary`" aria-live="polite" :class="preview.ok ? 'font-semibold' : 'text-error-accent'">
      {{ preview.ok ? preview.summary : preview.message }}
    </p>
    <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
    <p v-if="announced" class="text-xs text-base-content/70">Un message sera posté dans le salon de la partie.</p>
    <div class="flex gap-2">
      <button type="submit" class="btn btn-primary btn-sm flex-1" :disabled="busy">{{ submitLabel }}</button>
      <button type="button" class="btn btn-sm btn-ghost flex-1" @click="emit('close')">{{ closeLabel }}</button>
    </div>
  </form>
</template>

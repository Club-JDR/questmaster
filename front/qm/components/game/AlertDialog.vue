<script setup lang="ts">
/**
 * The game page's report to the admins ("Signaler"): pick what it is about (a
 * template that starts the message with the questions the admins will ask), the
 * person and session concerned, write it, then read what the admins will get
 * before sending it.
 */
import { computed, nextTick, ref, useId, watch } from "vue";

import type { Schemas } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";

import {
  alertBody,
  defaultSessionId,
  isUntouched,
  ROLE_LABELS,
  sessionLabel,
  targetsFor,
  templatesFor,
  type AlertTable,
  type AlertTemplate,
  type ReporterRole,
} from "../../alertReport";

const props = defineProps<{
  table: AlertTable;
  gameName: string;
  meId: string;
  role: ReporterRole;
  maxLength: number;
  busy: boolean;
  error: string;
}>();
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ submit: [body: Schemas["GameAlert"]] }>();

const id = useId();
const template = ref<AlertTemplate | null>(null);
const targetId = ref("");
const sessionId = ref<number | null>(null);
const message = ref("");
const previewing = ref(false);
/** The message was found empty on the way to the preview. */
const blank = ref(false);

watch(open, (value) => {
  if (!value) return;
  template.value = null;
  targetId.value = "";
  sessionId.value = defaultSessionId(props.table.sessions);
  message.value = "";
  previewing.value = false;
  blank.value = false;
});

const templates = computed(() => templatesFor(props.role, props.table, props.meId));
const targets = computed(() => (template.value ? targetsFor(template.value, props.table, props.meId) : []));
const asksSession = computed(() => !!template.value?.session && props.table.sessions.length > 0);
const sessions = computed(() => [...props.table.sessions].sort((a, b) => b.start.localeCompare(a.start)));

function pick(next: AlertTemplate): void {
  const same = template.value?.reason === next.reason;
  template.value = same ? null : next;
  if (isUntouched(message.value)) message.value = same ? "" : next.text;
  const people = targetsFor(next, props.table, props.meId);
  if (same || !people.some((person) => person.id === targetId.value)) {
    targetId.value = !same && next.targetRequired && people.length === 1 ? people[0]!.id : "";
  }
}

function roleOf(personId: string): string {
  return personId === props.table.gm.id ? ROLE_LABELS.gm : ROLE_LABELS.player;
}

watch(message, () => {
  if (blank.value && message.value.trim()) blank.value = false;
});

const body = computed(() =>
  alertBody({
    reason: template.value?.reason ?? null,
    targetId: targetId.value,
    sessionId: asksSession.value ? sessionId.value : null,
    message: message.value,
  }),
);
const target = computed(() => targets.value.find((person) => person.id === targetId.value) ?? null);
const session = computed(() => props.table.sessions.find((s) => s.id === body.value.session_id) ?? null);

const atLimit = computed(() => message.value.length >= props.maxLength);
/** Show the preview (or the missing message), the focus following the content. */
async function review(): Promise<void> {
  blank.value = body.value.message === "";
  if (blank.value) {
    document.getElementById(`${id}-message`)?.focus();
    return;
  }
  previewing.value = true;
  await nextTick();
  document.getElementById(`${id}-preview`)?.focus();
}
async function edit(): Promise<void> {
  previewing.value = false;
  await nextTick();
  document.getElementById(`${id}-message`)?.focus();
}
</script>

<template>
  <ModalDialog v-model:open="open" title="Signalement" icon="ph-bell" icon-class="text-warning-accent" wide>
    <form v-if="!previewing" class="mt-4 space-y-4" @submit.prevent="review">
      <fieldset>
        <legend class="text-sm font-semibold mb-2">De quoi s'agit-il ?</legend>
        <div class="flex flex-wrap gap-2">
          <button
            v-for="item in templates"
            :key="item.reason"
            type="button"
            class="btn btn-sm"
            :class="template?.reason === item.reason ? 'btn-warning' : 'btn-outline'"
            :aria-pressed="template?.reason === item.reason"
            @click="pick(item)"
          >
            <i class="ph" :class="template?.reason === item.reason ? 'ph-check' : item.icon" aria-hidden="true"></i>
            {{ item.label }}
          </button>
        </div>
        <p class="text-xs text-base-content/70 mt-2">
          Facultatif : un modèle pose les questions utiles aux admins.
        </p>
      </fieldset>

      <div v-if="template && (targets.length || asksSession)" class="grid gap-4 sm:grid-cols-2">
        <label v-if="targets.length" class="form-control w-full" :for="`${id}-target`">
          <span class="label"><span class="label-text">Personne concernée</span></span>
          <select
            :id="`${id}-target`"
            v-model="targetId"
            class="select select-bordered w-full"
            :required="template.targetRequired"
          >
            <option value="" :disabled="template.targetRequired">
              {{ template.targetRequired ? "Choisissez…" : "Personne en particulier" }}
            </option>
            <option v-for="person in targets" :key="person.id" :value="person.id">
              {{ person.name }} ({{ roleOf(person.id) }})
            </option>
          </select>
        </label>
        <label v-if="asksSession" class="form-control w-full" :for="`${id}-session`">
          <span class="label"><span class="label-text">Session concernée</span></span>
          <select :id="`${id}-session`" v-model="sessionId" class="select select-bordered w-full">
            <option :value="null">Aucune en particulier</option>
            <option v-for="item in sessions" :key="item.id" :value="item.id">{{ sessionLabel(item) }}</option>
          </select>
        </label>
      </div>

      <div>
        <label class="form-control" :for="`${id}-message`">
          <span class="label"><span class="label-text">Décrivez les faits</span></span>
        </label>
        <textarea
          :id="`${id}-message`"
          v-model="message"
          class="textarea textarea-bordered w-full h-36"
          :class="{ 'textarea-error': atLimit || blank }"
          placeholder="Décrivez la situation..."
          :maxlength="maxLength"
          :aria-describedby="`${id}-count`"
          :aria-invalid="blank || undefined"
        ></textarea>
        <p
          :id="`${id}-count`"
          class="text-xs mt-1"
          :class="atLimit ? 'text-error-accent font-semibold' : 'text-base-content/70'"
          aria-live="polite"
        >
          {{ message.length }} / {{ maxLength }} caractères{{ atLimit ? " — limite atteinte" : "" }}
        </p>
        <p v-if="blank" role="alert" class="text-sm text-error-accent mt-1">Décrivez les faits avant d'envoyer.</p>
      </div>

      <p class="text-xs text-base-content/70">
        Transmis directement aux admins.
        <template v-if="role !== 'gm'">Le·a MJ saura uniquement qu'un signalement a été fait.</template>
      </p>
      <div class="modal-action">
        <button type="button" class="btn" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-warning">
          <i class="ph ph-eye" aria-hidden="true"></i>
          Prévisualiser
        </button>
      </div>
    </form>

    <div v-else class="mt-4 space-y-4">
      <p class="text-sm">Voici ce que recevront les admins :</p>
      <section
        :aria-labelledby="`${id}-preview`"
        class="rounded-box border border-base-300 border-l-4 border-l-error bg-base-200 p-4 space-y-3 text-sm"
      >
        <h3 :id="`${id}-preview`" class="font-bold" tabindex="-1">
          Signalement{{ template ? ` : ${template.label}` : "" }}
        </h3>
        <dl class="grid gap-x-6 gap-y-2 sm:grid-cols-2">
          <div>
            <dt class="font-semibold">Signalé par</dt>
            <dd>Vous ({{ ROLE_LABELS[role] }})</dd>
          </div>
          <div>
            <dt class="font-semibold">Annonce</dt>
            <dd>{{ gameName }}</dd>
          </div>
          <div v-if="target">
            <dt class="font-semibold">Personne concernée</dt>
            <dd>{{ target.name }} ({{ roleOf(target.id) }})</dd>
          </div>
          <div v-if="session">
            <dt class="font-semibold">Session concernée</dt>
            <dd>{{ sessionLabel(session) }}</dd>
          </div>
        </dl>
        <div>
          <p class="font-semibold">Message</p>
          <p class="whitespace-pre-wrap break-words">{{ body.message }}</p>
        </div>
      </section>
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn" :disabled="busy" @click="edit">
          <i class="ph ph-pencil-simple" aria-hidden="true"></i>
          Modifier
        </button>
        <button type="button" class="btn btn-warning" :disabled="busy" @click="emit('submit', body)">
          <i class="ph ph-paper-plane-tilt" aria-hidden="true"></i>
          Envoyer le signalement
        </button>
      </div>
    </div>
  </ModalDialog>
</template>

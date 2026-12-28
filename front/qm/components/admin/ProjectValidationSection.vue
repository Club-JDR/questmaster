<script setup lang="ts">
/**
 * A project's requests for the admins' opinion, in its card: the open one (its
 * kind, recap and day, each admin's answer and the caller's, changeable until it
 * is closed; an objection needs its reason), the « + » of its heading that asks
 * for one when none is open, and the past ones, folded, with their conclusions, a validation
 * with its outcome. Its
 * lead (any admin without one) closes it (a validation closes itself after its
 * day, counted) and writes a closed validation's conclusion when it has none, until the
 * project ends: its open request then closes with it, uncounted.
 */
import { computed, ref, useId, watch } from "vue";

import EmptyState from "@shared/components/EmptyState.vue";
import { formatDate } from "@shared/format";

import {
  ANSWER_BADGES,
  ANSWERS,
  answerTally,
  canClose,
  COMMENT_MAX,
  isClosed,
  MAJORITIES,
  openValidation,
  OUTCOMES,
  REQUEST_KINDS,
  voteCount,
  type Project,
  type ProjectAnswerChoice,
  type ProjectValidation,
} from "../../admin/projects";
import { votesWords } from "../../admin/decisions";
import { LABEL } from "@shared/forms";

const props = defineProps<{ project: Project; me: string; busy: boolean; headingId: string }>();
const emit = defineEmits<{
  ask: [];
  answer: [validation: ProjectValidation, choice: ProjectAnswerChoice, comment: string | null];
  close: [validation: ProjectValidation];
  conclude: [validation: ProjectValidation];
}>();

const id = useId();
const closed = computed(() => isClosed(props.project));
const open = computed(() => openValidation(props.project));
const past = computed(() => props.project.validations.filter((v) => v.closed_at).reverse());
const mine = computed(() => open.value?.answers.find((a) => a.user?.id === props.me) ?? null);
const others = computed(() => open.value?.answers.filter((a) => a.user?.id !== props.me) ?? []);
const closable = computed(() => canClose(props.project, props.me));

const choice = ref<ProjectAnswerChoice | "">("");
const comment = ref("");
const objecting = computed(() => choice.value === "objection");
watch(
  mine,
  (answer) => {
    choice.value = answer?.choice ?? "";
    comment.value = answer?.comment ?? "";
  },
  { immediate: true },
);

function submit(): void {
  if (!open.value || !choice.value || (objecting.value && !comment.value.trim())) return;
  emit("answer", open.value, choice.value, comment.value.trim() || null);
}
</script>

<template>
  <section :aria-labelledby="headingId" class="space-y-2 min-w-0">
    <div class="flex items-center justify-between gap-2">
      <h4 :id="headingId" class="font-bold text-sm">Avis des admins</h4>
      <button
        v-if="!open && !closed"
        type="button"
        class="btn btn-sm btn-ghost btn-square"
        title="Demander un avis…"
        aria-haspopup="dialog"
        :disabled="busy"
        @click="emit('ask')"
      >
        <i class="ph ph-plus" aria-hidden="true"></i>
        <span class="sr-only">Demander un avis…</span>
      </button>
    </div>
    <div v-if="open" class="rounded-box border border-base-300 p-3 space-y-2 text-sm">
      <p class="font-bold">{{ REQUEST_KINDS[open.kind].label }}</p>
      <p class="whitespace-pre-line">{{ open.recap }}</p>
      <p class="text-base-content/70">
        Réponses attendues pour le {{ formatDate(open.due_on ?? "", "long") }}, demandée par
        {{ open.asked_by?.name ?? "un ancien membre" }} · {{ answerTally(open) }}
      </p>
      <p v-if="open.kind === 'validation'" class="text-base-content/70">
        Se clôt d'elle-même après cette date{{ open.closes_early ? " ou dès que tous les admins ont répondu" : "" }}.
        Validée si D'accord et Suggestion réunissent {{ MAJORITIES[open.majority ?? "two_thirds"] }} des votes (Objection
        compte contre, Sans avis ne compte pas), avec {{ votesWords(open.min_votes) }} pour ou contre au minimum ·
        {{ voteCount(open) }}.
      </p>
      <ul v-if="others.length" class="space-y-1" aria-label="Réponses des autres admins">
        <li v-for="answer in others" :key="answer.user?.id ?? answer.answered_at">
          {{ answer.user?.name ?? "Ancien membre" }}
          <span class="badge badge-sm" :class="ANSWER_BADGES[answer.choice]">{{ ANSWERS[answer.choice] }}</span>
          <span v-if="answer.comment" class="text-base-content/70"> « {{ answer.comment }} »</span>
        </li>
      </ul>
      <form v-if="!closed" class="space-y-2" @submit.prevent="submit">
        <fieldset>
          <legend :class="LABEL">{{ mine ? "Votre réponse (modifiable)" : "Votre réponse" }}</legend>
          <div class="flex gap-4 flex-wrap">
            <label v-for="(label, value) in ANSWERS" :key="value" class="flex items-center gap-2 cursor-pointer">
              <input v-model="choice" type="radio" class="radio radio-sm" :name="`${id}-choice`" :value="value" required />
              {{ label }}
            </label>
          </div>
        </fieldset>
        <div>
          <label :for="`${id}-comment`" :class="LABEL">
            {{ objecting ? "Raison de l'objection (obligatoire)" : "Commentaire (facultatif)" }}
          </label>
          <textarea
            :id="`${id}-comment`"
            v-model="comment"
            class="textarea w-full"
            rows="2"
            :required="objecting"
            :maxlength="COMMENT_MAX"
            :aria-describedby="objecting ? `${id}-comment-hint` : undefined"
          ></textarea>
          <p v-if="objecting" :id="`${id}-comment-hint`" class="text-sm text-base-content/70 mt-1">
            Le bot l'écrit dans le post du projet, pour en discuter. L'objection se lève en changeant votre réponse.
          </p>
        </div>
        <div class="flex gap-2 flex-wrap">
          <button type="submit" class="btn btn-sm btn-primary" :disabled="busy || !choice || (objecting && !comment.trim())">
            {{ mine ? "Changer ma réponse" : "Répondre" }}
          </button>
          <button
            v-if="closable"
            type="button"
            class="btn btn-sm gap-1"
            aria-haspopup="dialog"
            :disabled="busy"
            @click="emit('close', open)"
          >
            <i class="ph ph-seal-check" aria-hidden="true"></i>
            {{ open.kind === "validation" ? "Clore maintenant…" : "Clore la demande…" }}
          </button>
        </div>
      </form>
    </div>
    <EmptyState v-else-if="!closed" section text="Aucune demande en cours." />
    <details v-if="past.length" class="text-sm">
      <summary class="cursor-pointer">Demandes passées ({{ past.length }})</summary>
      <ol class="mt-2 space-y-2">
        <li v-for="validation in past" :key="validation.id">
          <p class="font-bold">{{ REQUEST_KINDS[validation.kind].label }}</p>
          <p class="whitespace-pre-line">{{ validation.recap }}</p>
          <p v-if="validation.outcome">
            <span class="badge badge-sm" :class="OUTCOMES[validation.outcome].badge">
              {{ OUTCOMES[validation.outcome].label }}
            </span>
            <span class="text-base-content/70">
              {{ voteCount(validation) }} ·
              {{ validation.closed_by ? `close par ${validation.closed_by.name}` : "close d'elle-même" }}, le
              {{ formatDate(validation.closed_at ?? "", "short") }}
            </span>
          </p>
          <p v-if="validation.conclusion">
            <span class="font-bold">Conclusion :</span> {{ validation.conclusion }}
            <span v-if="!validation.outcome" class="text-base-content/70">
              — {{ validation.closed_by?.name ?? "Ancien membre" }}, le
              {{ formatDate(validation.closed_at ?? "", "short") }} · {{ answerTally(validation) }}
            </span>
          </p>
          <p v-else-if="!validation.outcome" class="text-base-content/70">
            Close avec la fin du projet, sans décompte, le
            {{ formatDate(validation.closed_at ?? "", "short") }} · {{ answerTally(validation) }}
          </p>
          <button
            v-else-if="closable && !closed"
            type="button"
            class="btn btn-xs gap-1"
            aria-haspopup="dialog"
            :disabled="busy"
            @click="emit('conclude', validation)"
          >
            <i class="ph ph-pencil-simple" aria-hidden="true"></i> Écrire la conclusion…
          </button>
        </li>
      </ol>
    </details>
  </section>
</template>

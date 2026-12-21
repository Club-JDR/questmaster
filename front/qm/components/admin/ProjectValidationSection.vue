<script setup lang="ts">
/**
 * A project's validation, in its card: the open one (its recap, its day, each
 * admin's answer and the caller's, changeable until it is closed), the button
 * that asks for one when none is open, and the closed ones, folded, with their
 * conclusions. Its lead (any admin without one) closes it.
 */
import { computed, ref, useId, watch } from "vue";

import { formatDate } from "@shared/format";

import {
  ANSWER_BADGES,
  ANSWERS,
  answerTally,
  canClose,
  COMMENT_MAX,
  isClosed,
  openValidation,
  type Project,
  type ProjectAnswerChoice,
  type ProjectValidation,
} from "../../admin/projects";

const props = defineProps<{ project: Project; me: string; busy: boolean; headingId: string }>();
const emit = defineEmits<{
  ask: [];
  answer: [validation: ProjectValidation, choice: ProjectAnswerChoice, comment: string | null];
  close: [validation: ProjectValidation];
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
watch(
  mine,
  (answer) => {
    choice.value = answer?.choice ?? "";
    comment.value = answer?.comment ?? "";
  },
  { immediate: true },
);

function submit(): void {
  if (!open.value || !choice.value) return;
  emit("answer", open.value, choice.value, comment.value.trim() || null);
}
</script>

<template>
  <section :aria-labelledby="headingId" class="space-y-2">
    <h4 :id="headingId" class="font-bold text-sm">Validation</h4>
    <div v-if="open" class="rounded-box border border-base-300 p-3 space-y-2 text-sm">
      <p class="whitespace-pre-line">{{ open.recap }}</p>
      <p class="text-base-content/70">
        Réponses attendues pour le {{ formatDate(open.due_on, "long") }}, demandée par
        {{ open.asked_by?.name ?? "un ancien membre" }} · {{ answerTally(open) }}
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
          <legend class="font-bold mb-1">{{ mine ? "Votre réponse (modifiable)" : "Votre réponse" }}</legend>
          <div class="flex gap-4 flex-wrap">
            <label v-for="(label, value) in ANSWERS" :key="value" class="flex items-center gap-2 cursor-pointer">
              <input v-model="choice" type="radio" class="radio radio-sm" :name="`${id}-choice`" :value="value" required />
              {{ label }}
            </label>
          </div>
        </fieldset>
        <div>
          <label :for="`${id}-comment`" class="label text-base-content">Commentaire (facultatif)</label>
          <textarea
            :id="`${id}-comment`"
            v-model="comment"
            class="textarea w-full"
            rows="2"
            :maxlength="COMMENT_MAX"
          ></textarea>
        </div>
        <div class="flex gap-2 flex-wrap">
          <button type="submit" class="btn btn-sm btn-primary" :disabled="busy || !choice">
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
            <i class="ph ph-seal-check" aria-hidden="true"></i> Clore la validation…
          </button>
        </div>
      </form>
    </div>
    <template v-else-if="!closed">
      <p class="text-sm text-base-content/70">Aucune validation en cours.</p>
      <button type="button" class="btn btn-xs gap-1" aria-haspopup="dialog" :disabled="busy" @click="emit('ask')">
        <i class="ph ph-check-square-offset" aria-hidden="true"></i> Demander une validation
      </button>
    </template>
    <details v-if="past.length" class="text-sm">
      <summary class="cursor-pointer">Validations closes ({{ past.length }})</summary>
      <ol class="mt-2 space-y-2">
        <li v-for="validation in past" :key="validation.id">
          <p class="whitespace-pre-line">{{ validation.recap }}</p>
          <p>
            <span class="font-bold">Conclusion :</span> {{ validation.conclusion }}
            <span class="text-base-content/70">
              — {{ validation.closed_by?.name ?? "Ancien membre" }}, le
              {{ formatDate(validation.closed_at ?? "", "short") }} · {{ answerTally(validation) }}
            </span>
          </p>
        </li>
      </ol>
    </details>
  </section>
</template>

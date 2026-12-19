<script setup lang="ts">
/**
 * Write an admin task: a new one (with its subtasks, taken at once or not), or
 * an open one's title, detail and deadline. The page saves; the dialog stays
 * open with `error` when it is refused.
 */
import { computed, ref, useId, watch } from "vue";

import type { Schemas } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";

import { BODY_MAX, STEP_MAX, STEPS_MAX, TITLE_MAX, type Todo } from "../../admin/todos";

const props = defineProps<{ todo: Todo | null; busy: boolean; error: string }>();
const emit = defineEmits<{ create: [task: Schemas["TodoInput"]]; change: [task: Schemas["TodoUpdate"]] }>();
const open = defineModel<boolean>("open", { required: true });

const id = useId();
const title = ref("");
const body = ref("");
const due = ref("");
const steps = ref("");
const take = ref(false);

watch(open, (shown) => {
  if (!shown) return;
  title.value = props.todo?.title ?? "";
  body.value = props.todo?.body ?? "";
  due.value = props.todo?.due_on ?? "";
  steps.value = "";
  take.value = false;
});

const labels = computed(() =>
  steps.value
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean),
);
const stepsProblem = computed(() => {
  if (labels.value.length > STEPS_MAX) return `${STEPS_MAX} sous-tâches au maximum.`;
  return labels.value.some((label) => label.length > STEP_MAX) ? `${STEP_MAX} caractères au maximum par sous-tâche.` : "";
});

function submit(): void {
  if (stepsProblem.value) return;
  const written = { title: title.value.trim(), body: body.value.trim() || null, due_on: due.value || null };
  if (props.todo) emit("change", written);
  else emit("create", { ...written, steps: labels.value, take: take.value });
}
</script>

<template>
  <ModalDialog v-model:open="open" :title="todo ? 'Modifier la tâche' : 'Nouvelle tâche'" :icon="todo ? 'ph-pencil-simple' : 'ph-plus-circle'">
    <form class="space-y-3 pt-3" @submit.prevent="submit">
      <div>
        <label :for="`${id}-title`" class="label text-base-content font-bold">Titre</label>
        <input :id="`${id}-title`" v-model="title" class="input w-full" required pattern=".*\S.*" :maxlength="TITLE_MAX" />
      </div>
      <div>
        <label :for="`${id}-body`" class="label text-base-content font-bold">Détail (facultatif)</label>
        <textarea :id="`${id}-body`" v-model="body" class="textarea w-full" rows="3" :maxlength="BODY_MAX"></textarea>
      </div>
      <div>
        <label :for="`${id}-due`" class="label text-base-content font-bold">Date limite (facultatif)</label>
        <input :id="`${id}-due`" v-model="due" type="date" class="input w-full" />
      </div>
      <template v-if="!todo">
        <div>
          <label :for="`${id}-steps`" class="label text-base-content font-bold">Sous-tâches, une par ligne (facultatif)</label>
          <textarea
            :id="`${id}-steps`"
            v-model="steps"
            class="textarea w-full"
            rows="3"
            :aria-invalid="Boolean(stepsProblem)"
            :aria-describedby="stepsProblem ? `${id}-steps-problem` : undefined"
          ></textarea>
          <p v-if="stepsProblem" :id="`${id}-steps-problem`" role="alert" class="text-sm text-error-accent">{{ stepsProblem }}</p>
        </div>
        <label class="flex items-center gap-2 cursor-pointer">
          <input v-model="take" type="checkbox" class="checkbox checkbox-sm" /> Je la prends tout de suite
        </label>
      </template>
      <p v-if="error" role="alert" class="text-sm text-error-accent">{{ error }}</p>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy">{{ todo ? "Enregistrer" : "Créer la tâche" }}</button>
      </div>
    </form>
  </ModalDialog>
</template>

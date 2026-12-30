<script setup lang="ts">
/**
 * Write an admin task: a new one (with its subtasks, taken at once or not), or
 * an open one's title and deadline, and for a project's whether it is posted in
 * #admin-todo and which of its project's open tasks it waits on (« Après… »,
 * `choices`, loaded by the page). The page saves; the dialog stays
 * open with `error` when it is refused. A project's task due after its
 * project's deadline (`deadline`, from the refusal) may move that deadline.
 */
import { computed, ref, useId, watch } from "vue";

import type { Schemas } from "@shared/api/client";
import ModalDialog from "@shared/components/ModalDialog.vue";
import { formatDate } from "@shared/format";

import { STEP_MAX, STEPS_MAX, TITLE_MAX, type Todo } from "../../admin/todos";
import { LABEL } from "@shared/forms";

const props = defineProps<{
  todo: Todo | null;
  busy: boolean;
  error: string;
  deadline?: string | null;
  /** The other open tasks of its project, once loaded. */
  choices?: { id: number; title: string }[];
}>();
const emit = defineEmits<{ create: [task: Schemas["TodoInput"]]; change: [task: Schemas["TodoUpdate"]] }>();
const open = defineModel<boolean>("open", { required: true });

const id = useId();
const title = ref("");
const due = ref("");
const steps = ref("");
const take = ref(false);
const inChannel = ref(true);
const after = ref<number[]>([]);
const ofProject = computed(() => Boolean(props.todo?.links.some((link) => link.kind === "project")));

watch(open, (shown) => {
  if (!shown) return;
  title.value = props.todo?.title ?? "";
  due.value = props.todo?.due_on ?? "";
  steps.value = "";
  take.value = false;
  inChannel.value = props.todo?.in_channel ?? true;
  after.value = props.todo?.after.map((other) => other.id) ?? [];
});
// Those it waits on that are done stay; the open ones are offered with the others.
const offered = computed(() => {
  const open = props.choices ?? [];
  const done = (props.todo?.after ?? []).filter((other) => other.done && !open.some((each) => each.id === other.id));
  return [...open, ...done];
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

// The refusal still stands for the day written: offer to move the project's deadline to it.
const canMove = computed(() => Boolean(props.todo && props.deadline && due.value && due.value > props.deadline));

function submit(moveDeadline = false): void {
  if (stepsProblem.value) return;
  const written = { title: title.value.trim(), due_on: due.value || null };
  const channel = ofProject.value ? { in_channel: inChannel.value, ...(props.choices ? { after: after.value } : {}) } : {};
  if (props.todo) emit("change", { ...written, move_deadline: moveDeadline, ...channel });
  else emit("create", { ...written, steps: labels.value, take: take.value, move_deadline: false, in_channel: true, after: [] });
}
</script>

<template>
  <ModalDialog v-model:open="open" :title="todo ? 'Modifier la tâche' : 'Nouvelle tâche'" :icon="todo ? 'ph-pencil-simple' : 'ph-plus-circle'">
    <form class="space-y-3 pt-3" @submit.prevent="submit()">
      <div>
        <label :for="`${id}-title`" :class="LABEL">Titre</label>
        <input :id="`${id}-title`" v-model="title" class="input w-full" required pattern=".*\S.*" :maxlength="TITLE_MAX" />
      </div>
      <div>
        <label :for="`${id}-due`" :class="LABEL">Date limite (facultatif)</label>
        <input :id="`${id}-due`" v-model="due" type="date" class="input w-full" />
      </div>
      <label v-if="ofProject" class="flex items-center gap-2 cursor-pointer">
        <input v-model="inChannel" type="checkbox" class="checkbox checkbox-sm" /> Postée dans #admin-todo
      </label>
      <fieldset v-if="ofProject && offered.length" data-todo-after>
        <legend :class="LABEL">Après… (facultatif)</legend>
        <p :id="`${id}-after-hint`" class="text-sm text-base-content/70 pb-1">
          Elle n'est ni postée ni rappelée avant que ces tâches soient faites.
        </p>
        <label v-for="other in offered" :key="other.id" class="flex items-center gap-2 cursor-pointer py-0.5">
          <input
            v-model="after"
            :value="other.id"
            type="checkbox"
            class="checkbox checkbox-sm"
            :aria-describedby="`${id}-after-hint`"
          />
          <span class="break-words min-w-0">{{ other.title }}</span>
        </label>
      </fieldset>
      <template v-if="!todo">
        <div>
          <label :for="`${id}-steps`" :class="LABEL">Sous-tâches, une par ligne (facultatif)</label>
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
      <button v-if="canMove" type="button" class="btn btn-sm gap-1" :disabled="busy" @click="submit(true)">
        <i class="ph ph-calendar-check" aria-hidden="true"></i> Décaler l'échéance du projet au
        {{ formatDate(due, "long") }}
      </button>
      <div class="modal-action">
        <button type="button" class="btn btn-ghost" @click="open = false">Annuler</button>
        <button type="submit" class="btn btn-primary" :disabled="busy">{{ todo ? "Enregistrer" : "Créer la tâche" }}</button>
      </div>
    </form>
  </ModalDialog>
</template>

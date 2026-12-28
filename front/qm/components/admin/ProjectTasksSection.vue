<script setup lang="ts">
/**
 * A project's tasks still to do, in its card: its steps, tasks of the todo,
 * the late ones first, then by deadline. Each shows who took it (their avatar,
 * a dashed circle while nobody has), its link in the todo and its deadline;
 * past five, the others unfold. The finished ones are on the timeline. While
 * the project is open, the « + » of its heading unfolds a form creating one,
 * with a deadline if any, posted in #admin-todo with a link back to the project
 * (Escape folds it again). A deadline after the project's says so, and creating
 * the task then moves the project's deadline to it.
 */
import { computed, nextTick, ref, useId } from "vue";
import { RouterLink } from "vue-router";

import { formatDate } from "@shared/format";

import { afterDeadline, isClosed, isLate, openTasks, type Project, taskStatus } from "../../admin/projects";
import { TITLE_MAX } from "../../admin/todos";

const SHOWN = 5;

const props = defineProps<{ project: Project; busy: boolean; headingId: string; today: string }>();
const emit = defineEmits<{ add: [title: string, dueOn: string | null, moveDeadline: boolean, sent: () => void] }>();

const id = useId();
const title = ref("");
const dueOn = ref("");
const adding = ref(false);
const unfolded = ref(false);
const field = ref<HTMLInputElement | null>(null);

const tasks = computed(() => openTasks(props.project, props.today));
const shown = computed(() => (unfolded.value ? tasks.value : tasks.value.slice(0, SHOWN)));
const hidden = computed(() => tasks.value.length - SHOWN);
const doneCount = computed(() => props.project.tasks.filter((task) => task.done_at).length);
const pastDeadline = computed(() => afterDeadline(props.project, dueOn.value || null));

async function toggle(): Promise<void> {
  adding.value = !adding.value;
  if (!adding.value) return;
  await nextTick();
  field.value?.focus();
}
function fold(): void {
  adding.value = false;
  title.value = dueOn.value = "";
}
function submit(): void {
  const text = title.value.trim();
  if (text) emit("add", text, dueOn.value || null, pastDeadline.value, () => (title.value = dueOn.value = ""));
}
</script>

<template>
  <section :aria-labelledby="headingId" class="space-y-2 min-w-0">
    <div class="flex items-center justify-between gap-2">
      <h4 :id="headingId" class="font-bold text-sm">
        Tâches
        <span v-if="tasks.length" class="font-normal text-base-content/70">({{ tasks.length }} à faire)</span>
      </h4>
      <button
        v-if="!isClosed(project)"
        type="button"
        class="btn btn-sm btn-ghost btn-square"
        title="Nouvelle tâche liée"
        :aria-expanded="adding"
        :aria-controls="adding ? `${id}-form` : undefined"
        @click="toggle"
      >
        <i class="ph" :class="adding ? 'ph-minus' : 'ph-plus'" aria-hidden="true"></i>
        <span class="sr-only">Nouvelle tâche liée</span>
      </button>
    </div>
    <form
      v-if="adding && !isClosed(project)"
      :id="`${id}-form`"
      class="flex gap-2 flex-wrap items-end"
      @submit.prevent="submit"
      @keydown.esc="fold"
    >
      <div class="grow basis-48">
        <label :for="`${id}-task`" class="sr-only">Nouvelle tâche liée</label>
        <input
          :id="`${id}-task`"
          ref="field"
          v-model="title"
          class="input input-sm w-full"
          required
          pattern=".*\S.*"
          :maxlength="TITLE_MAX"
          placeholder="Nouvelle tâche, postée dans #admin-todo"
        />
      </div>
      <div>
        <label :for="`${id}-due`" class="text-xs text-base-content/70 block">Date limite (facultatif)</label>
        <input
          :id="`${id}-due`"
          v-model="dueOn"
          type="date"
          class="input input-sm"
          :aria-describedby="pastDeadline ? `${id}-past` : undefined"
        />
      </div>
      <button type="submit" class="btn btn-sm gap-1" :disabled="busy || !title.trim()">
        <i class="ph ph-list-plus" aria-hidden="true"></i> {{ pastDeadline ? "Créer et décaler l'échéance" : "Créer la tâche" }}
      </button>
      <p v-if="pastDeadline" :id="`${id}-past`" class="basis-full text-sm text-warning-accent" data-past-deadline>
        <i class="ph ph-warning" aria-hidden="true"></i>
        Après l'échéance du projet, le {{ formatDate(project.due_on!, "long") }} : créer la tâche décale l'échéance au
        {{ formatDate(dueOn, "long") }}. Sinon, choisissez une date avant.
      </p>
    </form>
    <ul v-if="tasks.length" class="space-y-1.5 text-sm" :id="`${id}-list`">
      <li v-for="task in shown" :key="task.id" class="flex items-center gap-2" data-project-task>
        <img
          v-if="task.assignee"
          :src="task.assignee.avatar"
          alt=""
          class="w-6 h-6 rounded-full shrink-0"
          :title="taskStatus(task)"
        />
        <i v-else class="ph ph-user-circle-dashed text-2xl leading-none shrink-0" :title="taskStatus(task)" aria-hidden="true"></i>
        <RouterLink :to="{ path: '/admin/todo/', query: { tache: String(task.id) } }" class="link grow min-w-0 truncate">
          {{ task.title }}
        </RouterLink>
        <span class="sr-only">{{ taskStatus(task) }}</span>
        <span
          v-if="task.due_on"
          class="shrink-0"
          :class="isLate(task, today) ? 'text-error-accent font-bold' : 'text-base-content/70'"
        >
          {{ formatDate(task.due_on, "short") }}{{ isLate(task, today) ? ", dépassée" : "" }}
        </span>
      </li>
    </ul>
    <p v-else class="text-sm text-base-content/70">Aucune tâche à faire.</p>
    <button
      v-if="hidden > 0"
      type="button"
      class="btn btn-link btn-sm px-0 min-h-0 h-auto"
      :aria-expanded="unfolded"
      :aria-controls="`${id}-list`"
      @click="unfolded = !unfolded"
    >
      {{ unfolded ? "Replier" : `Voir les ${hidden} autres` }}
    </button>
    <p v-if="doneCount" class="text-sm text-base-content/70">
      {{ doneCount === 1 ? "1 tâche faite" : `${doneCount} tâches faites` }}, sur la frise des échéances.
    </p>
  </section>
</template>

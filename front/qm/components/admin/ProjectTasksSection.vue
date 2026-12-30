<script setup lang="ts">
/**
 * A project's tasks still to do, in its card: its steps, tasks of the todo,
 * the late ones first, then by deadline. Each shows who took it (their avatar,
 * a dashed circle while nobody has), its link in the todo and its deadline;
 * past five, the others unfold. The finished ones are on the timeline. While
 * the project is open, the « + » of its heading unfolds a form creating one,
 * with a deadline if any, linked back to the project; posted in #admin-todo
 * only when ticked, else recalled in the project's post (Escape folds it again). A deadline after the project's says so, and creating
 * the task then moves the project's deadline to it. « Après… » makes it wait on
 * open tasks of the project: neither posted nor recalled before they are done;
 * the list says what a task still waits on.
 */
import { computed, nextTick, ref, useId } from "vue";
import { RouterLink } from "vue-router";

import EmptyState from "@shared/components/EmptyState.vue";
import { formatDate } from "@shared/format";

import {
  afterDeadline,
  isClosed,
  isLate,
  type NewProjectTask,
  openTasks,
  type Project,
  type ProjectTask,
  taskStatus,
  waitingOn,
} from "../../admin/projects";
import { TITLE_MAX, titlesText } from "../../admin/todos";
import UserAvatar from "@shared/components/UserAvatar.vue";
import { LABEL } from "@shared/forms";

const SHOWN = 5;

const props = defineProps<{ project: Project; busy: boolean; headingId: string; today: string }>();
const emit = defineEmits<{ add: [task: NewProjectTask, sent: () => void] }>();

const id = useId();
const title = ref("");
const dueOn = ref("");
const inChannel = ref(false);
const after = ref<number[]>([]);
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
  inChannel.value = false;
  after.value = [];
}
const waiting = (task: ProjectTask) => titlesText(waitingOn(props.project, task).map((other) => other.title));
function submit(): void {
  const text = title.value.trim();
  if (!text) return;
  const task = {
    title: text,
    dueOn: dueOn.value || null,
    moveDeadline: pastDeadline.value,
    inChannel: inChannel.value,
    after: [...after.value],
  };
  emit("add", task, () => {
    title.value = dueOn.value = "";
    after.value = [];
  });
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
          placeholder="Nouvelle tâche"
        />
      </div>
      <div>
        <label :for="`${id}-due`" :class="LABEL">Date limite (facultatif)</label>
        <input
          :id="`${id}-due`"
          v-model="dueOn"
          type="date"
          class="input input-sm"
          :aria-describedby="pastDeadline ? `${id}-past` : undefined"
        />
      </div>
      <label class="flex items-center gap-2 cursor-pointer text-sm py-1.5">
        <input v-model="inChannel" type="checkbox" class="checkbox checkbox-sm" /> Poster dans #admin-todo
      </label>
      <fieldset v-if="tasks.length" class="basis-full" data-task-after>
        <legend :class="LABEL">Après… (facultatif)</legend>
        <div class="flex flex-wrap gap-x-4 gap-y-1">
          <label v-for="task in tasks" :key="task.id" class="flex items-center gap-2 cursor-pointer text-sm min-w-0">
            <input v-model="after" :value="task.id" type="checkbox" class="checkbox checkbox-sm" />
            <span class="truncate">{{ task.title }}</span>
          </label>
        </div>
      </fieldset>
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
        <UserAvatar :user="task.assignee" size="sm" :title="taskStatus(task)" />
        <span class="grow min-w-0 flex flex-col">
          <RouterLink :to="{ path: '/admin/todo/', query: { tache: String(task.id) } }" class="link truncate">
            {{ task.title }}
          </RouterLink>
          <span v-if="task.blocked" class="text-xs text-base-content/70 truncate" data-task-waiting>
            <i class="ph ph-hourglass-medium" aria-hidden="true"></i> après {{ waiting(task) }}
          </span>
        </span>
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
    <EmptyState v-else section text="Aucune tâche à faire." />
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

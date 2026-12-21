<script setup lang="ts">
/**
 * The tasks of the todo made for a project, in its card: each with where it
 * stands, a link to it in the todo, and, while the project is open, a field
 * that creates one, posted in #admin-todo with a link back to the project.
 */
import { ref, useId } from "vue";
import { RouterLink } from "vue-router";

import { isClosed, type Project, TASK_BADGES, taskStatus } from "../../admin/projects";
import { TITLE_MAX } from "../../admin/todos";

const props = defineProps<{ project: Project; busy: boolean; headingId: string }>();
const emit = defineEmits<{ add: [title: string, sent: () => void] }>();

const id = useId();
const title = ref("");

function submit(): void {
  const text = title.value.trim();
  if (text) emit("add", text, () => (title.value = ""));
}
</script>

<template>
  <section :aria-labelledby="headingId" class="space-y-1">
    <h4 :id="headingId" class="font-bold text-sm">Tâches liées dans la todo</h4>
    <ul v-if="project.tasks.length" class="space-y-1 text-sm">
      <li v-for="task in project.tasks" :key="task.id" class="flex items-center gap-2 flex-wrap">
        <RouterLink :to="{ path: '/admin/todo/', query: { tache: String(task.id) } }" class="link grow">
          {{ task.title }}
        </RouterLink>
        <span class="badge badge-sm" :class="TASK_BADGES[task.status]">{{ taskStatus(task) }}</span>
      </li>
    </ul>
    <p v-else class="text-sm text-base-content/70">Aucune tâche liée.</p>
    <form v-if="!isClosed(props.project)" class="flex gap-2 flex-wrap" @submit.prevent="submit">
      <label :for="`${id}-task`" class="sr-only">Nouvelle tâche liée</label>
      <input
        :id="`${id}-task`"
        v-model="title"
        class="input input-sm grow"
        required
        pattern=".*\S.*"
        :maxlength="TITLE_MAX"
        placeholder="Nouvelle tâche, postée dans #admin-todo"
      />
      <button type="submit" class="btn btn-sm gap-1" :disabled="busy || !title.trim()">
        <i class="ph ph-list-plus" aria-hidden="true"></i> Créer la tâche
      </button>
    </form>
  </section>
</template>

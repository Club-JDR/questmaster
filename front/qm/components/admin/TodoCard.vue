<script setup lang="ts">
/**
 * An admin task: where it comes from, its deadline, its subtasks and who has
 * it; unfolded, its log, comments and the subtasks' edition. It only says what
 * the admin asks for: the page writes.
 */
import { computed, nextTick, ref, useId } from "vue";

import { formatDate } from "@shared/format";

import {
  COMMENT_MAX,
  commentsOf,
  dueTiming,
  idleText,
  LINKS,
  logAuthor,
  logText,
  SOURCES,
  STEP_MAX,
  STEPS_MAX,
  type Todo,
} from "../../admin/todos";

const props = defineProps<{ todo: Todo; me: string; busy: boolean }>();
const emit = defineEmits<{
  take: [];
  release: [];
  finish: [];
  reopen: [];
  giveGmRole: [];
  edit: [];
  /** `refused` puts the box back. */
  tick: [stepId: number, done: boolean, refused: () => void];
  removeStep: [stepId: number];
  /** `sent` empties the field, once saved. */
  addStep: [label: string, sent: () => void];
  comment: [message: string, sent: () => void];
}>();
const unfolded = defineModel<boolean>("unfolded", { default: false });

const id = useId();
const done = computed(() => props.todo.status === "done");
const mine = computed(() => props.todo.assignee?.id === props.me);
const timing = computed(() => (props.todo.due_on && !done.value ? dueTiming(props.todo.due_on) : null));
const idle = computed(() => idleText(props.todo));
/** The links, but the one its button already is. */
const links = computed(() => props.todo.links.filter((link) => link.url !== props.todo.button?.url));
const comments = computed(() => commentsOf(props.todo));
const lastComment = computed(() => comments.value.at(-1));
const ticked = computed(() => props.todo.steps.filter((step) => step.done).length);
const when = (iso: string) => formatDate(iso, "dayAndTime");
const nameOf = (person: Todo["assignee"]) => {
  if (!person) return "Ancien membre";
  return person.id === props.me ? "Vous" : person.name;
};

const commentField = ref<HTMLInputElement | null>(null);
async function writeComment(): Promise<void> {
  unfolded.value = true;
  await nextTick();
  commentField.value?.focus();
}

const comment = ref("");
function sendComment(): void {
  if (comment.value.trim()) emit("comment", comment.value.trim(), () => (comment.value = ""));
}
const newStep = ref("");
function sendStep(): void {
  if (newStep.value.trim()) emit("addStep", newStep.value.trim(), () => (newStep.value = ""));
}
function tick(stepId: number, event: Event): void {
  const box = event.target as HTMLInputElement;
  const wanted = box.checked;
  emit("tick", stepId, wanted, () => (box.checked = !wanted));
}
</script>

<template>
  <article data-tour="todo-card" class="card bg-base-100" :aria-labelledby="`${id}-title`">
    <div class="card-body p-4 gap-2">
      <p class="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-base-content/70">
        <span>
          <i class="ph" :class="SOURCES[todo.source].icon" aria-hidden="true"></i>
          {{ SOURCES[todo.source].label }}<template v-if="todo.origin_author"> de {{ todo.origin_author }}</template
          ><template v-if="todo.created_by"> · {{ todo.created_by.name }}</template>
        </span>
        <span v-if="done && todo.done_at">Terminée par {{ nameOf(todo.done_by) }}, le {{ when(todo.done_at) }}</span>
        <span v-else>{{ when(todo.created_at) }}</span>
        <span
          v-if="timing"
          :class="{ 'font-bold text-error-accent': timing.tone === 'late', 'font-bold text-base-content': timing.tone === 'soon' }"
        >
          <i class="ph ph-calendar-blank" aria-hidden="true"></i> {{ timing.text }}
        </span>
        <span v-if="idle" class="font-bold text-error-accent">{{ idle }}</span>
      </p>
      <h3 :id="`${id}-title`" class="font-bold text-lg leading-snug break-words" tabindex="-1" data-todo-title>{{ todo.title }}</h3>
      <template v-if="todo.body && todo.body !== todo.title && (!done || unfolded)">
        <blockquote v-if="todo.source === 'message'" class="whitespace-pre-line break-words border-l-4 border-base-content/30 pl-3">{{ todo.body }}</blockquote>
        <p v-else class="whitespace-pre-line break-words">{{ todo.body }}</p>
      </template>
      <ul v-if="links.length && (!done || unfolded)" class="flex flex-wrap gap-x-4 text-sm" :aria-label="`Liens de ${todo.title}`">
        <li v-for="link in links" :key="link.url">
          <RouterLink v-if="link.url.startsWith('/')" :to="link.url" class="link inline-block py-1">{{ LINKS[link.kind] }}</RouterLink>
          <a v-else :href="link.url" class="link inline-block py-1">{{ LINKS[link.kind] }}</a>
        </li>
      </ul>
      <p v-if="todo.button">
        <RouterLink v-if="todo.button.url.startsWith('/')" :to="todo.button.url" class="btn btn-sm">{{ todo.button.label }}</RouterLink>
        <a v-else :href="todo.button.url" class="btn btn-sm">{{ todo.button.label }}</a>
      </p>
      <p v-if="todo.asks_gm_role">
        <button type="button" class="btn btn-sm" :aria-describedby="`${id}-title`" :disabled="busy" @click="emit('giveGmRole')">
          Donner le rôle
        </button>
      </p>
      <p v-if="lastComment && !unfolded && !done" class="text-sm break-words">
        <i class="ph ph-chat-circle" aria-hidden="true"></i>
        <strong> {{ logAuthor(lastComment) }}</strong> : {{ lastComment.detail }}
      </p>

      <div v-if="todo.steps.length && (!done || unfolded)">
        <p class="text-sm font-bold text-base-content/70">Sous-tâches : {{ ticked }} sur {{ todo.steps.length }}</p>
        <ul>
          <li v-for="step in todo.steps" :key="step.id" class="flex items-center gap-2">
            <label class="flex flex-1 items-center gap-2 py-1.5 min-w-0" :class="{ 'cursor-pointer': !done }">
              <input
                type="checkbox"
                class="checkbox checkbox-sm"
                :checked="step.done"
                :disabled="done"
                @change="tick(step.id, $event)"
              />
              <span class="break-words min-w-0" :class="{ 'line-through text-base-content/70': step.done }">{{ step.label }}</span>
            </label>
            <button
              v-if="unfolded && !done"
              type="button"
              class="btn btn-ghost btn-sm btn-square"
              :aria-label="`Retirer la sous-tâche ${step.label}`"
              title="Retirer"
              :disabled="busy"
              @click="emit('removeStep', step.id)"
            >
              <i class="ph ph-x" aria-hidden="true"></i>
            </button>
          </li>
        </ul>
      </div>
      <form v-if="unfolded && !done && todo.steps.length < STEPS_MAX" class="flex gap-2" @submit.prevent="sendStep">
        <input v-model="newStep" class="input input-sm flex-1" :maxlength="STEP_MAX" aria-label="Nouvelle sous-tâche" placeholder="Nouvelle sous-tâche" />
        <button type="submit" class="btn btn-sm" :disabled="busy">Ajouter</button>
      </form>

      <div data-tour="todo-actions" class="flex flex-wrap items-center gap-2">
        <span v-if="!done" class="flex items-center gap-2 mr-auto text-sm">
          <img v-if="todo.assignee" :src="todo.assignee.avatar" alt="" class="w-7 h-7 rounded-full" />
          <i v-else class="ph ph-user-circle-dashed text-2xl" aria-hidden="true"></i>
          {{ todo.assignee ? nameOf(todo.assignee) : "Personne" }}
        </span>
        <button
          type="button"
          class="btn btn-sm btn-ghost"
          :class="{ 'ml-auto': done }"
          :aria-expanded="unfolded"
          :aria-label="`Détails de ${todo.title}`"
          @click="unfolded = !unfolded"
        >
          Détails <i class="ph" :class="unfolded ? 'ph-caret-up' : 'ph-caret-down'" aria-hidden="true"></i>
        </button>
        <button v-if="!unfolded && !done" type="button" class="btn btn-sm btn-ghost" @click="writeComment">
          Commenter<template v-if="comments.length"> ({{ comments.length }})</template>
        </button>
        <button v-if="unfolded && !done" type="button" class="btn btn-sm btn-ghost" @click="emit('edit')">Modifier</button>
        <template v-if="!done">
          <button v-if="mine" type="button" class="btn btn-sm" :disabled="busy" @click="emit('release')">Rendre</button>
          <button v-else type="button" class="btn btn-sm" :class="{ 'btn-primary': !todo.assignee }" :disabled="busy" @click="emit('take')">
            {{ todo.assignee ? "Reprendre" : "Je prends" }}
          </button>
          <button type="button" class="btn btn-sm" :class="{ 'btn-primary': mine }" :disabled="busy" @click="emit('finish')">Terminé</button>
        </template>
        <button v-else type="button" class="btn btn-sm" :disabled="busy" @click="emit('reopen')">Rouvrir</button>
      </div>

      <div v-if="unfolded" class="border-t border-base-content/20 pt-3 space-y-3">
        <ol class="space-y-1 text-sm" :aria-label="`Journal de ${todo.title}`">
          <li v-for="entry in todo.log" :key="entry.id" class="break-words">
            <strong>{{ logAuthor(entry) }}</strong> {{ logText(entry) }}
            <span class="text-base-content/70 whitespace-nowrap">· {{ when(entry.created_at) }}</span>
          </li>
        </ol>
        <form class="flex gap-2" @submit.prevent="sendComment">
          <input
            ref="commentField"
            v-model="comment"
            class="input input-sm flex-1"
            :maxlength="COMMENT_MAX"
            aria-label="Commentaire, visible par les admins"
            placeholder="Commentaire pour les admins"
          />
          <button type="submit" class="btn btn-sm" :disabled="busy">Commenter</button>
        </form>
      </div>
    </div>
  </article>
</template>

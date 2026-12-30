<script setup lang="ts">
/**
 * An admin task: where it comes from, its deadline, its subtasks and who has
 * it; « Sous-tâche » opens the field adding one, folded or not, and each
 * subtask of an open task is reworded (the pencil) or removed in place;
 * unfolded, its log and comments. A project's task says which of its project's
 * tasks it still waits on (not posted nor recalled meanwhile). It only says what the admin asks for: the page writes.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useId } from "vue";

import CloseButton from "@shared/components/CloseButton.vue";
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
  TODO_DONE,
  titlesText,
  type Todo,
} from "../../admin/todos";
import { SEVERITY_LABELS } from "../../admin/infractions";
import UserAvatar from "@shared/components/UserAvatar.vue";
import DetailsToggle from "@shared/components/DetailsToggle.vue";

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
  /** `sent` closes the field, once saved. */
  renameStep: [stepId: number, label: string, sent: () => void];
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
// The tasks of its project it still waits on: neither posted nor recalled meanwhile.
const waiting = computed(() => titlesText(props.todo.after.filter((other) => !other.done).map((other) => other.title)));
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

const menu = ref<HTMLDetailsElement | null>(null);
/** Closes the « ⋯ » menu, then does what its entry asks. */
function pick(action: () => void): void {
  if (menu.value) menu.value.open = false;
  action();
}
function closeMenuOutside(event: PointerEvent): void {
  if (menu.value?.open && !menu.value.contains(event.target as Node)) menu.value.open = false;
}
function closeMenu(): void {
  if (!menu.value?.open) return;
  menu.value.open = false;
  menu.value.querySelector("summary")?.focus();
}
onMounted(() => document.addEventListener("pointerdown", closeMenuOutside));
onBeforeUnmount(() => document.removeEventListener("pointerdown", closeMenuOutside));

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
/** The field adding a subtask is open on the folded card. */
const adding = ref(false);
const stepField = ref<HTMLInputElement | null>(null);
const canAddStep = computed(() => !done.value && props.todo.steps.length < STEPS_MAX);
async function writeStep(): Promise<void> {
  adding.value = true;
  await nextTick();
  stepField.value?.focus();
}
function stopAdding(): void {
  if (unfolded.value) return;
  adding.value = false;
  newStep.value = "";
}
function sendStep(): void {
  if (newStep.value.trim()) emit("addStep", newStep.value.trim(), () => (newStep.value = ""));
}
/** The subtask being reworded, and its field's text. */
const editing = ref<number | null>(null);
const wording = ref("");
const wordingField = ref<HTMLInputElement[]>([]);
async function editStep(step: Todo["steps"][number]): Promise<void> {
  editing.value = step.id;
  wording.value = step.label;
  await nextTick();
  wordingField.value[0]?.select();
}
function stopEditing(): void {
  editing.value = null;
}
function sendWording(stepId: number): void {
  const label = wording.value.trim();
  const step = props.todo.steps.find((each) => each.id === stepId);
  if (!label || label === step?.label) return stopEditing();
  emit("renameStep", stepId, label, stopEditing);
}
function tick(stepId: number, event: Event): void {
  const box = event.target as HTMLInputElement;
  const wanted = box.checked;
  emit("tick", stepId, wanted, () => (box.checked = !wanted));
}
</script>

<template>
  <article data-tour="todo-card" class="card bg-base-100 border border-base-300" :aria-labelledby="`${id}-title`">
    <div class="card-body p-4 gap-3">
      <div class="flex items-start gap-2">
        <div class="flex-1 min-w-0 space-y-1">
          <div class="flex items-center gap-2 flex-wrap">
            <h3 :id="`${id}-title`" class="font-bold text-lg leading-snug break-words" tabindex="-1" data-todo-title>{{ todo.title }}</h3>
            <span v-if="done" class="badge badge-sm" :class="TODO_DONE.badge">{{ TODO_DONE.label }}</span>
          </div>
          <p class="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-base-content/70">
            <span v-if="!done" class="flex items-center gap-1.5 text-base-content" data-todo-assignee>
              <span class="sr-only">Prise par</span>
              <UserAvatar :user="todo.assignee ?? null" size="sm" />
              {{ todo.assignee ? nameOf(todo.assignee) : "Personne" }}
            </span>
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
            <span v-if="!done && !todo.in_channel" data-todo-out>
              <i class="ph ph-eye-slash" aria-hidden="true"></i> Hors de #admin-todo
            </span>
            <span v-if="!done && todo.blocked" class="font-bold text-base-content" data-todo-waiting>
              <i class="ph ph-hourglass-medium" aria-hidden="true"></i> Après {{ waiting }}
            </span>
          </p>
        </div>
        <div v-if="!done" class="flex items-center gap-1 shrink-0">
          <button
            type="button"
            class="btn btn-sm btn-ghost btn-square"
            title="Modifier"
            aria-haspopup="dialog"
            :disabled="busy"
            @click="emit('edit')"
          >
            <i class="ph ph-pencil-simple" aria-hidden="true"></i>
            <span class="sr-only">Modifier</span>
          </button>
          <details v-if="todo.assignee" ref="menu" class="dropdown dropdown-end" @keydown.esc="closeMenu">
            <summary class="btn btn-sm btn-ghost btn-square" title="Autres actions" aria-label="Autres actions">
              <i class="ph ph-dots-three-outline" aria-hidden="true"></i>
            </summary>
            <ul class="dropdown-content menu menu-sm bg-base-100 rounded-box shadow-lg border border-base-300 z-20 w-52 p-2">
              <li v-if="mine">
                <button type="button" :disabled="busy" @click="pick(() => emit('release'))">
                  <i class="ph ph-arrow-u-up-left" aria-hidden="true"></i> Rendre
                </button>
              </li>
              <li v-else>
                <button type="button" :disabled="busy" @click="pick(() => emit('take'))">
                  <i class="ph ph-hand-grabbing" aria-hidden="true"></i> Reprendre
                </button>
              </li>
            </ul>
          </details>
        </div>
      </div>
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
      <p v-if="todo.sanction_url">
        <RouterLink :to="todo.sanction_url" class="btn btn-sm" :aria-describedby="`${id}-title`">Sanctionner</RouterLink>
      </p>
      <p v-if="todo.infractions.length && (!done || unfolded)" class="text-sm">
        {{ todo.infractions.length > 1 ? "Infractions enregistrées" : "Infraction enregistrée" }} :
        <template v-for="(infraction, index) in todo.infractions" :key="infraction.id">
          <template v-if="index"> · </template>
          <RouterLink :to="`/admin/infractions/${infraction.id}/edit`" class="link inline-block py-1">{{
            SEVERITY_LABELS[infraction.severity]
          }}</RouterLink>
        </template>
      </p>
      <p v-if="lastComment && !unfolded && !done" class="text-sm break-words">
        <i class="ph ph-chat-circle" aria-hidden="true"></i>
        <strong> {{ logAuthor(lastComment) }}</strong> : {{ lastComment.detail }}
      </p>

      <section v-if="(todo.steps.length || ((unfolded || adding) && !done)) && (!done || unfolded)" :aria-labelledby="`${id}-steps`">
        <h4 :id="`${id}-steps`" class="text-sm font-bold">Sous-tâches<template v-if="todo.steps.length"> : {{ ticked }} sur {{ todo.steps.length }}</template></h4>
        <ul v-if="todo.steps.length">
          <li v-for="step in todo.steps" :key="step.id" class="flex items-center gap-2">
            <form v-if="editing === step.id" class="flex flex-1 items-center gap-2 min-w-0" @submit.prevent="sendWording(step.id)">
              <input
                ref="wordingField"
                v-model="wording"
                class="input input-sm flex-1 min-w-0"
                :maxlength="STEP_MAX"
                :aria-label="`Nouveau libellé de la sous-tâche ${step.label}`"
                @keydown.esc.stop="stopEditing"
              />
              <button type="submit" class="btn btn-sm" :disabled="busy">Enregistrer</button>
              <button type="button" class="btn btn-sm btn-ghost" @click="stopEditing">Annuler</button>
            </form>
            <label v-else class="flex flex-1 items-center gap-2 py-1.5 min-w-0" :class="{ 'cursor-pointer': !done }">
              <input
                type="checkbox"
                class="checkbox checkbox-sm"
                :checked="step.done"
                :disabled="done"
                @change="tick(step.id, $event)"
              />
              <span class="break-words min-w-0" :class="{ 'line-through text-base-content/70': step.done }">{{ step.label }}</span>
            </label>
            <template v-if="!done && editing !== step.id">
              <button
                type="button"
                class="btn btn-xs btn-ghost btn-square"
                :aria-label="`Modifier la sous-tâche ${step.label}`"
                :title="`Modifier la sous-tâche ${step.label}`"
                :disabled="busy"
                @click="editStep(step)"
              >
                <i class="ph ph-pencil-simple" aria-hidden="true"></i>
              </button>
              <CloseButton
                compact
                :label="`Retirer la sous-tâche ${step.label}`"
                :disabled="busy"
                @click="emit('removeStep', step.id)"
              />
            </template>
          </li>
        </ul>
        <form v-if="(unfolded || adding) && canAddStep" class="flex gap-2 mt-1" @submit.prevent="sendStep">
          <input
            ref="stepField"
            v-model="newStep"
            class="input input-sm flex-1"
            :maxlength="STEP_MAX"
            aria-label="Nouvelle sous-tâche"
            placeholder="Nouvelle sous-tâche"
            @keydown.esc.stop="stopAdding"
          />
          <button type="submit" class="btn btn-sm" :disabled="busy">Ajouter</button>
        </form>
      </section>

      <div data-tour="todo-actions" class="flex flex-wrap items-center gap-2 border-t border-base-300 pt-3">
        <DetailsToggle v-model="unfolded" :controls="`${id}-details`" :count="todo.log.length" />
        <span class="flex flex-wrap items-center gap-2 ml-auto">
          <template v-if="!done">
            <button v-if="!unfolded && !adding && canAddStep" type="button" class="btn btn-sm btn-ghost" @click="writeStep">
              <i class="ph ph-plus" aria-hidden="true"></i> Sous-tâche
            </button>
            <button v-if="!unfolded" type="button" class="btn btn-sm btn-ghost" @click="writeComment">
              Commenter<template v-if="comments.length"> ({{ comments.length }})</template>
            </button>
            <template v-if="todo.assignee">
              <button type="button" class="btn btn-sm btn-primary" :disabled="busy" @click="emit('finish')">Terminer</button>
            </template>
            <template v-else>
              <button type="button" class="btn btn-sm btn-ghost" :disabled="busy" @click="emit('finish')">Terminer</button>
              <button type="button" class="btn btn-sm btn-primary" :disabled="busy" @click="emit('take')">Prendre</button>
            </template>
          </template>
          <button v-else type="button" class="btn btn-sm btn-primary" :disabled="busy" @click="emit('reopen')">Rouvrir</button>
        </span>
      </div>

      <div v-if="unfolded" :id="`${id}-details`" class="border-t border-base-300 pt-3 space-y-3">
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

<script setup lang="ts">
/**
 * An admin project, what makes one act first: its type, status and person in
 * charge, with its post's link, « Modifier », « Ça m'intéresse » and a « ⋯ »
 * menu for its rarer changes (« Mettre en attente » or « Reprendre »,
 * « Terminer », « Abandonner ») as icons; what it waits for while
 * « En attente », whether its post is idle, its validated frame; its tasks to do
 * (its steps, tasks of the todo) beside its request for the admins' opinion
 * (answered in place), each section adding from its « + »; under them, its
 * timeline of deadlines, the finished tasks among them; then, folded, who
 * follows it, its idle period, its last message and its log, which keeps the
 * news shared, by « Informer », the card's main action (« Rouvrir » once it
 * ended).
 */
import { computed, onBeforeUnmount, onMounted, ref } from "vue";

import { formatDate } from "@shared/format";

import {
  idleText,
  isClosed,
  logAuthor,
  logText,
  parisToday,
  type Project,
  type ProjectAnswerChoice,
  type ProjectValidation,
  frameOf,
  STATUS_BADGES,
  STATUSES,
} from "../../admin/projects";
import ProjectTasksSection from "./ProjectTasksSection.vue";
import ProjectTimeline from "./ProjectTimeline.vue";
import ProjectValidationSection from "./ProjectValidationSection.vue";
import DetailsToggle from "@shared/components/DetailsToggle.vue";
import UserAvatar from "@shared/components/UserAvatar.vue";

const props = defineProps<{ project: Project; me: string; busy: boolean }>();
const emit = defineEmits<{
  edit: [];
  interest: [interested: boolean];
  finish: [];
  drop: [];
  reopen: [];
  askValidation: [];
  answerValidation: [validation: ProjectValidation, choice: ProjectAnswerChoice, comment: string | null];
  inform: [];
  hold: [];
  resume: [];
  closeValidation: [validation: ProjectValidation];
  concludeValidation: [validation: ProjectValidation];
  addTask: [title: string, dueOn: string | null, moveDeadline: boolean, sent: () => void];
}>();

const closed = computed(() => isClosed(props.project));
const following = computed(() => props.project.interested.some((person) => person.id === props.me));
const people = computed(
  () =>
    new Map(
      [props.project.lead, props.project.created_by, ...props.project.interested, ...props.project.log.map((e) => e.user)]
        .filter((person) => person !== null)
        .map((person) => [person.id, person.name]),
    ),
);
const titleId = computed(() => `project-${props.project.id}-title`);
const idle = computed(() => idleText(props.project));
const today = parisToday();
const frame = computed(() => frameOf(props.project));

const unfolded = ref(false);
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
</script>

<template>
  <article data-tour="project-card" class="card bg-base-100 border border-base-300" :aria-labelledby="titleId">
    <div class="card-body gap-3 p-4">
      <div class="flex items-start justify-between gap-2 flex-wrap">
        <div class="space-y-1 min-w-0">
          <div class="flex items-center gap-2 flex-wrap">
            <h3 :id="titleId" class="text-lg font-bold" tabindex="-1" data-project-title>{{ project.title }}</h3>
            <span class="badge badge-sm badge-outline">{{ project.kind.name }}</span>
            <span class="badge badge-sm" :class="STATUS_BADGES[project.status]">{{ STATUSES[project.status] }}</span>
          </div>
          <p class="flex items-center gap-1.5 text-sm text-base-content/70" data-project-lead>
            <UserAvatar :user="project.lead ?? null" size="sm" />
            <span>Porté par <span class="text-base-content">{{ project.lead?.name ?? "personne pour l'instant" }}</span></span>
          </p>
        </div>
        <div data-tour="project-actions" class="flex items-center gap-1">
          <template v-if="!closed">
            <button
              type="button"
              class="btn btn-sm btn-ghost btn-square aria-pressed:bg-transparent aria-pressed:border-transparent aria-pressed:shadow-none"
              :title="following ? 'Vous suivez ce projet' : 'Ça m\'intéresse'"
              :aria-pressed="following"
              :disabled="busy"
              @click="emit('interest', !following)"
            >
              <i class="ph-star" :class="following ? 'ph-fill text-primary' : 'ph'" aria-hidden="true"></i>
              <span class="sr-only">Ça m'intéresse</span>
            </button>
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
          </template>
          <a
            v-if="project.post_url"
            :href="project.post_url"
            class="btn btn-sm btn-ghost btn-square"
            title="Voir le post"
            target="_blank"
            rel="noopener"
          >
            <i class="ph ph-chats-circle" aria-hidden="true"></i>
            <span class="sr-only">Voir le post (nouvel onglet)</span>
          </a>
          <details v-if="!closed" ref="menu" class="dropdown dropdown-end" @keydown.esc="closeMenu">
            <summary class="btn btn-sm btn-ghost btn-square" title="Autres actions" aria-label="Autres actions">
              <i class="ph ph-dots-three-outline" aria-hidden="true"></i>
            </summary>
            <ul class="dropdown-content menu menu-sm bg-base-100 rounded-box shadow-lg border border-base-300 z-20 w-52 p-2">
              <li v-if="project.status === 'paused'">
                <button type="button" aria-haspopup="dialog" :disabled="busy" @click="pick(() => emit('resume'))">
                  <i class="ph ph-play" aria-hidden="true"></i> Reprendre
                </button>
              </li>
              <li v-else>
                <button type="button" aria-haspopup="dialog" :disabled="busy" @click="pick(() => emit('hold'))">
                  <i class="ph ph-hourglass-medium" aria-hidden="true"></i> Mettre en attente
                </button>
              </li>
              <li>
                <button type="button" aria-haspopup="dialog" :disabled="busy" @click="pick(() => emit('finish'))">
                  <i class="ph ph-check-circle" aria-hidden="true"></i> Terminer
                </button>
              </li>
              <li class="border-t border-base-300 mt-1 pt-1">
                <button
                  type="button"
                  class="text-error-accent"
                  aria-haspopup="dialog"
                  :disabled="busy"
                  @click="pick(() => emit('drop'))"
                >
                  <i class="ph ph-prohibit" aria-hidden="true"></i> Abandonner
                </button>
              </li>
            </ul>
          </details>
        </div>
      </div>
      <dl
        v-if="(project.waiting_for && !closed) || (closed && project.ended_at) || project.end_note"
        class="grid gap-x-4 gap-y-1 sm:grid-cols-[auto_1fr] text-sm"
      >
        <template v-if="project.waiting_for && !closed">
          <dt class="text-base-content/70">En attente de</dt>
          <dd data-project-waiting>{{ project.waiting_for }}</dd>
        </template>
        <template v-if="closed && project.ended_at">
          <dt class="text-base-content/70">{{ STATUSES[project.status] }} le</dt>
          <dd>{{ formatDate(project.ended_at, "long") }}</dd>
        </template>
        <template v-if="project.end_note">
          <dt class="text-base-content/70">{{ project.status === "dropped" ? "Raison" : "Bilan" }}</dt>
          <dd>{{ project.end_note }}</dd>
        </template>
      </dl>
      <p v-if="idle" class="text-sm font-bold text-error-accent">
        <i class="ph ph-moon" aria-hidden="true"></i> {{ idle }}
      </p>
      <section
        v-if="frame"
        :aria-labelledby="`${titleId}-frame`"
        class="rounded-box border border-base-300 border-l-4 border-l-success p-3 text-sm space-y-1"
        data-project-frame
      >
        <h4 :id="`${titleId}-frame`" class="font-bold">
          <i class="ph ph-seal-check text-success-accent" aria-hidden="true"></i> Cadre validé
          <span class="font-normal text-base-content/70">le {{ formatDate(frame.closed_at ?? "", "long") }}</span>
        </h4>
        <p class="whitespace-pre-line">{{ frame.recap }}</p>
        <p v-if="frame.conclusion"><span class="font-bold">Conclusion :</span> {{ frame.conclusion }}</p>
      </section>
      <div class="grid gap-x-6 gap-y-4 md:grid-cols-2">
        <ProjectTasksSection
          data-tour="project-tasks"
          :project="project"
          :busy="busy"
          :today="today"
          :heading-id="`${titleId}-tasks`"
          @add="(title, dueOn, move, sent) => emit('addTask', title, dueOn, move, sent)"
        />
        <ProjectValidationSection
          data-tour="project-validation"
          :project="project"
          :me="me"
          :busy="busy"
          :heading-id="`${titleId}-validation`"
          @ask="emit('askValidation')"
          @answer="(validation, choice, comment) => emit('answerValidation', validation, choice, comment)"
          @close="(validation) => emit('closeValidation', validation)"
          @conclude="(validation) => emit('concludeValidation', validation)"
        />
      </div>
      <ProjectTimeline data-tour="project-timeline" :project="project" :today="today" :heading-id="`${titleId}-timeline`" />
      <div class="flex items-center gap-2 flex-wrap border-t border-base-300 pt-3">
        <DetailsToggle v-model="unfolded" :controls="`${titleId}-details`" :count="project.log.length" />
        <button
          v-if="!closed"
          data-tour="project-progress"
          type="button"
          class="btn btn-sm btn-primary gap-1 ms-auto"
          aria-haspopup="dialog"
          :disabled="busy"
          @click="emit('inform')"
        >
          <i class="ph ph-megaphone" aria-hidden="true"></i> Informer
        </button>
        <button v-else type="button" class="btn btn-sm btn-primary gap-1 ms-auto" :disabled="busy" @click="emit('reopen')">
          <i class="ph ph-arrow-counter-clockwise" aria-hidden="true"></i> Rouvrir
        </button>
      </div>
      <div v-if="unfolded" :id="`${titleId}-details`" class="border-t border-base-300 pt-3 text-sm" data-project-details>
          <dl class="grid gap-x-4 gap-y-1 sm:grid-cols-[auto_1fr]">
            <template v-if="project.interested.length">
              <dt class="text-base-content/70">Intéressé·es</dt>
              <dd>{{ project.interested.map((person) => person.name).join(", ") }}</dd>
            </template>
            <template v-if="!closed">
              <dt class="text-base-content/70">En sommeil après</dt>
              <dd>{{ project.idle_days }} jours sans message</dd>
            </template>
            <template v-if="!closed && project.last_message_at">
              <dt class="text-base-content/70">Dernier message</dt>
              <dd>{{ formatDate(project.last_message_at, "long") }}</dd>
            </template>
          </dl>
          <ol class="mt-2 space-y-1" aria-label="Journal">
            <li v-for="entry in project.log" :key="entry.id">
              <span class="text-base-content/70">{{ formatDate(entry.created_at, "short") }}</span>
              {{ logAuthor(entry) }} {{ logText(entry, people) }}
            </li>
          </ol>
      </div>
    </div>
  </article>
</template>

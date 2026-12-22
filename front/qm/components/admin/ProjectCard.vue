<script setup lang="ts">
/**
 * An admin project, what makes one act first: its type, status, person in
 * charge and deadline (its last milestone's day), what it waits for while « En
 * attente », whether its post is idle, its validated frame, its request for the
 * admins' opinion (answered in place), its milestones (checked in place), its
 * linked tasks of the todo, its post's link and the actions it allows (among
 * them « Informer » and « Mettre en attente » or « Reprendre », posted by the
 * bot); then, folded, who follows it, its idle period, its last message and its
 * log, which keeps the news shared.
 */
import { computed } from "vue";

import { formatDate, toParisInput } from "@shared/format";

import {
  idleText,
  isClosed,
  isLate,
  logAuthor,
  logText,
  type Project,
  type ProjectAnswerChoice,
  type ProjectMilestone,
  type ProjectValidation,
  frameOf,
  STATUS_BADGES,
  STATUSES,
} from "../../admin/projects";
import ProjectTasksSection from "./ProjectTasksSection.vue";
import ProjectValidationSection from "./ProjectValidationSection.vue";

const props = defineProps<{ project: Project; me: string; busy: boolean }>();
const emit = defineEmits<{
  edit: [];
  interest: [interested: boolean];
  finish: [];
  drop: [];
  reopen: [];
  addMilestone: [];
  editMilestone: [milestone: ProjectMilestone];
  checkMilestone: [milestone: ProjectMilestone, done: boolean];
  removeMilestone: [milestone: ProjectMilestone];
  askValidation: [];
  answerValidation: [validation: ProjectValidation, choice: ProjectAnswerChoice, comment: string | null];
  inform: [];
  hold: [];
  resume: [];
  closeValidation: [validation: ProjectValidation];
  concludeValidation: [validation: ProjectValidation];
  addTask: [title: string, sent: () => void];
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
const today = toParisInput(new Date().toISOString()).slice(0, 10);
const doneCount = computed(() => props.project.milestones.filter((m) => m.done_at).length);
const frame = computed(() => frameOf(props.project));
</script>

<template>
  <article data-tour="project-card" class="card bg-base-100 border border-base-300" :aria-labelledby="titleId">
    <div class="card-body gap-2 p-4">
      <div class="flex items-start justify-between gap-2 flex-wrap">
        <h3 :id="titleId" class="text-lg font-bold" tabindex="-1" data-project-title>{{ project.title }}</h3>
        <div class="flex gap-1 flex-wrap">
          <span class="badge badge-sm badge-outline">{{ project.kind.name }}</span>
          <span class="badge badge-sm" :class="STATUS_BADGES[project.status]">{{ STATUSES[project.status] }}</span>
        </div>
      </div>
      <dl class="grid gap-x-4 gap-y-1 sm:grid-cols-[auto_1fr] text-sm">
        <dt class="text-base-content/70">Porté par</dt>
        <dd>{{ project.lead?.name ?? "Personne pour l'instant" }}</dd>
        <template v-if="project.waiting_for && !closed">
          <dt class="text-base-content/70">En attente de</dt>
          <dd data-project-waiting>{{ project.waiting_for }}</dd>
        </template>
        <template v-if="project.due_on">
          <dt class="text-base-content/70">Échéance</dt>
          <dd>{{ formatDate(project.due_on, "long") }}</dd>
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
      <section data-tour="project-milestones" :aria-labelledby="`${titleId}-milestones`" class="space-y-1">
        <h4 :id="`${titleId}-milestones`" class="font-bold text-sm">
          Jalons
          <span v-if="project.milestones.length" class="font-normal text-base-content/70">
            ({{ doneCount }} sur {{ project.milestones.length }})
          </span>
        </h4>
        <ul v-if="project.milestones.length" class="space-y-1 text-sm">
          <li v-for="milestone in project.milestones" :key="milestone.id" class="flex items-center gap-2 flex-wrap">
            <label class="flex items-center gap-2 cursor-pointer grow">
              <input
                type="checkbox"
                class="checkbox checkbox-sm"
                :checked="Boolean(milestone.done_at)"
                :disabled="busy || closed"
                @change="emit('checkMilestone', milestone, ($event.target as HTMLInputElement).checked)"
              />
              <span :class="{ 'line-through text-base-content/70': milestone.done_at }">{{ milestone.title }}</span>
              <span :class="isLate(milestone, today) ? 'text-error-accent font-bold' : 'text-base-content/70'">
                {{ formatDate(milestone.due_on, "short") }}{{ isLate(milestone, today) ? ", dépassé" : "" }}
              </span>
              <span v-if="milestone.lead" class="text-base-content/70">· {{ milestone.lead.name }}</span>
            </label>
            <template v-if="!closed">
              <button
                type="button"
                class="btn btn-xs btn-ghost"
                aria-haspopup="dialog"
                :aria-label="`Modifier le jalon ${milestone.title}`"
                :disabled="busy"
                @click="emit('editMilestone', milestone)"
              >
                <i class="ph ph-pencil-simple" aria-hidden="true"></i>
              </button>
              <button
                type="button"
                class="btn btn-xs btn-ghost"
                :aria-label="`Retirer le jalon ${milestone.title}`"
                :disabled="busy"
                @click="emit('removeMilestone', milestone)"
              >
                <i class="ph ph-trash" aria-hidden="true"></i>
              </button>
            </template>
          </li>
        </ul>
        <p v-else class="text-sm text-base-content/70">Aucun jalon.</p>
        <button
          v-if="!closed"
          type="button"
          class="btn btn-xs gap-1"
          aria-haspopup="dialog"
          :disabled="busy"
          @click="emit('addMilestone')"
        >
          <i class="ph ph-flag" aria-hidden="true"></i> Nouveau jalon
        </button>
      </section>
      <ProjectTasksSection
        data-tour="project-tasks"
        :project="project"
        :busy="busy"
        :heading-id="`${titleId}-tasks`"
        @add="(title, sent) => emit('addTask', title, sent)"
      />
      <div data-tour="project-actions" class="flex gap-2 flex-wrap">
        <a v-if="project.post_url" :href="project.post_url" class="btn btn-sm gap-1" target="_blank" rel="noopener">
          <i class="ph ph-chats-circle" aria-hidden="true"></i> Voir le post
        </a>
        <template v-if="!closed">
          <button type="button" class="btn btn-sm gap-1" aria-haspopup="dialog" :disabled="busy" @click="emit('edit')">
            <i class="ph ph-pencil-simple" aria-hidden="true"></i> Modifier
          </button>
          <button
            type="button"
            class="btn btn-sm gap-1"
            :aria-pressed="following"
            :disabled="busy"
            @click="emit('interest', !following)"
          >
            <i class="ph" :class="following ? 'ph-star-fill' : 'ph-star'" aria-hidden="true"></i> Ça m'intéresse
          </button>
          <div data-tour="project-progress" class="flex gap-2 flex-wrap">
            <button type="button" class="btn btn-sm gap-1" aria-haspopup="dialog" :disabled="busy" @click="emit('inform')">
              <i class="ph ph-megaphone" aria-hidden="true"></i> Informer
            </button>
            <button
              v-if="project.status === 'paused'"
              type="button"
              class="btn btn-sm gap-1"
              aria-haspopup="dialog"
              :disabled="busy"
              @click="emit('resume')"
            >
              <i class="ph ph-play" aria-hidden="true"></i> Reprendre
            </button>
            <button v-else type="button" class="btn btn-sm gap-1" aria-haspopup="dialog" :disabled="busy" @click="emit('hold')">
              <i class="ph ph-hourglass-medium" aria-hidden="true"></i> Mettre en attente
            </button>
          </div>
          <button type="button" class="btn btn-sm gap-1" aria-haspopup="dialog" :disabled="busy" @click="emit('finish')">
            <i class="ph ph-check-circle" aria-hidden="true"></i> Terminer
          </button>
          <button type="button" class="btn btn-sm btn-ghost gap-1" aria-haspopup="dialog" :disabled="busy" @click="emit('drop')">
            <i class="ph ph-prohibit" aria-hidden="true"></i> Abandonner
          </button>
        </template>
        <button v-else type="button" class="btn btn-sm gap-1" :disabled="busy" @click="emit('reopen')">
          <i class="ph ph-arrow-counter-clockwise" aria-hidden="true"></i> Rouvrir
        </button>
      </div>
      <details class="text-sm">
        <summary class="cursor-pointer">Détails et journal ({{ project.log.length }})</summary>
        <dl class="mt-2 grid gap-x-4 gap-y-1 sm:grid-cols-[auto_1fr]">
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
      </details>
    </div>
  </article>
</template>

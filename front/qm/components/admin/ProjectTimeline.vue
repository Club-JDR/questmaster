<script setup lang="ts">
/**
 * A project's timeline, under its card's columns: its dated tasks on their day,
 * those without one on the day they were finished, or right after the last
 * task they still wait on (a dashed dot, « après … » in its tooltip and for
 * screen readers; no arrows between branches), today while it is open and its
 * deadline last. The line is drawn up to today; a finished task is filled and
 * ticked, a late one in red. Past its width it scrolls sideways (focusable,
 * so the keyboard scrolls it too).
 */
import { computed } from "vue";

import { formatDate } from "@shared/format";

import { type Project, timeline, type TimelinePoint } from "../../admin/projects";

const props = defineProps<{ project: Project; headingId: string; today: string }>();

const points = computed(() => timeline(props.project, props.today));
const past = (point: TimelinePoint | undefined) => point !== undefined && point.day <= props.today;
const STATES: Record<TimelinePoint["kind"], string> = {
  done: "faite",
  late: "dépassée",
  todo: "à faire",
  after: "à faire",
  today: "",
  deadline: "",
};
const DOTS: Record<TimelinePoint["kind"], string> = {
  done: "w-5 h-5 rounded-full bg-primary border-2 border-primary text-primary-content",
  late: "w-5 h-5 rounded-full bg-base-100 border-2 border-error",
  todo: "w-5 h-5 rounded-full bg-base-100 border-2 border-base-300",
  after: "w-5 h-5 rounded-full bg-base-100 border-2 border-dashed border-base-content/70",
  today: "w-1 h-6 rounded bg-primary",
  deadline: "w-5 h-5 rounded-full bg-base-content text-base-100",
};
const deadlineLeft = computed(() => {
  if (!props.project.due_on) return null;
  const days = Math.round((Date.parse(props.project.due_on) - Date.parse(props.today)) / 86_400_000);
  if (days > 1) return `échéance dans ${days} jours`;
  if (days === 1) return "échéance demain";
  if (days === 0) return "échéance aujourd'hui";
  return "échéance dépassée";
});
const summary = computed(() => {
  const tasks = props.project.tasks;
  const dated = tasks.filter((task) => task.due_on);
  const parts = dated.length ? [`${dated.filter((task) => task.done_at).length} faites sur ${dated.length} datées`] : [];
  if (deadlineLeft.value) parts.push(deadlineLeft.value);
  return parts.join(" · ");
});
</script>

<template>
  <section v-if="points.length" :aria-labelledby="headingId" class="space-y-2 border-t border-base-300 pt-3">
    <div class="flex items-baseline justify-between gap-2 flex-wrap">
      <h4 :id="headingId" class="font-bold text-sm">Échéances</h4>
      <span class="text-sm text-base-content/70">{{ summary }}</span>
    </div>
    <div class="overflow-x-auto pb-1" tabindex="0" :aria-labelledby="headingId">
      <ol class="flex">
        <li
          v-for="(point, index) in points"
          :key="point.key"
          class="flex-1 basis-26 shrink-0 flex flex-col items-center text-center gap-1"
          :data-timeline="point.kind"
        >
          <span
            class="text-xs"
            :class="{
              'text-error-accent font-bold': point.kind === 'late',
              'text-primary font-bold': point.kind === 'today',
              'text-base-content/70': point.kind !== 'late' && point.kind !== 'today',
            }"
          >
            {{ formatDate(point.day, "short") }}
          </span>
          <span class="relative w-full h-6 flex items-center justify-center" aria-hidden="true">
            <span
              v-if="index > 0"
              class="absolute left-0 w-1/2 top-2.75 h-0.5"
              :class="past(point) ? 'bg-primary' : 'bg-base-300'"
            ></span>
            <span
              v-if="index < points.length - 1"
              class="absolute right-0 w-1/2 top-2.75 h-0.5"
              :class="past(points[index + 1]) ? 'bg-primary' : 'bg-base-300'"
            ></span>
            <span class="relative inline-flex items-center justify-center" :class="DOTS[point.kind]">
              <i v-if="point.kind === 'done'" class="ph-bold ph-check text-xs"></i>
              <i v-else-if="point.kind === 'deadline'" class="ph-fill ph-flag text-xs"></i>
            </span>
          </span>
          <span
            class="text-sm leading-snug px-1 line-clamp-2"
            :class="{
              'text-base-content/70 line-through': point.kind === 'done',
              'text-error-accent font-bold': point.kind === 'late',
              'text-primary font-bold': point.kind === 'today',
              'font-bold': point.kind === 'deadline',
            }"
            :title="point.note ? `${point.title} (${point.note})` : point.title"
          >
            {{ point.title }}
          </span>
          <span v-if="STATES[point.kind]" class="sr-only">, {{ STATES[point.kind] }}</span>
          <span v-if="point.note" class="sr-only">, {{ point.note }}</span>
          <img
            v-if="point.who"
            :src="point.who.avatar"
            alt=""
            class="w-5 h-5 rounded-full"
            :title="point.who.name"
          />
          <span v-if="point.who" class="sr-only">, {{ point.who.name }}</span>
        </li>
      </ol>
    </div>
  </section>
</template>

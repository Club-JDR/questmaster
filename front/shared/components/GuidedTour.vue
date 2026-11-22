<script setup lang="ts">
/**
 * A guided tour of a page: a panel that walks through steps, each one
 * spotlighting the element it describes (`data-tour="<target>"`).
 *
 * It plays by itself, each step staying long enough to be read (the longer the
 * text, the longer the step), with a progress bar and a pause button (WCAG
 * 2.2.2); under "reduce motion" it starts paused. Nothing is blocked: the page
 * stays usable behind the dimmed backdrop, Escape or "Fermer" ends the tour,
 * and focus goes back where it came from.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";

import type { TourStep } from "../tour";

const props = withDefaults(defineProps<{ steps: TourStep[]; autoplay?: boolean }>(), {
  autoplay: true,
});
const emit = defineEmits<{ close: [] }>();

/** Reading time: a floor for short steps, a ceiling so the tour keeps moving. */
const MIN_STEP_MS = 5_000;
const MAX_STEP_MS = 15_000;
const MS_PER_CHARACTER = 50;
/** How often the spotlight follows its element (late content, layout shifts). */
const FOLLOW_MS = 300;

const panel = ref<HTMLElement | null>(null);
const active = ref<TourStep[]>([]);
const index = ref(0);
const rect = ref<DOMRect | null>(null);
const playing = ref(false);
let timer: number | undefined;
let follower: number | undefined;
let returnFocus: HTMLElement | null = null;

const current = computed(() => active.value[index.value]);
const isLast = computed(() => index.value === active.value.length - 1);
const stepMs = computed(() => {
  const step = current.value;
  if (!step) return MIN_STEP_MS;
  const length = [step.title, step.text, step.note, step.warning].join(" ").length;
  return Math.min(MAX_STEP_MS, Math.max(MIN_STEP_MS, length * MS_PER_CHARACTER));
});
/** Keep the panel off the element it describes: at the top when that element is low. */
const panelAtTop = computed(
  () => !!rect.value && rect.value.top + rect.value.height / 2 > window.innerHeight / 2,
);
const announcement = computed(() =>
  current.value
    ? `Étape ${index.value + 1} sur ${active.value.length} : ${current.value.title}. ${current.value.text}`
    : "",
);

function reduceMotion(): boolean {
  return (
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

function isShown(element: Element): boolean {
  return element.getClientRects().length > 0 && getComputedStyle(element).visibility !== "hidden";
}

function findShown(name: string | undefined): HTMLElement | null {
  if (!name) return null;
  const candidates = document.querySelectorAll<HTMLElement>(`[data-tour="${name}"]`);
  return [...candidates].find(isShown) ?? null;
}

/** The element a step points at: its target if shown, else its fallback. */
function resolve(step: TourStep | undefined): HTMLElement | null {
  if (!step) return null;
  return findShown(step.target) ?? findShown(step.fallback);
}

function locate(): void {
  const element = resolve(current.value);
  const next = element ? element.getBoundingClientRect() : null;
  const previous = rect.value;
  // Polled: only a move re-renders the spotlight.
  const moved =
    !next ||
    !previous ||
    next.top !== previous.top ||
    next.left !== previous.left ||
    next.width !== previous.width ||
    next.height !== previous.height;
  if (moved) rect.value = next;
}

function show(): void {
  const element = resolve(current.value);
  element?.scrollIntoView({
    block: "center",
    behavior: reduceMotion() ? "auto" : "smooth",
  });
  locate();
}

function clearTimer(): void {
  window.clearTimeout(timer);
  timer = undefined;
}

function schedule(): void {
  clearTimer();
  if (!playing.value) return;
  timer = window.setTimeout(() => {
    if (isLast.value) {
      playing.value = false;
      return;
    }
    index.value += 1;
  }, stepMs.value);
}

/** Manual navigation stops the automatic play: the member is steering now. */
function go(delta: number): void {
  playing.value = false;
  index.value = Math.min(Math.max(index.value + delta, 0), active.value.length - 1);
}

function togglePlay(): void {
  if (playing.value) {
    playing.value = false;
    return;
  }
  // Pressing play on the last step starts again from the first.
  if (isLast.value) index.value = 0;
  playing.value = true;
}

function close(): void {
  clearTimer();
  emit("close");
}

function onKeydown(event: KeyboardEvent): void {
  // A dialog the page opened (the tour leaves the page usable) handles its own Escape.
  if (event.key !== "Escape" || document.querySelector("dialog[open]")) return;
  close();
}

watch(index, () => {
  show();
  schedule();
});
// Synchronous: the timer starts with the play state, not a tick later.
watch(playing, schedule, { flush: "sync" });

onMounted(async () => {
  returnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  // A step about a button only some members have is left out for the others.
  active.value = props.steps.filter((step) => !step.optional || resolve(step));
  if (active.value.length === 0) {
    close();
    return;
  }
  playing.value = props.autoplay && !reduceMotion() && active.value.length > 1;
  show();
  window.addEventListener("keydown", onKeydown);
  window.addEventListener("resize", locate);
  window.addEventListener("scroll", locate, { passive: true });
  follower = window.setInterval(locate, FOLLOW_MS);
  await nextTick();
  panel.value?.focus();
});

onBeforeUnmount(() => {
  clearTimer();
  window.clearInterval(follower);
  window.removeEventListener("keydown", onKeydown);
  window.removeEventListener("resize", locate);
  window.removeEventListener("scroll", locate);
  if (returnFocus?.isConnected) returnFocus.focus();
});
</script>

<template>
  <div v-if="current">
    <!-- The spotlight: a ring around the element, the rest of the page dimmed (clicks go through). -->
    <div
      v-if="rect"
      data-testid="tour-spotlight"
      class="fixed z-[55] pointer-events-none rounded-box ring-4 ring-primary shadow-[0_0_0_200vmax_rgb(0_0_0/0.45)] transition-all duration-300 motion-reduce:transition-none"
      :style="{
        top: `${rect.top - 6}px`,
        left: `${rect.left - 6}px`,
        width: `${rect.width + 12}px`,
        height: `${rect.height + 12}px`,
      }"
      aria-hidden="true"
    ></div>

    <!-- Opaque (no card or rounded-box class): a frosted surface would let the dimmed page through. -->
    <div
      ref="panel"
      role="dialog"
      aria-modal="false"
      aria-labelledby="guided-tour-title"
      aria-describedby="guided-tour-text"
      tabindex="-1"
      class="fixed z-[60] left-4 right-4 md:left-auto md:w-[26rem] rounded-2xl bg-base-100 text-base-content shadow-2xl border border-base-content/20 p-4 focus:outline-none"
      :class="panelAtTop ? 'top-20' : 'bottom-4'"
    >
      <div class="flex items-center justify-between gap-2">
        <p class="text-sm font-semibold text-base-content/70">
          <i class="ph ph-compass" aria-hidden="true"></i>
          Étape {{ index + 1 }} sur {{ active.length }}
        </p>
        <button
          type="button"
          class="btn btn-ghost btn-sm btn-square"
          aria-label="Fermer la visite"
          @click="close"
        >
          <i class="ph ph-x" aria-hidden="true"></i>
        </button>
      </div>
      <div
        v-if="active.length > 1"
        class="h-1 rounded-full bg-base-300 overflow-hidden mt-1"
        aria-hidden="true"
      >
        <div
          :key="`${index}-${playing}`"
          class="tour-progress h-full bg-primary"
          :class="{ 'tour-progress-running': playing }"
          :style="{ animationDuration: `${stepMs}ms` }"
        ></div>
      </div>

      <h2 id="guided-tour-title" class="card-title text-lg mt-3">
        {{ current.title }}
      </h2>
      <div id="guided-tour-text" class="text-sm mt-1 space-y-2">
        <p>{{ current.text }}</p>
        <p v-if="current.note" class="text-xs">
          <i class="ph ph-info text-info-accent" aria-hidden="true"></i>
          {{ current.note }}
        </p>
        <p v-if="current.warning" class="text-xs font-semibold">
          <i class="ph ph-warning text-warning-accent" aria-hidden="true"></i>
          {{ current.warning }}
        </p>
      </div>
      <p class="sr-only" aria-live="polite">{{ announcement }}</p>

      <div class="flex flex-wrap items-center justify-between gap-2 mt-4">
        <button
          v-if="active.length > 1"
          type="button"
          class="btn btn-ghost btn-sm"
          :aria-label="playing ? 'Mettre la visite en pause' : 'Reprendre la lecture automatique'"
          @click="togglePlay"
        >
          <i :class="playing ? 'ph ph-pause' : 'ph ph-play'" aria-hidden="true"></i>
          {{ playing ? "Pause" : "Lecture" }}
        </button>
        <span v-else></span>
        <div class="flex gap-2">
          <button type="button" class="btn btn-sm" :disabled="index === 0" @click="go(-1)">
            <i class="ph ph-arrow-left" aria-hidden="true"></i> Précédent
          </button>
          <button v-if="!isLast" type="button" class="btn btn-primary btn-sm" @click="go(1)">
            Suivant <i class="ph ph-arrow-right" aria-hidden="true"></i>
          </button>
          <button v-else type="button" class="btn btn-primary btn-sm" @click="close">
            Terminer
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tour-progress {
  width: 0;
}
.tour-progress-running {
  animation-name: tour-progress;
  animation-timing-function: linear;
  animation-fill-mode: forwards;
}
@keyframes tour-progress {
  to {
    width: 100%;
  }
}
@media (prefers-reduced-motion: reduce) {
  .tour-progress-running {
    animation: none;
  }
}
</style>

<script setup lang="ts">
/**
 * A page's guided tour, placed at the very top of the page:
 *
 * - the first time a member opens the page (`hint`, once per account), a
 *   banner offers the tour; "Non merci" or starting it records the answer;
 * - otherwise, a discreet "Visite guidée" button replays it, for everyone;
 * - `?visite=1` in the URL starts it (the "Aide" menu's links).
 *
 * Nothing is ever imposed: the page works behind the banner and the tour.
 * Starting it marks it « Faite » on this device, in the list of tours (`tourDone.ts`).
 * `ready` holds an automatic start until the page has the elements to show.
 */
import { computed, inject, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { PAGE_HELP } from "../pageHelp";
import type { TourStep } from "../tour";
import { markTourDone, tourKey } from "../tourDone";
import { type HintName, isHintPending, loadHints, markHintSeen } from "../composables/useHints";
import { useSession } from "../composables/useSession";
import GuidedTour from "./GuidedTour.vue";
import PageHelpLink from "./PageHelpLink.vue";

const props = withDefaults(
  defineProps<{
    steps: TourStep[];
    /** The banner: shown once per member, the first time (none: the button only). */
    hint?: HintName;
    title?: string;
    text?: string;
    ready?: boolean;
  }>(),
  { hint: undefined, title: "", text: "", ready: true },
);

/** The query parameter that starts the tour (the "Aide" menu links to it). */
const START_PARAM = "visite";

const route = useRoute();
const router = useRouter();
const { session, ready: sessionReady } = useSession();
const settled = ref(false);
const touring = ref(false);
const dismissed = ref(false);

const member = computed(() => session.status === "authenticated");
const bannerVisible = computed(
  () =>
    settled.value &&
    !touring.value &&
    !dismissed.value &&
    !!props.hint &&
    member.value &&
    isHintPending(props.hint),
);
const buttonVisible = computed(() => settled.value && !touring.value && !bannerVisible.value);

// A layout's help link (the admin shell's « Aide »): on this row, rather than in the page's header.
const pageHelp = inject(PAGE_HELP, null);
const helpHref = computed(() => pageHelp?.href.value ?? null);
if (pageHelp) pageHelp.tours.value += 1;
onUnmounted(() => {
  if (pageHelp) pageHelp.tours.value -= 1;
});

onMounted(async () => {
  await sessionReady;
  if (member.value && props.hint) await loadHints();
  settled.value = true;
});

function record(): void {
  if (props.hint && member.value) void markHintSeen(props.hint);
}

function start(): void {
  record();
  const section = route.query.onglet;
  markTourDone(tourKey(route.path, typeof section === "string" ? section : null));
  touring.value = true;
}

const replay = ref<HTMLButtonElement | null>(null);

/** The banner's buttons are gone by then: focus goes to the replay button, not to the page's top. */
async function endTour(): Promise<void> {
  touring.value = false;
  dismissed.value = true;
  await nextTick();
  if (!document.activeElement || document.activeElement === document.body) replay.value?.focus();
}

function dismiss(): void {
  dismissed.value = true;
  record();
}

// The "Aide" menu's links: start once the session is known and the page is
// ready, then drop the parameter so a reload does not start the tour again.
watch(
  [() => route.query[START_PARAM], () => props.ready, settled],
  ([wanted, ready, known]) => {
    if (!wanted || !ready || !known || touring.value) return;
    start();
    const query = { ...route.query };
    delete query[START_PARAM];
    void router.replace({ query, hash: route.hash });
  },
  { immediate: true },
);
</script>

<template>
  <div>
    <section
      v-if="bannerVisible"
      :aria-labelledby="`page-tour-${hint}`"
      class="rounded-box bg-primary text-primary-content shadow-lg mb-6 p-4 sm:px-6 flex flex-wrap items-center gap-4"
    >
      <span
        class="grid place-items-center size-12 shrink-0 rounded-full bg-primary-content/15"
        aria-hidden="true"
      >
        <i class="ph-fill ph-compass text-3xl"></i>
      </span>
      <div class="flex-1 min-w-[14rem]">
        <p :id="`page-tour-${hint}`" class="font-bold text-lg leading-tight">
          {{ title }}
        </p>
        <p class="text-sm">{{ text }}</p>
      </div>
      <div class="flex flex-wrap gap-2">
        <button type="button" class="btn btn-sm gap-1" @click="start">
          <i class="ph ph-play" aria-hidden="true"></i> Faire la visite
        </button>
        <button
          type="button"
          class="btn btn-sm btn-ghost text-primary-content hover:bg-primary-content/15"
          @click="dismiss"
        >
          Non merci
        </button>
      </div>
    </section>

    <div v-else-if="buttonVisible" class="flex justify-end gap-1 -mb-2">
      <PageHelpLink v-if="helpHref" :to="helpHref" />
      <button ref="replay" type="button" class="btn btn-ghost btn-sm gap-1" @click="start">
        <i class="ph ph-compass" aria-hidden="true"></i> Visite guidée
      </button>
    </div>

    <GuidedTour v-if="touring" :steps="steps" @close="endTour" />
  </div>
</template>

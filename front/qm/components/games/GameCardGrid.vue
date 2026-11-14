<script setup lang="ts">
/**
 * Game cards in a grid, or on phones a horizontal carousel with position dots
 * and a one-time swipe hint (what `cards.js` did for the Jinja lists).
 * Without games yet (`games: null`), placeholder cards and a loading status.
 */
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";

import type { Schemas } from "@shared/api/client";

import GameCard from "./GameCard.vue";
import GameCardSkeleton from "./GameCardSkeleton.vue";

const props = withDefaults(
  defineProps<{
    games: Schemas["GameCard"][] | null;
    /** Placeholder cards while loading. */
    skeletons?: number;
  }>(),
  { skeletons: 4 },
);

const HINT_KEY = "qm_swipe_hinted";
const GAP_PX = 12; // gap-3

const container = ref<HTMLElement | null>(null);
const active = ref(0);
const carousel = ref(false);
let media: MediaQueryList | null = null;

function onScroll(): void {
  const element = container.value;
  const firstCard = element?.firstElementChild as HTMLElement | null;
  if (!element || !firstCard || !props.games) return;
  const index = Math.round(element.scrollLeft / (firstCard.offsetWidth + GAP_PX));
  active.value = Math.min(index, props.games.length - 1);
}

function readFlag(): boolean {
  try {
    return Boolean(localStorage.getItem(HINT_KEY));
  } catch {
    return true; // storage blocked: never hint rather than hint every time
  }
}

function writeFlag(): void {
  try {
    localStorage.setItem(HINT_KEY, "1");
  } catch {
    // Storage blocked: nothing to remember.
  }
}

/** Nudge the carousel once, so phone users see it scrolls sideways. */
function maybeHint(): void {
  const element = container.value;
  if (!carousel.value || !element || (props.games?.length ?? 0) <= 1 || readFlag()) return;
  writeFlag();
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  window.setTimeout(() => {
    element.scrollBy({ left: 70, behavior: "smooth" });
    window.setTimeout(() => element.scrollBy({ left: -70, behavior: "smooth" }), 650);
  }, 900);
}

function onMediaChange(): void {
  carousel.value = !(media?.matches ?? true);
}

onMounted(() => {
  media = window.matchMedia("(min-width: 640px)");
  onMediaChange();
  media.addEventListener("change", onMediaChange);
});
onBeforeUnmount(() => media?.removeEventListener("change", onMediaChange));

watch(
  () => props.games,
  async (games) => {
    if (!games) return;
    await nextTick();
    onScroll();
    maybeHint();
  },
  { immediate: true },
);
</script>

<template>
  <div
    ref="container"
    class="flex overflow-x-auto snap-x snap-mandatory gap-3 mt-4 pb-3 scrollbar-hide sm:grid sm:grid-cols-2 sm:gap-4 sm:overflow-visible sm:pb-0 lg:grid-cols-3 xl:grid-cols-4"
    @scroll.passive="onScroll"
  >
    <template v-if="games">
      <GameCard v-for="game in games" :key="game.slug" :game="game" />
    </template>
    <template v-else>
      <GameCardSkeleton v-for="index in skeletons" :key="index" />
    </template>
  </div>
  <p v-if="!games" role="status" class="sr-only">Chargement des annonces…</p>
  <div
    v-if="carousel && games && games.length > 1"
    id="carousel-indicator"
    class="flex justify-center gap-1.5 mt-2 sm:hidden"
    aria-hidden="true"
  >
    <div v-for="(game, index) in games" :key="game.slug" :class="{ active: index === active }"></div>
  </div>
</template>

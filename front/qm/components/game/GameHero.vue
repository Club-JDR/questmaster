<script setup lang="ts">
/**
 * The game page's banner: image, type and status pills, the name, then GM ·
 * system / VTT · date on a dark bar (like the game card's bottom panel). The
 * `action` slot ends that bar.
 */
import { computed, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import { formatCardDate, hexColor, textColorOn } from "@shared/format";

import { FREQUENCIES, STATUS_PILLS, systemStatsLines, type GamePage } from "../../gameDetails";
import { memberPath } from "../../members";
import SystemStatsTip from "./SystemStatsTip.vue";

const props = defineProps<{ game: GamePage }>();

const PLACEHOLDER = "/static/img/placeholder.jpeg";

const image = ref(props.game.img || PLACEHOLDER);
watch(
  () => props.game.img,
  (img) => (image.value = img || PLACEHOLDER),
);

const status = computed(() => STATUS_PILLS[props.game.status]);
const event = computed(() => props.game.special_event);
const eventStyle = computed(() => {
  const color = hexColor(event.value?.color);
  if (!color) return undefined;
  return { backgroundColor: color, borderColor: color, color: textColorOn(color) };
});
const title = computed(() =>
  event.value?.emoji
    ? `${event.value.emoji} ${props.game.name} ${event.value.emoji}`
    : props.game.name,
);
const frequency = computed(() =>
  props.game.frequency ? (FREQUENCIES[props.game.frequency] ?? "Variable") : null,
);
const gmLines = computed(() => systemStatsLines(props.game.system_stats.gm));
</script>

<template>
  <section class="hero-rim relative rounded-2xl overflow-hidden mt-4 mb-4 shadow-2xl" data-tour="game-hero">
    <!-- Decorative: the name is the heading below. -->
    <img
      :src="image"
      alt=""
      class="absolute inset-0 w-full h-full object-cover"
      @error="image = PLACEHOLDER"
    />
    <div
      class="absolute inset-x-0 top-0 h-24 bg-gradient-to-b from-black/60 to-transparent pointer-events-none"
    ></div>

    <div class="absolute top-3 right-3 sm:top-4 sm:right-4 z-10">
      <div
        class="inline-flex items-center gap-2 rounded-full px-4 py-1.5 shadow border"
        :class="status.classes"
      >
        <div v-if="game.status === 'open'" class="inline-grid *:[grid-area:1/1]">
          <div class="w-2 h-2 rounded-full bg-current animate-ping opacity-75"></div>
          <div class="w-2 h-2 rounded-full bg-current"></div>
        </div>
        <div v-else class="w-2 h-2 rounded-full bg-current"></div>
        <span class="text-sm font-bold">{{ status.label }}</span>
      </div>
    </div>

    <div class="absolute top-3 left-3 sm:top-4 sm:left-4 z-10">
      <div
        v-if="event"
        class="inline-flex items-center gap-2 rounded-full px-4 py-1.5 shadow border"
        :class="{ 'bg-neutral text-neutral-content': !eventStyle }"
        :style="eventStyle"
      >
        <span class="text-sm font-bold">{{ event.emoji ?? "" }} {{ event.name }}</span>
      </div>
      <div
        v-else-if="game.type === 'campaign'"
        class="inline-flex items-center gap-2 color-campaign rounded-full px-4 py-1.5 shadow border"
      >
        <i class="ph ph-books" aria-hidden="true"></i>
        <span class="text-sm font-bold">Campagne</span>
      </div>
      <div
        v-else
        class="inline-flex items-center gap-2 color-oneshot rounded-full px-4 py-1.5 shadow border"
      >
        <i class="ph ph-scroll" aria-hidden="true"></i>
        <span class="text-sm font-bold">Oneshot</span>
      </div>
    </div>

    <div class="relative flex flex-col">
      <div class="h-32 sm:h-44 md:h-52"></div>
      <div
        class="bg-gradient-to-b from-transparent via-black/60 to-black/80 px-4 sm:px-6 pt-8 pb-3"
      >
        <h1
          class="text-2xl sm:text-3xl md:text-4xl font-black leading-tight text-white drop-shadow-lg"
        >
          {{ title }}
        </h1>
      </div>

      <div class="hero-glass px-4 sm:px-6 py-3">
        <div class="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs">
          <!-- DaisyUI shows a tooltip when a descendant has :focus-visible, so the
               tabindex sits on the inner element, not on .tooltip itself. -->
          <div class="tooltip">
            <RouterLink :to="memberPath(game.gm.id)" class="flex items-center gap-2 hover:underline">
              <div class="w-6 h-6 rounded-full overflow-hidden ring-1 ring-white/30 shrink-0">
                <img :src="game.gm.avatar" alt="" class="w-full h-full object-cover" />
              </div>
              <span class="font-semibold text-white">
                <span class="sr-only">MJ :</span> {{ game.gm.name }}
              </span>
            </RouterLink>
            <SystemStatsTip :system-name="game.system.name" :lines="gmLines" align="start" />
          </div>

          <div class="w-px h-4 bg-white/20 hidden sm:block" aria-hidden="true"></div>

          <div class="flex items-center gap-2">
            <div class="flex gap-1">
              <div
                class="w-6 h-6 rounded-full bg-white/20 overflow-hidden flex items-center justify-center shrink-0"
              >
                <img
                  v-if="game.system.icon"
                  :src="game.system.icon"
                  alt=""
                  class="w-full h-full object-cover"
                />
                <i v-else class="ph ph-dice-five text-white/70" aria-hidden="true"></i>
              </div>
              <div
                v-if="game.vtt"
                class="w-6 h-6 rounded-full bg-white/20 overflow-hidden flex items-center justify-center shrink-0"
              >
                <img
                  v-if="game.vtt.icon"
                  :src="game.vtt.icon"
                  alt=""
                  class="w-full h-full object-cover"
                />
                <i v-else class="ph ph-monitor text-white/70" aria-hidden="true"></i>
              </div>
            </div>
            <span class="font-semibold text-white">
              <RouterLink
                :to="`/systemes/${game.system.id}/`"
                class="link link-hover text-white"
                >{{ game.system.name }}</RouterLink
              >
              <template v-if="game.vtt"> / {{ game.vtt.name }}</template>
            </span>
          </div>

          <div class="w-px h-4 bg-white/20 hidden sm:block" aria-hidden="true"></div>

          <div class="flex flex-wrap items-center gap-x-2 gap-y-0.5">
            <i class="ph ph-calendar-dots text-white/70 shrink-0" aria-hidden="true"></i>
            <span class="font-semibold text-white"
              >{{ formatCardDate(game.date) }} · {{ game.length }}×{{ game.session_length }}h</span
            >
            <span v-if="frequency" class="text-white/80 italic"
              ><span class="hidden sm:inline" aria-hidden="true">· </span>{{ frequency }}</span
            >
          </div>

          <div v-if="$slots.action" class="ml-auto">
            <slot name="action"></slot>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
/**
 * A game's card: full-bleed image, name and player count on
 * top, GM / system / date / public on a dark panel below. The whole card links
 * to the game's page. A special event tints the border, the top gradient and
 * its badge with the event's colour.
 */
import { computed, ref, watch, type StyleValue } from "vue";
import { RouterLink } from "vue-router";

import type { Schemas } from "@shared/api/client";
import { formatCardDate, hexColor, textColorOn } from "@shared/format";

import { useGamePrefetch } from "../../gamePage";

const props = defineProps<{ game: Schemas["GameCard"] }>();

const prefetchOn = useGamePrefetch();

const PLACEHOLDER = "/static/img/placeholder.jpeg";
const MAX_TAGS = 3;
const TAG_LENGTH = 16;

const RIBBONS: Partial<Record<Schemas["Game"]["status"], { label: string; classes: string }>> = {
  archived: { label: "Archivée", classes: "bg-error text-error-content" },
  closed: { label: "Complète", classes: "bg-neutral text-neutral-content" },
  draft: { label: "Brouillon", classes: "bg-info text-info-content" },
};

const FREQUENCIES: Record<string, string> = {
  weekly: "Hebdomadaire",
  "bi-weekly": "Bimensuelle",
  monthly: "Mensuelle",
};

const RESTRICTIONS = {
  all: { label: "Tout public", classes: "color-oneshot", icon: "ph-seal-check" },
  "16+": { label: "16+", classes: "color-16plus", icon: "ph-seal-warning" },
  "18+": { label: "18+", classes: "color-18plus", icon: "ph-seal-warning" },
} as const;

const campaign = computed(() => props.game.type === "campaign");
const event = computed(() => props.game.special_event);
const eventColor = computed(() => hexColor(event.value?.color));
const title = computed(() =>
  event.value?.emoji ? `${event.value.emoji} ${props.game.name}` : props.game.name,
);
const ribbon = computed(() => RIBBONS[props.game.status]);
const restriction = computed(() => RESTRICTIONS[props.game.restriction]);
const frequency = computed(() =>
  props.game.frequency ? (FREQUENCIES[props.game.frequency] ?? "Fréquence variable") : null,
);

const tags = computed(() =>
  (props.game.restriction_tags ?? "")
    .split(",")
    .map((tag) => tag.trim())
    .filter(Boolean),
);
function shorten(tag: string): string {
  return tag.length > TAG_LENGTH ? `${tag.slice(0, TAG_LENGTH - 1)}…` : tag;
}

const image = ref(props.game.img || PLACEHOLDER);
watch(
  () => props.game.img,
  (img) => (image.value = img || PLACEHOLDER),
);
function useFallbackImage(): void {
  image.value = PLACEHOLDER;
}

const MAX_TILT = 10;
const tilt = ref<StyleValue>();

/** Tilt the card in 3D after the mouse: not on touch, nor under reduced motion. */
function followMouse(event: PointerEvent): void {
  if (event.pointerType !== "mouse") return;
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    tilt.value = undefined;
    return;
  }
  // The wrapper does not rotate, so its box stays put while the card moves.
  const box = (event.currentTarget as HTMLElement).getBoundingClientRect();
  const rotateX = (0.5 - (event.clientY - box.top) / box.height) * 2 * MAX_TILT;
  const rotateY = ((event.clientX - box.left) / box.width - 0.5) * 2 * MAX_TILT;
  tilt.value = {
    transition: "transform 0.08s ease, box-shadow 0.15s ease",
    transform: `rotateX(${rotateX}deg) rotateY(${rotateY}deg) scale(1.02)`,
    boxShadow: "0 20px 40px rgba(0, 0, 0, 0.18)",
  };
}

function levelOut(): void {
  if (!tilt.value) return;
  tilt.value = { transition: "transform 0.4s ease, box-shadow 0.4s ease" };
}
</script>

<template>
  <div
    class="col [perspective:1200px] [aspect-ratio:63/88] self-start shrink-0 w-[85vw] snap-start sm:w-auto"
    :data-game-id="game.slug"
    data-tour="games-card"
    @pointermove="followMouse"
    @pointerleave="levelOut"
  >
    <RouterLink
      :to="`/annonces/${game.slug}/`"
      v-on="prefetchOn(game.slug)"
      class="block no-underline overflow-hidden h-full rounded-2xl border-4 game-card shiny [transform-style:preserve-3d] shadow-md relative"
      :class="campaign ? 'border-campaign' : 'border-oneshot'"
      :style="[eventColor ? { borderColor: eventColor } : undefined, tilt]"
    >
      <div
        v-if="ribbon"
        class="absolute top-4 -right-8 w-32 rotate-45 z-20 text-center text-md font-black py-1.5 pointer-events-none"
        :class="ribbon.classes"
      >
        {{ ribbon.label }}
      </div>

      <!-- Decorative: the card's text says it all. -->
      <img
        :src="image"
        alt=""
        class="absolute inset-0 w-full h-full object-cover"
        loading="lazy"
        @error="useFallbackImage"
      />

      <div
        class="absolute inset-x-0 top-0 px-3 pt-3 pb-10 z-10 flex items-start justify-between gap-2 bg-gradient-to-b from-black/75 via-black/30 to-transparent"
        :style="
          eventColor
            ? { background: `linear-gradient(to bottom, ${eventColor}cc 0%, transparent 100%)` }
            : undefined
        "
      >
        <div class="flex items-center gap-2 min-w-0">
          <div
            class="w-8 h-8 rounded-full flex items-center justify-center shrink-0"
            :class="campaign ? 'color-campaign' : 'color-oneshot'"
            :style="
              eventColor ? { backgroundColor: `${eventColor}44`, color: eventColor } : undefined
            "
          >
            <i
              class="ph text-sm"
              :class="campaign ? 'ph-books' : 'ph-scroll'"
              aria-hidden="true"
            ></i>
          </div>
          <div class="min-w-0">
            <h2 class="card-title font-black text-base leading-tight line-clamp-2 text-white drop-shadow-md">
              {{ title }}
            </h2>
            <div class="text-[0.6rem] text-white/90 drop-shadow-md leading-none mt-0.5 truncate">
              {{ event ? event.name : campaign ? "Campagne" : "One Shot" }}
            </div>
          </div>
        </div>

        <div class="shrink-0 text-center">
          <div class="font-black text-xl leading-none text-white drop-shadow-md">
            {{ game.player_count }}/{{ game.party_size }}
            <i
              v-if="game.party_selection"
              class="ph-fill ph-funnel text-sm align-middle ml-0.5"
              aria-hidden="true"
            ></i>
            <span v-if="game.party_selection" class="sr-only">(sur sélection)</span>
          </div>
          <div
            class="text-[0.55rem] text-white/90 drop-shadow-md leading-none mt-0.5 whitespace-nowrap"
          >
            joueur·euses
          </div>
        </div>
      </div>

      <div class="absolute inset-x-0 bottom-0 z-10">
        <div class="h-8 bg-gradient-to-t from-black/80 to-transparent pointer-events-none"></div>
        <div class="bg-black/75 backdrop-blur-sm px-3 py-2 space-y-1.5">
          <div class="flex items-center gap-2 text-xs">
            <div class="w-14 shrink-0">
              <div class="w-6 h-6 rounded-full overflow-hidden ring-1 ring-white/30">
                <img :src="game.gm.avatar" alt="" class="w-full h-full object-cover" />
              </div>
            </div>
            <div class="flex-1 font-semibold text-center truncate text-white">
              <span class="sr-only">MJ : </span>{{ game.gm.name }}
            </div>
          </div>

          <div class="flex items-center gap-2 text-xs">
            <div class="w-14 shrink-0 flex gap-1">
              <div
                class="w-6 h-6 rounded-full bg-white/20 overflow-hidden flex items-center justify-center"
              >
                <img
                  v-if="game.system.icon"
                  :src="game.system.icon"
                  alt=""
                  class="w-full h-full object-cover"
                />
                <i v-else class="ph ph-dice-five text-sm text-white/50" aria-hidden="true"></i>
              </div>
              <div
                v-if="game.vtt"
                class="w-6 h-6 rounded-full bg-white/20 overflow-hidden flex items-center justify-center"
              >
                <img
                  v-if="game.vtt.icon"
                  :src="game.vtt.icon"
                  alt=""
                  class="w-full h-full object-cover"
                />
                <i v-else class="ph ph-monitor text-sm text-white/50" aria-hidden="true"></i>
              </div>
            </div>
            <div class="flex-1 font-semibold text-center truncate text-white">
              {{ game.system.name }}<template v-if="game.vtt"> / {{ game.vtt.name }}</template>
            </div>
          </div>

          <div class="flex items-center gap-2 text-xs">
            <div class="w-14 shrink-0 flex gap-1" aria-hidden="true">
              <div class="w-6 h-6 rounded-full bg-white/20 flex items-center justify-center">
                <i class="ph-bold ph-calendar text-base text-white/60"></i>
              </div>
              <div class="w-6 h-6 rounded-full bg-white/20 flex items-center justify-center">
                <i class="ph-bold ph-clock text-base text-white/60"></i>
              </div>
            </div>
            <div class="flex-1 text-center">
              <div class="font-semibold truncate text-white">
                {{ formatCardDate(game.display_date) }} · {{ game.length }}
              </div>
              <div v-if="frequency" class="text-[0.6rem] text-white/80 italic">
                {{ frequency }}
              </div>
            </div>
          </div>

          <div class="flex flex-wrap gap-1 justify-center items-center pt-0.5">
            <span
              v-if="event && eventColor"
              class="badge badge-sm"
              :style="{ backgroundColor: eventColor, color: textColorOn(eventColor) }"
            >
              {{ event.emoji ?? "" }} {{ event.name }}
            </span>
            <span class="badge gap-1 font-semibold" :class="restriction.classes">
              <i class="ph" :class="restriction.icon" aria-hidden="true"></i>
              {{ restriction.label }}
            </span>
            <span
              v-for="tag in tags.slice(0, MAX_TAGS)"
              :key="tag"
              class="badge badge-sm bg-white/20 text-white border-white/20"
              >{{ shorten(tag) }}</span
            >
            <span
              v-if="tags.length > MAX_TAGS"
              class="badge badge-sm bg-white/10 text-white/80 border-white/10"
              >+{{ tags.length - MAX_TAGS }}</span
            >
            <span
              v-if="game.open_to_viewers"
              class="badge bg-white text-black gap-1 font-semibold"
              title="Ouverte aux spectateur·ices"
            >
              <i class="ph ph-eye" aria-hidden="true"></i>
              <span class="sr-only">Ouverte aux spectateur·ices</span>
            </span>
          </div>
        </div>
      </div>
    </RouterLink>
  </div>
</template>

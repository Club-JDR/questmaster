<script setup lang="ts">
/**
 * A profile's network ("Entourage", all-time): the graph of the strongest ties
 * (a blue arrow from a GM to who played at their table, a green line between
 * players of a same game), laid out by a force simulation: drag a member
 * around, the others follow; hovering or focusing one brings their lines
 * forward; a click opens their profile. Under reduced motion it settles at once
 * and only the dragged member moves. The GMs and table-mates listed below, each
 * a link to their profile, are the graph's text equivalent. A count of games
 * there is a button: it unfolds the games behind it under the row, each a link
 * to its announcement with who held which role.
 */
import { computed, onBeforeUnmount, reactive, ref, shallowRef, triggerRef, watch } from "vue";
import { RouterLink } from "vue-router";

import type { Schemas } from "@shared/api/client";
import EmptyState from "@shared/components/EmptyState.vue";

import { memberPath } from "../../members";
import {
  clamp,
  GRAPH_HEIGHT,
  GRAPH_WIDTH,
  networkEdges,
  networkNodes,
  networkSimulation,
  type GraphNode,
} from "./networkGraph";
import { useGraphPointer, reducedMotion } from "../graph/graphPointer";
import { MAX_ZOOM, useGraphZoom, type Point } from "../graph/graphZoom";
import NetworkLegend from "../graph/NetworkLegend.vue";
import { sharedGames, type NetworkList } from "./sharedGames";
import UserAvatar from "@shared/components/UserAvatar.vue";

const props = defineProps<{
  network: Schemas["DashboardStats"]["network"];
  user: Schemas["PublicUser"];
  own: boolean;
}>();

const ownerCentre = computed(() => (props.own ? "Vous" : props.user.name));
const helpOpen = ref(false);
const viewBox = `0 0 ${GRAPH_WIDTH} ${GRAPH_HEIGHT}`;
/** Steps a still layout is computed in, at once. */
const SETTLE_TICKS = 300;

/** The positions move outside Vue's reactivity: each step triggers a redraw. */
const nodes = shallowRef<GraphNode[]>([]);
const redraw = () => triggerRef(nodes);
let simulation: ReturnType<typeof networkSimulation> | null = null;

function build(): void {
  simulation?.stop();
  const built = networkNodes(props.network.links, props.own ? null : props.user.name);
  simulation = networkSimulation(built, redraw);
  if (reducedMotion()) {
    simulation.stop();
    simulation.tick(SETTLE_TICKS);
    built.forEach(clamp);
  }
  nodes.value = built;
}
watch(() => props.network.links, build, { immediate: true });
onBeforeUnmount(() => simulation?.stop());

const edges = computed(() => networkEdges(nodes.value));
const placed = computed(() =>
  nodes.value.map((node) => ({
    node,
    style: { left: `${(node.x / GRAPH_WIDTH) * 100}%`, top: `${(node.y / GRAPH_HEIGHT) * 100}%` },
  })),
);

// Hover or focus: that member's lines forward, the others faded.
const hovered = ref<string | null>(null);

// Zoom (the wheel, the buttons, two fingers) and pan (the
// background dragged, once zoomed in).
const box = ref<HTMLElement | null>(null);
const zoom = useGraphZoom(() => ({
  width: box.value?.clientWidth ?? GRAPH_WIDTH,
  height: box.value?.clientHeight ?? GRAPH_HEIGHT,
}));
const zoomLabel = computed(() => `${Math.round(zoom.scale.value * 100)} %`);

/** Where a point of the box is in the drawing (its 800-wide units), the zoom undone. */
function toGraph(point: Point): Point | null {
  if (!box.value) return null;
  const unzoomed = zoom.unzoom(point);
  return {
    x: (unzoomed.x / box.value.clientWidth) * GRAPH_WIDTH,
    y: (unzoomed.y / box.value.clientHeight) * GRAPH_HEIGHT,
  };
}

// The background pans once zoomed in (the page scrolls over it until then);
// a member dragged pulls the others, and a click on them opens their profile.
const pointer = useGraphPointer<GraphNode>({
  box,
  zoom,
  simulation: () => simulation,
  toGraph,
  panOnlyZoomed: true,
  movedStill: (node) => {
    clamp(node);
    redraw();
  },
});

const lists = computed<{ key: NetworkList; title: string; icon: string; tone: string; count: number; people: Schemas["NetworkPerson"][] }[]>(() => [
  {
    key: "gms",
    title: props.own ? "MJ avec qui j'ai joué" : `MJ avec qui ${props.user.name} a joué`,
    icon: "ph-crown",
    tone: "text-campaign-accent",
    count: props.network.gm_count,
    people: props.network.gms,
  },
  {
    key: "players",
    title: "Joueur·euses croisé·es",
    icon: "ph-users-three",
    tone: "text-oneshot-accent",
    count: props.network.player_count,
    people: props.network.players,
  },
]);
const plural = (n: number) => `${n} annonce${n > 1 ? "s" : ""}`;

// A count unfolds the games behind it; several can be open at once.
const unfolded = reactive(new Set<string>());
watch(() => props.network, () => unfolded.clear());
const gamesBySlug = computed(() => new Map(props.network.games.map((game) => [game.slug, game])));
const owner = computed(() => ({ id: props.user.id, name: props.user.name, own: props.own }));
const detailId = (list: NetworkList, person: Schemas["NetworkPerson"]) => `network-${list}-${person.id}`;
function toggle(list: NetworkList, person: Schemas["NetworkPerson"]): void {
  const id = detailId(list, person);
  if (!unfolded.delete(id)) unfolded.add(id);
}
const detail = (list: NetworkList, person: Schemas["NetworkPerson"]) =>
  sharedGames(list, person, gamesBySlug.value, owner.value);
</script>

<template>
  <section class="card bg-base-100" aria-labelledby="profile-network">
    <div class="card-body p-4 sm:p-6">
      <h2 id="profile-network" class="card-title text-xl font-black">Entourage</h2>
      <p class="text-sm text-base-content/70">
        {{ own ? "Les MJ et joueur·euses de mes tables" : `Les MJ et joueur·euses des tables de ${user.name}` }},
        depuis le début.
      </p>

      <EmptyState v-if="!network.links.length" icon="ph-users-three" text="Pas encore de partie jouée avec d'autres membres." />
      <!-- DaisyUI lays a card's figure out in a row: here the caption goes under the graph. -->
      <figure v-else class="mt-2 flex-col items-stretch">

        <div
          ref="box"
          class="network-box relative w-full select-none overflow-hidden rounded-box bg-base-200"
          :class="{ 'network-zoomed': zoom.zoomed.value }"
          :style="{ aspectRatio: `${GRAPH_WIDTH} / ${GRAPH_HEIGHT}` }"
          @pointerdown="pointer.press($event)"
          @pointermove="pointer.move"
          @pointerup="pointer.release"
          @pointercancel="pointer.release"
          @wheel="pointer.wheel"
        >
          <div class="absolute inset-0 origin-top-left" :style="{ transform: zoom.transform.value }">
          <svg :viewBox="viewBox" class="absolute inset-0 w-full h-full overflow-visible" aria-hidden="true">
            <defs>
              <marker
                id="network-arrow"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerUnits="userSpaceOnUse"
                markerWidth="12"
                markerHeight="12"
                orient="auto"
              >
                <path d="M0 0 L10 5 L0 10 z" class="network-gm-fill" />
              </marker>
            </defs>
            <line
              v-for="edge in edges"
              :key="edge.id"
              :x1="edge.x1"
              :y1="edge.y1"
              :x2="edge.x2"
              :y2="edge.y2"
              :stroke-width="edge.width"
              stroke-linecap="round"
              class="network-line"
              :class="[
                edge.kind === 'mate' ? 'network-mate' : 'network-gm',
                { 'network-faded': hovered && hovered !== edge.nodeId, 'network-lit': hovered === edge.nodeId },
              ]"
              :marker-end="edge.arrow ? 'url(#network-arrow)' : undefined"
            />
          </svg>
          <div class="avatar absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2" aria-hidden="true">
            <div class="w-14 rounded-full ring ring-primary ring-offset-base-200 ring-offset-2">
              <img :src="user.avatar" alt="" draggable="false" />
            </div>
          </div>
          <ul>
            <li
              v-for="{ node, style } in placed"
              :key="node.link.id"
              class="network-node absolute -translate-x-1/2 -translate-y-[28%] transition-opacity"
              :class="{ 'opacity-40': hovered && hovered !== node.link.id }"
              :style="style"
              @pointerdown="pointer.press($event, node)"
              @pointerenter="hovered = node.link.id"
              @pointerleave="hovered = null"
              @click.capture="pointer.swallowDragClick"
            >
              <RouterLink
                :to="memberPath(node.link.id)"
                class="flex flex-col items-center gap-0.5 tooltip"
                :class="{ 'tooltip-bottom': node.y < GRAPH_HEIGHT / 4 }"
                :aria-label="node.label"
                draggable="false"
                @focus="hovered = node.link.id"
                @blur="hovered = null"
              >
                <span class="tooltip-content text-xs text-left" aria-hidden="true">
                  <span v-for="line in node.lines" :key="line" class="block whitespace-nowrap">{{ line }}</span>
                </span>
                <div class="avatar">
                  <div class="w-9 sm:w-10 rounded-full">
                    <img :src="node.link.avatar" alt="" draggable="false" />
                  </div>
                </div>
                <span class="text-[0.65rem] sm:text-xs font-bold bg-base-200 rounded px-1 max-w-20 truncate">{{
                  node.link.name
                }}</span>
              </RouterLink>
            </li>
          </ul>
          </div>
        </div>
        <figcaption class="flex flex-wrap items-center justify-between gap-x-5 gap-y-2 text-xs mt-2">
          <NetworkLegend :arrows="true" />
          <span class="flex items-center gap-1 ml-auto">
            <button
              type="button"
              class="btn btn-ghost btn-xs btn-circle"
              :aria-expanded="helpOpen"
              aria-controls="network-help"
              aria-label="Aide sur le graphe"
              @click="helpOpen = !helpOpen"
            >
              <i class="ph ph-question" aria-hidden="true"></i>
            </button>
            <span class="join" role="group" aria-label="Zoom du graphe">
              <button
                type="button"
                class="join-item btn btn-xs"
                aria-label="Zoom arrière"
                :disabled="!zoom.zoomed.value"
                @click="zoom.zoomOut"
              >
                <i class="ph ph-minus" aria-hidden="true"></i>
              </button>
              <span class="join-item btn btn-xs no-animation pointer-events-none tabular-nums" aria-live="polite">{{
                zoomLabel
              }}</span>
              <button
                type="button"
                class="join-item btn btn-xs"
                aria-label="Zoom avant"
                :disabled="zoom.scale.value >= MAX_ZOOM"
                @click="zoom.zoomIn"
              >
                <i class="ph ph-plus" aria-hidden="true"></i>
              </button>
              <button
                type="button"
                class="join-item btn btn-xs"
                aria-label="Recentrer le graphe"
                :disabled="!zoom.zoomed.value"
                @click="zoom.reset"
              >
                <i class="ph ph-arrows-in" aria-hidden="true"></i>
              </button>
            </span>
          </span>
        </figcaption>
        <div
          v-if="helpOpen"
          id="network-help"
          class="bg-base-100 rounded-lg border border-base-300 p-3 text-xs mt-2 space-y-1"
        >
          <p>{{ ownerCentre }} au centre ; l'épaisseur d'un trait : le nombre d'annonces en commun.</p>
          <p>Glissez un membre pour réorganiser le graphe, cliquez pour ouvrir son profil.</p>
          <p>Zoom : la molette, les boutons ou deux doigts ; zoomé, glissez le fond pour vous déplacer.</p>
        </div>
      </figure>

      <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mt-4">
        <div v-for="list in lists" :key="list.key" class="rounded-box bg-base-200 p-3">
          <h3 class="font-bold text-sm flex items-center justify-center gap-1.5 mb-2" :class="list.tone">
            <i class="ph" :class="list.icon" aria-hidden="true"></i>
            <span>{{ list.count }}</span> {{ list.title }}
          </h3>
          <!-- Centred in its box, the rows on one grid: names and counts stay aligned. -->
          <ul
            v-if="list.people.length"
            class="grid grid-cols-[auto_minmax(0,auto)_auto] gap-x-2 gap-y-1.5 items-center w-fit max-w-full mx-auto max-h-72 overflow-y-auto pr-1"
          >
            <li
              v-for="person in list.people"
              :key="person.id"
              class="grid grid-cols-subgrid col-span-3 items-center text-sm"
            >
              <UserAvatar :user="person" size="sm" />
              <RouterLink :to="memberPath(person.id)" class="link link-hover truncate min-w-0">{{
                person.name
              }}</RouterLink>
              <button
                type="button"
                class="badge gap-1 text-xs cursor-pointer hover:border-primary"
                :class="unfolded.has(detailId(list.key, person)) ? 'badge-neutral' : 'bg-base-100'"
                :aria-expanded="unfolded.has(detailId(list.key, person))"
                :aria-controls="detailId(list.key, person)"
                :aria-label="`${plural(person.n)} avec ${person.name}`"
                @click="toggle(list.key, person)"
              >
                {{ plural(person.n) }}
                <i
                  class="ph ph-caret-down"
                  :class="{ 'rotate-180': unfolded.has(detailId(list.key, person)) }"
                  aria-hidden="true"
                ></i>
              </button>
              <!-- w-0 min-w-full: the detail fills the row without widening the list's columns. -->
              <ul
                v-if="unfolded.has(detailId(list.key, person))"
                :id="detailId(list.key, person)"
                class="col-span-3 w-0 min-w-full mt-1 mb-2 rounded-lg bg-base-100 px-3 divide-y divide-base-300"
              >
                <li v-for="game in detail(list.key, person)" :key="game.slug" class="py-2 space-y-0.5">
                  <div class="flex items-baseline gap-2">
                    <RouterLink :to="`/annonces/${game.slug}/`" class="link link-hover font-bold flex-1 min-w-0 break-words">{{
                      game.name
                    }}</RouterLink>
                    <span class="text-xs text-base-content/70 whitespace-nowrap">{{ game.date }}</span>
                  </div>
                  <div class="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
                    <span class="badge badge-xs" :class="game.typeClass">{{ game.type }}</span>
                    <span class="text-base-content/70">{{ game.role }}</span>
                  </div>
                </li>
              </ul>
            </li>
          </ul>
          <EmptyState v-else section text="Personne pour l'instant." />
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
/* Accent shades: 3:1 against the card in both themes (WCAG 1.4.11). */
.network-gm {
  stroke: var(--color-campaign-accent);
}
.network-gm-fill {
  fill: var(--color-campaign-accent);
}
.network-mate {
  stroke: var(--color-oneshot-accent);
}
.network-line {
  opacity: 0.85;
  transition: opacity 0.15s;
}
.network-faded {
  opacity: 0.15;
}
.network-lit {
  opacity: 1;
}
/* The page still scrolls over the graph until it is zoomed in: then a finger pans it. */
.network-box {
  touch-action: pan-y;
}
.network-zoomed {
  touch-action: none;
  cursor: grab;
}
.network-zoomed:active {
  cursor: grabbing;
}
/* A finger on a member drags it instead of scrolling the page. */
.network-node {
  touch-action: none;
  cursor: grab;
}
.network-node:active {
  cursor: grabbing;
}
@media (prefers-reduced-motion: reduce) {
  .network-line,
  .network-node {
    transition: none;
  }
}
</style>

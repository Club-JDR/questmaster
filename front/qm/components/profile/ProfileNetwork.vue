<script setup lang="ts">
/**
 * A profile's network ("Entourage", all-time): the graph of the strongest ties
 * (a blue arrow from a GM to who played at their table, a green line between
 * players of a same game), laid out by a force simulation: drag a member
 * around, the others follow; hovering or focusing one brings their lines
 * forward; a click opens their profile. Under reduced motion it settles at once
 * and only the dragged member moves. The GMs and table-mates listed below, each
 * a link to their profile, are the graph's text equivalent.
 */
import { computed, onBeforeUnmount, ref, shallowRef, triggerRef, watch } from "vue";
import { RouterLink } from "vue-router";

import type { Schemas } from "@shared/api/client";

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
import { MAX_ZOOM, useGraphZoom, type Point } from "./graphZoom";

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
/** A pointer moved further than this (px) drags instead of clicking. */
const DRAG_THRESHOLD = 4;

const reducedMotion = () =>
  typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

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

/** Where a pointer is in the box (px), whatever the zoom. */
function local(event: { clientX: number; clientY: number }): Point {
  const rect = box.value!.getBoundingClientRect();
  return { x: event.clientX - rect.left, y: event.clientY - rect.top };
}

/** Where a pointer is in the drawing (its 800-wide units), the zoom undone. */
function toGraph(event: PointerEvent): Point {
  const rect = box.value!.getBoundingClientRect();
  const point = zoom.unzoom(local(event));
  return { x: (point.x / rect.width) * GRAPH_WIDTH, y: (point.y / rect.height) * GRAPH_HEIGHT };
}

/** The wheel zooms the graph (the page scrolls around it, not over it). */
function onWheel(event: WheelEvent): void {
  event.preventDefault();
  zoom.wheel(event.deltaY, local(event));
}

// The background: one pointer pans, two pinch.
const pointers = new Map<number, Point>();
let pinch = 0;
const spread = () => {
  const [a, b] = [...pointers.values()];
  return a && b ? Math.hypot(a.x - b.x, a.y - b.y) : 0;
};
const middle = (): Point => {
  const [a, b] = [...pointers.values()];
  return a && b ? { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 } : { x: 0, y: 0 };
};

function press(event: PointerEvent): void {
  if (event.button !== 0 || !box.value) return;
  box.value.setPointerCapture?.(event.pointerId);
  pointers.set(event.pointerId, local(event));
  if (pointers.size === 2) pinch = spread();
}

// Dragging a member (mouse, pen or finger).
let drag: { node: GraphNode; x: number; y: number; moved: boolean } | null = null;
let justDragged = false;

function grab(node: GraphNode, event: PointerEvent): void {
  if (event.button !== 0 || !box.value) return;
  // Not a pan of the background. No pointer capture yet: it would send the click
  // to the captured element, not to the link, which would no longer open.
  event.stopPropagation();
  drag = { node, x: event.clientX, y: event.clientY, moved: false };
  justDragged = false;
  node.fx = node.x;
  node.fy = node.y;
  if (!reducedMotion()) simulation?.alphaTarget(0.3).restart();
}

function moveNode(event: PointerEvent, held: NonNullable<typeof drag>): void {
  if (!held.moved && Math.hypot(event.clientX - held.x, event.clientY - held.y) > DRAG_THRESHOLD) {
    held.moved = true;
    // A real drag: follow the pointer even out of the box.
    box.value?.setPointerCapture?.(event.pointerId);
  }
  if (!held.moved) return;
  const point = toGraph(event);
  held.node.fx = point.x;
  held.node.fy = point.y;
  if (reducedMotion()) {
    held.node.x = point.x;
    held.node.y = point.y;
    clamp(held.node);
    redraw();
  }
}

function move(event: PointerEvent): void {
  if (drag) return moveNode(event, drag);
  const previous = pointers.get(event.pointerId);
  if (!previous) return;
  const now = local(event);
  pointers.set(event.pointerId, now);
  if (pointers.size === 2) {
    const distance = spread();
    if (pinch) zoom.zoomAt(distance / pinch, middle());
    pinch = distance;
  } else if (zoom.zoomed.value) {
    zoom.panBy(now.x - previous.x, now.y - previous.y);
  }
}

function drop(): void {
  if (!drag) return;
  justDragged = drag.moved;
  drag.node.fx = null;
  drag.node.fy = null;
  drag = null;
  simulation?.alphaTarget(0);
}

function release(event: PointerEvent): void {
  drop();
  pointers.delete(event.pointerId);
  if (pointers.size < 2) pinch = 0;
}

/** A drag ends with a click: it must not open the profile. */
function swallowDragClick(event: MouseEvent): void {
  if (!justDragged) return;
  justDragged = false;
  event.preventDefault();
  event.stopPropagation();
}

const lists = computed(() => [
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
</script>

<template>
  <section class="card bg-base-100" aria-labelledby="profile-network">
    <div class="card-body p-4 sm:p-6">
      <h2 id="profile-network" class="card-title text-xl font-black">Entourage</h2>
      <p class="text-sm text-base-content/70">
        {{ own ? "Les MJ et joueur·euses de mes tables" : `Les MJ et joueur·euses des tables de ${user.name}` }},
        depuis le début.
      </p>

      <p v-if="!network.links.length" class="text-center text-base-content/70 py-6">
        Pas encore de partie jouée avec d'autres membres.
      </p>
      <!-- DaisyUI lays a card's figure out in a row: here the caption goes under the graph. -->
      <figure v-else class="mt-2 flex-col items-stretch">

        <div
          ref="box"
          class="network-box relative w-full select-none overflow-hidden rounded-box bg-base-200"
          :class="{ 'network-zoomed': zoom.zoomed.value }"
          :style="{ aspectRatio: `${GRAPH_WIDTH} / ${GRAPH_HEIGHT}` }"
          @pointerdown="press"
          @pointermove="move"
          @pointerup="release"
          @pointercancel="release"
          @wheel="onWheel"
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
              @pointerdown="grab(node, $event)"
              @pointerenter="hovered = node.link.id"
              @pointerleave="hovered = null"
              @click.capture="swallowDragClick"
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
          <span class="flex flex-wrap items-center gap-x-5 gap-y-1">
            <span class="flex items-center gap-1.5">
              <svg width="34" height="10" viewBox="0 0 34 10" aria-hidden="true">
                <line x1="1" y1="5" x2="26" y2="5" stroke-width="2.5" class="network-gm" />
                <path d="M24 0 L33 5 L24 10 z" class="network-gm-fill" />
              </svg>
              MJ → joueur·euse de sa table
            </span>
            <span class="flex items-center gap-1.5">
              <svg width="34" height="10" viewBox="0 0 34 10" aria-hidden="true">
                <line x1="1" y1="5" x2="33" y2="5" stroke-width="2.5" class="network-mate" />
              </svg>
              Joueur·euses d'une même partie
            </span>
          </span>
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
              <div class="avatar">
                <div class="w-7 rounded-full"><img :src="person.avatar" alt="" /></div>
              </div>
              <RouterLink :to="memberPath(person.id)" class="link link-hover truncate min-w-0">{{
                person.name
              }}</RouterLink>
              <span class="badge badge-sm bg-base-100">{{ plural(person.n) }}</span>
            </li>
          </ul>
          <p v-else class="text-sm text-base-content/70 text-center">Personne pour l'instant.</p>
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

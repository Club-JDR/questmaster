<script setup lang="ts">
/**
 * The club's relationship graph (`/stats/reseau/`, members only): who played
 * with whom, all-time, every link. A member is selected by a click, the
 * search or a tie in the panel (`?membre=<id>`): their ties come forward,
 * listed beside the graph, each one a step further. The layout runs in a
 * worker, the graph is drawn with sigma.js (WebGL), loaded with it; a member
 * can be dragged (only they move). On a small or touch screen the graph waits
 * to be asked for: the search, the panel and the table under it say the same.
 */
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";

import { apiGet } from "@shared/api/client";
import CloseButton from "@shared/components/CloseButton.vue";
import EmptyState from "@shared/components/EmptyState.vue";
import LoadStatus from "@shared/components/LoadStatus.vue";
import { useResource } from "@shared/composables/useResource";
import { fold } from "@shared/search/query";

import {
  buildView,
  radius,
  MAX_ZOOM,
  nextSort,
  searchMembers,
  sortRows,
  tableRows,
  tiesOf,
  DEFAULT_SORT,
  type SortKey,
} from "../components/network/clubNetwork";
import type { ClubGraph } from "../components/network/clubSigma";
import { runLayout } from "../components/network/runLayout";
import NetworkLegend from "../components/graph/NetworkLegend.vue";
import { tieLines } from "../components/graph/ties";
import StaleToast from "../components/StaleToast.vue";
import { memberPath } from "../members";
import { LABEL } from "@shared/forms";

/** A member found through the search, a click or a tie is shown at least this close. */
const FOCUS_ZOOM = 3;
const SEARCH_RESULTS = 8;
const PANEL_TIES = 12;
const TABLE_PAGE = 50;

const route = useRoute();
const router = useRouter();

const network = useResource(() => apiGet("/stats/network/"), { key: () => "club network" });
const data = computed(() => network.data.value);
const members = computed(() => data.value?.members ?? []);
const indexById = computed(() => new Map(members.value.map((member, index) => [member.id, index])));

const selected = computed(() => {
  const id = route.query.membre;
  return typeof id === "string" ? (indexById.value.get(id) ?? null) : null;
});

const view = computed(() => (data.value ? buildView(data.value) : null));

function setQuery(changes: Record<string, string | undefined>): void {
  void router.replace({ query: { ...route.query, ...changes } });
}

// ---------------------------------------------------------------- showing the graph

const media = (query: string) => (typeof window.matchMedia === "function" ? window.matchMedia(query) : null);
/** A phone or tablet: the graph is heavy there, it waits to be asked for. */
const compact = media("(max-width: 767px), (pointer: coarse)")?.matches ?? false;
const reducedMotion = media("(prefers-reduced-motion: reduce)")?.matches ?? false;
const wanted = ref(!compact);
/** The browser cannot draw it (no WebGL). */
const failed = ref(false);

// ---------------------------------------------------------------- layout

/** Positions per data, for the visit (the same data: the same layout). */
const layouts = new WeakMap<object, Float64Array>();
const positions = shallowRef<Float64Array | null>(null);
const laying = ref(false);
let layoutRun = 0;

watch(
  [view, wanted],
  async ([current, show]) => {
    const run = ++layoutRun;
    if (!current || !data.value || !show) {
      positions.value = null;
      return;
    }
    const graph = data.value;
    const cached = layouts.get(graph);
    if (cached) {
      positions.value = cached;
      return;
    }
    positions.value = null;
    const slot = new Map(current.nodes.map((member, position) => [member, position]));
    laying.value = true;
    const result = await runLayout({
      radii: current.nodes.map((member) => radius(graph.members[member]!.games)),
      links: current.links.map((link) => [slot.get(link.a)!, slot.get(link.b)!, link.games] as [number, number, number]),
    });
    if (run !== layoutRun) return;
    layouts.set(graph, result);
    positions.value = result;
    laying.value = false;
  },
  { immediate: true },
);

// ---------------------------------------------------------------- drawing

const box = ref<HTMLElement | null>(null);
const zoom = ref(1);
const zoomLabel = computed(() => `${Math.round(zoom.value * 100)} %`);
const hovered = ref<number | null>(null);
const focus = computed(() => hovered.value ?? selected.value);
const zoomed = computed(() => zoom.value > 1.01);
/** Not reactive: sigma's own state, the template only calls it. */
let renderer: ClubGraph | null = null;
let mountRun = 0;
/** A member to centre on once the graph is drawn (picked before it was). */
let pendingCentre: number | null = null;

function unmountGraph(): void {
  renderer?.kill();
  renderer = null;
}

watch([box, positions], async ([element, laid]) => {
  const run = ++mountRun;
  unmountGraph();
  if (!element || !laid || !view.value) return;
  const { mountClubGraph, readPalette } = await import("../components/network/clubSigma");
  if (run !== mountRun) return;
  try {
    renderer = mountClubGraph(element, {
      view: view.value,
      members: members.value,
      positions: laid,
      palette: readPalette(element),
      reducedMotion,
      // A click on a member brings them to the middle, zoomed in, as the search does.
      onClick: (member) => select(member, member !== null),
      onHover: (member) => (hovered.value = member),
      onZoom: (value) => (zoom.value = value),
    });
  } catch (error) {
    console.error(error);
    failed.value = true;
    return;
  }
  renderer.setFocus(focus.value);
  if (pendingCentre !== null) renderer.centreOn(pendingCentre, FOCUS_ZOOM);
  pendingCentre = null;
});
watch(focus, (member) => renderer?.setFocus(member));

let themeObserver: MutationObserver | null = null;
const darkScheme = media("(prefers-color-scheme: dark)");
async function repaint(): Promise<void> {
  if (!renderer || !box.value) return;
  const { readPalette } = await import("../components/network/clubSigma");
  if (renderer && box.value) renderer.setPalette(readPalette(box.value));
}
onMounted(() => {
  // The colours are the theme's: repaint when it changes.
  if (typeof MutationObserver !== "undefined") {
    themeObserver = new MutationObserver(() => void repaint());
    themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  }
  darkScheme?.addEventListener?.("change", repaint);
});
onBeforeUnmount(() => {
  themeObserver?.disconnect();
  darkScheme?.removeEventListener?.("change", repaint);
  layoutRun++;
  mountRun++;
  unmountGraph();
});

// ---------------------------------------------------------------- selecting

/** Select a member (or none), and with `centre` bring them to the middle. */
function select(member: number | null, centre = false): void {
  if (member === null) return setQuery({ membre: undefined });
  setQuery({ membre: members.value[member]!.id });
  if (!centre) return;
  if (renderer) renderer.centreOn(member, FOCUS_ZOOM);
  else pendingCentre = member;
}

const selectedMember = computed(() => (selected.value === null ? null : members.value[selected.value]!));
const showAllTies = ref(false);
watch(selected, () => (showAllTies.value = false));
const selectedTies = computed(() => {
  if (selected.value === null || !data.value || !selectedMember.value) return [];
  const owner = selectedMember.value.name;
  return tiesOf(data.value, selected.value).map((tie) => ({
    ...tie,
    member: members.value[tie.other]!,
    lines: tieLines(tie, owner),
  }));
});
const shownTies = computed(() => (showAllTies.value ? selectedTies.value : selectedTies.value.slice(0, PANEL_TIES)));

// ---------------------------------------------------------------- search and table

const search = ref("");
const results = computed(() => searchMembers(members.value, search.value, SEARCH_RESULTS));
function pickFirst(): void {
  const first = results.value[0];
  if (first !== undefined) pick(first);
}
function pick(member: number): void {
  search.value = "";
  select(member, true);
}

const rows = computed(() => (data.value ? tableRows(data.value) : []));
const tableFilter = ref("");
const tableSort = ref(DEFAULT_SORT);
const tableLimit = ref(TABLE_PAGE);
watch([tableFilter, tableSort], () => (tableLimit.value = TABLE_PAGE));
const sortedRows = computed(() => sortRows(rows.value, tableSort.value));
const filteredRows = computed(() => {
  const wanted = fold(tableFilter.value.trim());
  return wanted ? sortedRows.value.filter((row) => fold(row.member.name).includes(wanted)) : sortedRows.value;
});

const COLUMNS: { key: SortKey; label: string; numeric: boolean }[] = [
  { key: "name", label: "Membre", numeric: false },
  { key: "games", label: "Annonces", numeric: true },
  { key: "ties", label: "Personnes croisées", numeric: true },
];
function ariaSort(key: SortKey): "ascending" | "descending" | undefined {
  if (tableSort.value.key !== key) return undefined;
  return tableSort.value.descending ? "descending" : "ascending";
}
function sortIcon(key: SortKey): string {
  if (tableSort.value.key !== key) return "ph-arrows-down-up";
  return tableSort.value.descending ? "ph-sort-descending" : "ph-sort-ascending";
}
const shownRows = computed(() => filteredRows.value.slice(0, tableLimit.value));

const summary = computed(() => {
  const current = view.value;
  if (!current) return "";
  return (
    `Graphe des liens entre ${current.nodes.length} membres (${current.links.length} liens). ` +
    "La liste des membres sous le graphe donne les mêmes liens."
  );
});
const plural = (n: number, word: string) => `${n} ${word}${n > 1 ? "s" : ""}`;
const sizeOf = (games: number) => `${Math.round(radius(games) * 2)}px`;
</script>

<template>
  <h1 class="text-center font-black text-2xl my-4">
    <i class="ph ph-graph" aria-hidden="true"></i> Réseau du club
  </h1>
  <p class="text-center text-sm text-base-content/70 mb-4 max-w-2xl mx-auto">
    Qui a joué avec qui, depuis le début : un disque par membre, plus gros avec ses annonces, un trait par
    partie partagée, plus épais avec leur nombre.
    <RouterLink to="/stats/" class="link">Revenir aux statistiques</RouterLink>
  </p>

  <StaleToast :stale="network.stale.value" />
  <LoadStatus
    :state="network.state.value" :retry="network.load"
    loading="Chargement du réseau…"
    failed="Impossible de charger le réseau du club."
  >
    <template #skeleton>
      <div class="flex flex-wrap gap-3 mb-3">
        <span class="skeleton h-10 w-72"></span>
        <span class="skeleton h-6 w-40 self-center"></span>
      </div>
      <div class="skeleton rounded-box w-full h-[65vh] min-h-80"></div>
    </template>
  </LoadStatus>

  <template v-if="data && view">
    <div class="flex flex-wrap items-end gap-x-6 gap-y-3 mb-3">
      <div class="relative w-full sm:w-80">
        <label for="network-search" :class="LABEL">Chercher un membre</label>
        <input
          id="network-search"
          v-model="search"
          type="search"
          class="input w-full"
          autocomplete="off"
          aria-describedby="network-search-count"
          @keydown.enter.prevent="pickFirst"
        />
        <p id="network-search-count" class="sr-only" aria-live="polite">
          {{ search.trim() ? plural(results.length, "membre trouvé") : "" }}
        </p>
        <ul
          v-if="results.length"
          class="menu absolute z-10 mt-1 w-full rounded-box bg-base-100 shadow-lg border border-base-300 p-1"
          aria-label="Membres trouvés"
        >
          <li v-for="member in results" :key="members[member]!.id">
            <button type="button" @click="pick(member)">
              {{ members[member]!.name }}
              <span class="text-xs text-base-content/70">{{ plural(members[member]!.games, "annonce") }}</span>
            </button>
          </li>
        </ul>
      </div>
      <p class="text-sm text-base-content/70 sm:ml-auto">
        {{ plural(view.nodes.length, "membre") }} · {{ plural(view.links.length, "lien") }}
      </p>
    </div>

    <div class="grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <figure class="flex flex-col">
        <div
          v-if="wanted && !failed"
          class="relative w-full h-[65vh] min-h-80 rounded-box bg-base-200 overflow-hidden select-none"
        >
          <div ref="box" class="network-graph absolute inset-0" role="img" :aria-label="summary"></div>
          <p
            v-if="laying"
            role="status"
            class="absolute inset-0 flex items-center justify-center gap-2 text-sm"
          >
            <span class="loading loading-spinner loading-sm" aria-hidden="true"></span>
            Disposition du réseau…
          </p>
          <p v-else-if="!view.nodes.length" class="absolute inset-0 flex items-center justify-center text-sm p-4 text-center">
            Pas encore de lien entre membres.
          </p>
        </div>
        <div v-else class="rounded-box bg-base-200 p-6 text-center text-sm space-y-3">
          <p v-if="failed">
            Ce navigateur ne peut pas dessiner le graphe (WebGL indisponible). La recherche et la liste des membres
            ci-dessous donnent les mêmes liens.
          </p>
          <template v-else>
            <p>
              Avec {{ plural(view.links.length, "lien") }}, le graphe est lourd pour un petit écran. La recherche et la
              liste des membres ci-dessous donnent les mêmes liens.
            </p>
            <button type="button" class="btn btn-sm" @click="wanted = true">
              <i class="ph ph-graph" aria-hidden="true"></i> Afficher le graphe
            </button>
          </template>
        </div>
        <figcaption v-if="wanted && !failed" class="flex flex-wrap items-center justify-between gap-x-5 gap-y-2 text-xs mt-2">
          <NetworkLegend :arrows="false">
            <span class="text-base-content/70"
              >Molette ou deux doigts : zoom ; glisser le fond : se déplacer ; glisser un membre : le déplacer ;
              clic : choisir.</span
            >
          </NetworkLegend>
          <span class="join ml-auto" role="group" aria-label="Zoom du graphe">
            <button
              type="button"
              class="join-item btn btn-xs"
              aria-label="Zoom arrière"
              :disabled="!zoomed"
              @click="renderer?.zoomOut()"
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
              :disabled="zoom >= MAX_ZOOM - 0.01"
              @click="renderer?.zoomIn()"
            >
              <i class="ph ph-plus" aria-hidden="true"></i>
            </button>
            <button
              type="button"
              class="join-item btn btn-xs"
              aria-label="Voir tout le réseau"
              :disabled="!zoomed"
              @click="renderer?.reset()"
            >
              <i class="ph ph-arrows-in" aria-hidden="true"></i>
            </button>
          </span>
        </figcaption>
      </figure>

      <aside class="card bg-base-100 self-start" :aria-labelledby="selectedMember ? 'network-selected' : 'network-explore'">
        <div class="card-body p-4">
          <template v-if="selectedMember">
            <div class="flex items-start justify-between gap-2">
              <h2 id="network-selected" class="card-title text-lg font-black">{{ selectedMember.name }}</h2>
              <CloseButton :label="`Désélectionner ${selectedMember.name}`" @click="select(null)" />
            </div>
            <p class="text-sm text-base-content/70">
              {{ plural(selectedMember.games, "annonce") }} · {{ plural(selectedTies.length, "personne") }} croisée{{
                selectedTies.length > 1 ? "s" : ""
              }}
            </p>
            <RouterLink :to="memberPath(selectedMember.id)" class="btn btn-sm btn-primary mt-1">
              <i class="ph ph-user" aria-hidden="true"></i> Voir son profil
            </RouterLink>
            <h3 class="font-bold text-sm mt-3">Ses liens les plus forts</h3>
            <ul class="space-y-1.5 max-h-96 overflow-y-auto pr-1">
              <li v-for="tie in shownTies" :key="tie.member.id" class="text-sm">
                <button type="button" class="link link-hover font-semibold text-left" @click="select(tie.other, true)">
                  {{ tie.member.name }}
                </button>
                <span class="block text-xs text-base-content/70">{{ tie.lines.join(" · ") }}</span>
              </li>
            </ul>
            <button
              v-if="selectedTies.length > PANEL_TIES && !showAllTies"
              type="button"
              class="btn btn-ghost btn-xs mt-1"
              @click="showAllTies = true"
            >
              Voir les {{ selectedTies.length - PANEL_TIES }} autres
            </button>
          </template>
          <template v-else>
            <h2 id="network-explore" class="card-title text-lg font-black">Explorer</h2>
            <p class="text-sm text-base-content/70">
              Cliquez sur un disque ou cherchez un membre : ses liens passent devant, listés ici ; chacun mène plus
              loin dans le réseau.
            </p>
            <p class="text-sm text-base-content/70 flex items-center gap-2">
              <span class="inline-block rounded-full bg-base-content/70" :style="{ width: sizeOf(1), height: sizeOf(1) }"></span>
              1 annonce
              <span class="inline-block rounded-full bg-base-content/70" :style="{ width: sizeOf(40), height: sizeOf(40) }"></span>
              40 annonces
            </p>
          </template>
        </div>
      </aside>
    </div>

    <section class="card bg-base-100 mt-6" aria-labelledby="network-list">
      <div class="card-body p-4 sm:p-6">
        <h2 id="network-list" class="card-title text-xl font-black">Liste des membres</h2>
        <p class="text-sm text-base-content/70">
          Le même réseau en texte : chaque membre, combien de personnes croisées (tous les liens) et avec qui le plus ;
          les plus connecté·es d'abord, un clic sur un en-tête change l'ordre.
        </p>
        <label for="network-table-filter" class="mt-2" :class="LABEL">Filtrer par nom</label>
        <input id="network-table-filter" v-model="tableFilter" type="search" class="input w-full sm:w-80" />
        <div class="overflow-x-auto mt-2">
          <table class="table table-sm">
            <caption class="sr-only">
              Membres du réseau : annonces, personnes croisées et liens les plus forts
            </caption>
            <thead>
              <tr>
                <th
                  v-for="column in COLUMNS"
                  :key="column.key"
                  scope="col"
                  :class="{ 'text-right': column.numeric }"
                  :aria-sort="ariaSort(column.key)"
                >
                  <button
                    type="button"
                    class="inline-flex items-center gap-1 font-bold hover:underline"
                    @click="tableSort = nextSort(tableSort, column.key)"
                  >
                    {{ column.label }}
                    <i
                      class="ph"
                      :class="[sortIcon(column.key), { 'text-base-content/70': tableSort.key !== column.key }]"
                      aria-hidden="true"
                    ></i>
                  </button>
                </th>
                <th scope="col">Le plus souvent avec</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in shownRows" :key="row.member.id">
                <th scope="row" class="font-semibold">
                  <RouterLink :to="memberPath(row.member.id)" class="link link-hover">{{ row.member.name }}</RouterLink>
                </th>
                <td class="text-right tabular-nums">{{ row.member.games }}</td>
                <td class="text-right tabular-nums">{{ row.ties }}</td>
                <td>
                  <span v-for="(close, i) in row.closest" :key="close.member.id"
                    >{{ i ? ", " : "" }}{{ close.member.name }} ({{ close.games }})</span
                  >
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <EmptyState v-if="!filteredRows.length" section text="Aucun membre trouvé." />
        <div class="flex items-center justify-between gap-2 mt-2 text-sm">
          <span class="text-base-content/70" aria-live="polite">
            {{ shownRows.length }} sur {{ plural(filteredRows.length, "membre") }}
          </span>
          <button
            v-if="shownRows.length < filteredRows.length"
            type="button"
            class="btn btn-sm"
            @click="tableLimit += TABLE_PAGE"
          >
            Afficher {{ Math.min(TABLE_PAGE, filteredRows.length - shownRows.length) }} de plus
          </button>
        </div>
      </div>
    </section>
  </template>
</template>

<style scoped>
/* One finger pans the graph, the page scrolls around it. */
.network-graph {
  touch-action: none;
}
</style>

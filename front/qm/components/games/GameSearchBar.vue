<script setup lang="ts">
/**
 * The game list's search: one field for the name and the filters (status,
 * type, public, my games, my preferences, event, system, VTT…). On one line,
 * the ready-made searches, which replace the search (one's games, every status;
 * the open games fitting one's preferences), then the filters, which add to it
 * or come out of it (the running events, status, type, when, the club's most
 * played system and most used VTT); then the member's saved searches. Searching
 * emits the filters; the page puts them in the URL, which drives the list.
 */
import { computed } from "vue";

import type { Schemas } from "@shared/api/client";
import SmartSearch, { type QuickQuery } from "@shared/components/SmartSearch.vue";
import { quote, type ParsedQuery } from "@shared/search/query";

import { eventColors } from "../../eventColors";
import {
  defaultFilters,
  filtersToQueryString,
  filtersToSearch,
  gameSearchSchema,
  readySearches,
  searchToFilters,
  type GameFilters,
  type SearchViewer,
} from "../../games";
import SavedSearches from "./SavedSearches.vue";

const props = defineProps<{
  filters: GameFilters;
  systems: Schemas["System"][];
  vtts: Schemas["Vtt"][];
  /** Every special event (the running ones are quick queries). */
  events: Schemas["SpecialEvent"][];
  viewer: SearchViewer;
  /** The most played system and most used VTT of the last 12 months, if known. */
  topSystem?: string | null;
  topVtt?: string | null;
  /** GMs' names, most active first (the `mj:` suggestions). */
  gms?: string[];
}>();
const emit = defineEmits<{ search: [filters: GameFilters] }>();

const schema = computed(() =>
  gameSearchSchema(
    { systems: props.systems, vtts: props.vtts, gms: props.gms ?? [], events: props.events },
    props.viewer,
  ),
);
const query = computed(() => filtersToSearch(props.filters, schema.value));

const quick = computed<QuickQuery[]>(() => {
  const known = (items: { name: string }[], name?: string | null) =>
    name && items.some((i) => i.name === name) ? name : null;
  const system = known(props.systems, props.topSystem);
  const vtt = known(props.vtts, props.topVtt);
  const { drafts } = props.viewer;
  const onlyOpen = props.filters.status.length === 1 && props.filters.status[0] === "open";
  // The ready-made searches, spelt out as the field shows them.
  const searches: QuickQuery[] = readySearches(props.viewer).map(({ label, icon, title, filters }) => ({
    label,
    icon,
    title,
    query: filtersToSearch({ ...defaultFilters(), ...filters }, schema.value),
    replaces: true,
  }));
  // Then the filters: the running events on the bar, the rest in drop-downs.
  return [
    ...searches,
    ...props.events
      .filter((event) => event.active)
      .map((event) => ({
        label: `${event.emoji ?? ""} ${event.name}`.trim(),
        query: `événement:${quote(event.name)}`,
        title: `${event.name}, l'événement en cours`,
        group: "event",
        style: { ...eventColors(event.color) },
      })),
    {
      label: "Ouvertes",
      query: "statut:ouverte",
      menu: "Statut",
      // The default status: taking it out alone would change nothing.
      locked: onlyOpen ? "Le statut par défaut : cochez-en un autre pour le décocher" : undefined,
    },
    { label: "Complètes", query: "statut:complète", menu: "Statut" },
    { label: "Archivées", query: "statut:archivée", menu: "Statut" },
    ...(drafts ? [{ label: "Brouillons", query: "statut:brouillon", icon: "ph-note-pencil", menu: "Statut" }] : []),
    ...(drafts
      ? [{ label: "Sauf brouillons", query: "-statut:brouillon", icon: "ph-minus-circle", group: "sauf", menu: "Statut" }]
      : []),
    { label: "Sauf complètes", query: "-statut:complète", icon: "ph-minus-circle", group: "sauf", menu: "Statut" },
    { label: "One-shots", query: "type:one-shot", menu: "Type" },
    { label: "Campagnes", query: "type:campagne", menu: "Type" },
    { label: "Tout public", query: "public:tout-public", menu: "Public" },
    { label: "16+", query: "public:16+", menu: "Public" },
    { label: "18+", query: "public:18+", menu: "Public" },
    { label: "Sauf 18+", query: "-public:18+", icon: "ph-minus-circle", group: "sauf", menu: "Public" },
    { label: "Le week-end", query: "jour:samedi,dimanche", menu: "Quand" },
    { label: "En soirée", query: "après:19h", menu: "Quand" },
    { label: "Hebdomadaires", query: "fréquence:hebdomadaire", menu: "Quand" },
    ...(system
      ? [
          {
            label: `Le plus joué : ${system}`,
            query: `système:${quote(system)}`,
            title: "Le système le plus joué ces 12 derniers mois",
            menu: "Populaires",
          },
        ]
      : []),
    ...(vtt
      ? [
          {
            label: `VTT n°1 : ${vtt}`,
            query: `vtt:${quote(vtt)}`,
            title: "Le VTT le plus utilisé ces 12 derniers mois",
            menu: "Populaires",
          },
        ]
      : []),
  ];
});

function search(parsed: ParsedQuery): void {
  emit("search", searchToFilters(parsed));
}
</script>

<template>
  <SmartSearch
    input-id="game-search"
    label="Rechercher des annonces"
    placeholder="Nom de l'annonce, ou un filtre : statut:, moi:, type:, système:…"
    :schema="schema"
    :query="query"
    :quick="quick"
    quick-toggles
    @search="search"
  >
    <template v-if="viewer.member" #extra>
      <SavedSearches :query="filtersToQueryString(filters)" :search="query" />
    </template>
  </SmartSearch>
</template>

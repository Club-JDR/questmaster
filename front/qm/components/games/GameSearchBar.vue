<script setup lang="ts">
/**
 * The game list's search: one field for the name and the filters (status,
 * type, public, my games, my preferences, event, system, VTT…), with quick queries that add to
 * the search or come out of it, among them the running events, the club's most
 * played system and most used VTT; then the member's saved searches. Searching
 * emits the filters; the page puts them in the URL, which drives the list.
 */
import { computed } from "vue";

import type { Schemas } from "@shared/api/client";
import SmartSearch, { type QuickQuery } from "@shared/components/SmartSearch.vue";
import { quote, type ParsedQuery } from "@shared/search/query";

import { eventColors } from "../../eventColors";
import {
  filtersToQueryString,
  filtersToSearch,
  gameSearchSchema,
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
  const { drafts, member, gm } = props.viewer;
  // On the bar: the running events, one's own games and preferences; the rest in drop-downs.
  return [
    ...props.events
      .filter((event) => event.active)
      .map((event) => ({
        label: `${event.emoji ?? ""} ${event.name}`.trim(),
        query: `événement:${quote(event.name)}`,
        title: `${event.name}, l'événement en cours`,
        group: "event",
        style: { ...eventColors(event.color) },
      })),
    ...(member ? [{ label: "Je joue", query: "moi:joueur", icon: "ph-user", group: "moi" }] : []),
    ...(gm ? [{ label: "Je mène", query: "moi:mj", icon: "ph-crown", group: "moi" }] : []),
    ...(member
      ? [
          {
            label: "Mes envies",
            query: "selon:systèmes,ambiances,vtt",
            icon: "ph-heart",
            title: "Selon mes préférences : mes systèmes, ambiances et VTT",
            group: "selon",
          },
          {
            label: "Dans mes dispos",
            query: "selon:dispos",
            icon: "ph-calendar-check",
            title: "Les sessions à venir tombent sur mes disponibilités, sans chevaucher mes autres parties",
            group: "selon",
          },
        ]
      : []),
    { label: "Ouvertes", query: "statut:ouverte", menu: "Statut" },
    { label: "Complètes", query: "statut:complète", menu: "Statut" },
    { label: "Archivées", query: "statut:archivée", menu: "Statut" },
    ...(drafts ? [{ label: "Brouillons", query: "statut:brouillon", icon: "ph-note-pencil", menu: "Statut" }] : []),
    ...(drafts
      ? [{ label: "Sauf brouillons", query: "-statut:brouillon", icon: "ph-minus-circle", group: "sauf", menu: "Statut" }]
      : []),
    { label: "Sauf complètes", query: "-statut:complète", icon: "ph-minus-circle", group: "sauf", menu: "Statut" },
    { label: "One-shots", query: "type:one-shot", menu: "Type" },
    { label: "Campagnes", query: "type:campagne", menu: "Type" },
    { label: "Tout public", query: "public:tout-public", group: "public", menu: "Type" },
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
